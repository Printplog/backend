"""Account workflows for dating-site members: sign up, login, passwords, email confirmation, deletion."""

from django.contrib.auth import password_validation
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import AuthenticationFailed, ValidationError

from escort import conf, mail
from escort.models import Member, MemberSession


class _MemberTokenGenerator(PasswordResetTokenGenerator):
    """Django's signed, expiring tokens, keyed to fields of our own Member model."""

    key_salt = "escort.password_reset"

    def _make_hash_value(self, member, timestamp):
        # Changes to the password hash invalidate outstanding reset links (single use).
        return f"{member.pk}{member.password}{member.email}{timestamp}"


class _EmailTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "escort.email_verification"

    def _make_hash_value(self, member, timestamp):
        return f"{member.pk}{member.email}{member.email_verified}{timestamp}"


password_reset_token = _MemberTokenGenerator()
email_verification_token = _EmailTokenGenerator()


def uid_for(member: Member) -> str:
    return urlsafe_base64_encode(force_bytes(member.pk))


def _member_from_uid(uid: str) -> Member | None:
    try:
        return Member.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (Member.DoesNotExist, ValueError, TypeError, OverflowError):
        return None


@transaction.atomic
def signup(*, first_name: str, email: str, password: str) -> Member:
    member = Member(email=email, first_name=first_name, confirmed_adult=True)
    member.set_password(password)
    member.save()
    transaction.on_commit(lambda: send_verification_email(member))
    return member


def authenticate(*, email: str, password: str) -> Member:
    member = Member.objects.filter(email=email.strip().lower()).first()
    if member is None or not member.is_active or not member.check_password(password):
        raise AuthenticationFailed("Email or password is incorrect.")
    return member


def change_password(member: Member, *, new_password: str, keep_session_id: int | None) -> None:
    member.set_password(new_password)
    member.save(update_fields=["password"])
    # Everyone else is logged out; this browser stays in.
    MemberSession.objects.filter(member=member).exclude(pk=keep_session_id).delete()


def logout_others(member: Member, *, keep_session_id: int | None) -> int:
    deleted, _ = MemberSession.objects.filter(member=member).exclude(pk=keep_session_id).delete()
    return deleted


def send_password_reset(email: str) -> None:
    """Always succeeds from the caller's point of view, so emails can't be probed."""
    member = Member.objects.filter(email=email.strip().lower(), is_active=True).first()
    if member is None:
        return
    link = f"{conf.FRONTEND_URL}/reset-password?uid={uid_for(member)}&token={password_reset_token.make_token(member)}"
    mail.send(
        "Reset your password",
        f"Hi {member.first_name or 'there'},\n\nUse this link to choose a new password. It works once and expires in one hour:\n\n{link}\n\nIf you did not ask for this, you can ignore this email.",
        member.email,
    )


@transaction.atomic
def reset_password(*, uid: str, token: str, password: str) -> None:
    member = _member_from_uid(uid)
    if member is None or not password_reset_token.check_token(member, token):
        raise ValidationError({"token": "This link has expired or was already used."})
    try:
        password_validation.validate_password(password, member)
    except Exception as exc:
        raise ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))}) from exc
    member.set_password(password)
    member.save(update_fields=["password"])
    MemberSession.objects.filter(member=member).delete()


def send_verification_email(member: Member) -> None:
    if member.email_verified:
        return
    link = f"{conf.FRONTEND_URL}/verify-email?uid={uid_for(member)}&token={email_verification_token.make_token(member)}"
    mail.send(
        "Confirm your email",
        f"Hi {member.first_name or 'there'},\n\nConfirm your email to start messaging:\n\n{link}\n",
        member.email,
    )


def verify_email(*, uid: str, token: str) -> Member:
    member = _member_from_uid(uid)
    if member is None or not email_verification_token.check_token(member, token):
        raise ValidationError({"token": "This link has expired. Ask for a new one."})
    member.email_verified = True
    member.save(update_fields=["email_verified"])
    return member


def update_me(member: Member, data: dict) -> Member:
    fields = []
    if "first_name" in data:
        member.first_name = data["first_name"]
        fields.append("first_name")
    if "email" in data and data["email"] != member.email:
        member.email = data["email"]
        member.email_verified = False
        fields += ["email", "email_verified"]
    if fields:
        member.save(update_fields=fields)
        if "email" in fields:
            send_verification_email(member)
    return member


@transaction.atomic
def delete_account(member: Member) -> None:
    # Cascades to sessions, settings, favourites, chats and any companion profile.
    # Photo and verification files are removed by the companion service's delete hook.
    member.delete()
