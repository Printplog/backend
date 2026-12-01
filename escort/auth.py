"""
Login for dating-site members, separate from SharpToolz auth.

A login creates a MemberSession and sets an httpOnly `ec_session` cookie holding
a random token; the database only keeps its SHA-256 hash. Every unsafe request
from a logged-in member must pass Django's CSRF check (X-CSRFToken header).
"""

import hashlib
from datetime import timedelta

from django.middleware.csrf import CsrfViewMiddleware
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.throttling import SimpleRateThrottle

from . import conf
from .models import Member, MemberSession
from .models.member import new_session_token

_TOUCH_EVERY = timedelta(minutes=1)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(request, response, member: Member, *, remember: bool) -> MemberSession:
    token = new_session_token()
    days = conf.SESSION_DAYS_REMEMBER if remember else conf.SESSION_DAYS_SHORT
    session = MemberSession.objects.create(
        member=member,
        key_hash=_hash(token),
        expires_at=timezone.now() + timedelta(days=days),
        user_agent=request.headers.get("User-Agent", "")[:300],
    )
    response.set_cookie(
        conf.SESSION_COOKIE_NAME,
        token,
        max_age=days * 86400 if remember else None,  # without "remember me": gone when the browser closes
        httponly=True,
        secure=conf.COOKIE_SECURE,
        samesite=conf.COOKIE_SAMESITE,
        path="/",
    )
    return session


def end_session(request, response) -> None:
    token = request.COOKIES.get(conf.SESSION_COOKIE_NAME)
    if token:
        MemberSession.objects.filter(key_hash=_hash(token)).delete()
    response.delete_cookie(conf.SESSION_COOKIE_NAME, path="/", samesite=conf.COOKIE_SAMESITE)


def current_session(request) -> MemberSession | None:
    auth = getattr(request, "successful_authenticator", None)
    return getattr(request, "auth", None) if isinstance(auth, MemberSessionAuthentication) else None


class _CSRFCheck(CsrfViewMiddleware):
    def _reject(self, request, reason):
        return reason


class MemberSessionAuthentication(BaseAuthentication):
    """Resolves `ec_session` to a Member. request.user is the Member, request.auth the session."""

    def authenticate(self, request):
        token = request.COOKIES.get(conf.SESSION_COOKIE_NAME)
        if not token:
            return None
        session = (
            MemberSession.objects.select_related("member")
            .filter(key_hash=_hash(token), expires_at__gt=timezone.now(), member__is_active=True)
            .first()
        )
        if session is None:
            return None
        self._enforce_csrf(request)
        now = timezone.now()
        if now - session.last_used_at > _TOUCH_EVERY:
            MemberSession.objects.filter(pk=session.pk).update(last_used_at=now)
            Member.objects.filter(pk=session.member_id).update(last_seen=now)
        return session.member, session

    def authenticate_header(self, request) -> str:
        # Makes DRF answer 401 (not 403) when no valid session is present.
        return "Session"

    @staticmethod
    def _enforce_csrf(request) -> None:
        check = _CSRFCheck(lambda req: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")


class IsMember(BasePermission):
    message = "Please log in."

    def has_permission(self, request, view) -> bool:
        return isinstance(request.user, Member)


class IsCompanionMember(BasePermission):
    message = "You need a companion profile for this."

    def has_permission(self, request, view) -> bool:
        return isinstance(request.user, Member) and hasattr(request.user, "companion")


class EscortThrottle(SimpleRateThrottle):
    """Rate limits keyed by member (or IP) under their own cache prefix, so they never mix with SharpToolz users."""

    scope = "escort"
    rate = "600/min"

    def get_rate(self):
        return self.rate

    def get_cache_key(self, request, view):
        ident = f"m{request.user.pk}" if isinstance(request.user, Member) else self.get_ident(request)
        return f"throttle_escort_{self.scope}_{ident}"


class AuthThrottle(EscortThrottle):
    scope = "auth"
    rate = "10/min" if conf.IS_PRODUCTION else "120/min"


class EmailThrottle(EscortThrottle):
    scope = "email"
    rate = "5/hour" if conf.IS_PRODUCTION else "120/min"


class MessageThrottle(EscortThrottle):
    scope = "messages"
    rate = "30/min"


class TypingThrottle(EscortThrottle):
    scope = "typing"
    rate = "120/min"


class ReportThrottle(EscortThrottle):
    scope = "reports"
    rate = "10/hour" if conf.IS_PRODUCTION else "120/min"


class UploadThrottle(EscortThrottle):
    scope = "uploads"
    rate = "30/hour" if conf.IS_PRODUCTION else "300/hour"


class EscortAPIViewMixin:
    """Defaults for every dating-site view: member auth only, member throttles, logged in unless overridden."""

    authentication_classes = [MemberSessionAuthentication]
    permission_classes = [IsMember]
    throttle_classes = [EscortThrottle]
