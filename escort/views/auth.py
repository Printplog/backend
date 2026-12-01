from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from escort.auth import AuthThrottle, EmailThrottle, EscortAPIViewMixin, current_session, end_session, start_session
from escort.models import CompanionProfile, MemberSession
from escort.serializers.auth import (
    DeleteAccountSerializer,
    DetailSerializer,
    LoginSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    PasswordForgotSerializer,
    PasswordResetSerializer,
    SessionSerializer,
    SignupSerializer,
    TokenLoginSerializer,
    TokenSerializer,
)
from escort.services import auth as auth_service


def _session_id(request) -> int | None:
    session = current_session(request)
    return session.pk if session else None


class CsrfView(EscortAPIViewMixin, APIView):
    """Call once on app start: sets the csrftoken cookie the frontend sends back as X-CSRFToken."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(responses=DetailSerializer)
    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


@method_decorator(csrf_protect, name="dispatch")
class SignupView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    @extend_schema(request=SignupSerializer, responses={201: MeSerializer})
    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        member = auth_service.signup(first_name=data["first_name"], email=data["email"], password=data["password"])
        response = Response(MeSerializer(member).data, status=status.HTTP_201_CREATED)
        start_session(request, response, member, remember=True)
        return response


@method_decorator(csrf_protect, name="dispatch")
class LoginView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    @extend_schema(request=LoginSerializer, responses=MeSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        member = auth_service.authenticate(email=data["email"], password=data["password"])
        response = Response(MeSerializer(member).data)
        start_session(request, response, member, remember=data["remember"])
        return response


@method_decorator(csrf_protect, name="dispatch")
class TokenLoginView(EscortAPIViewMixin, APIView):
    """One-click login for SharpToolz-managed companion accounts launched via ?token=..."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    @extend_schema(request=TokenLoginSerializer, responses=MeSerializer)
    def post(self, request):
        from rest_framework.exceptions import AuthenticationFailed

        serializer = TokenLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        companion = (
            CompanionProfile.objects.select_related("member")
            .filter(auth_token=token, owner__isnull=False, member__is_active=True)
            .first()
        )
        if companion is None:
            raise AuthenticationFailed("Invalid or expired launch token.")
        response = Response(MeSerializer(companion.member).data)
        start_session(request, response, companion.member, remember=True)
        return response


class LogoutView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        response = Response(status=status.HTTP_204_NO_CONTENT)
        end_session(request, response)
        return response


class MeView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MeSerializer, responses=MeSerializer)
    def patch(self, request):
        serializer = MeSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        member = auth_service.update_me(request.user, serializer.validated_data)
        return Response(MeSerializer(member).data)

    @extend_schema(request=DeleteAccountSerializer, responses={204: None})
    def delete(self, request):
        DeleteAccountSerializer(data=request.data).is_valid(raise_exception=True)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        end_session(request, response)
        auth_service.delete_account(request.user)
        return response


class PasswordChangeView(EscortAPIViewMixin, APIView):
    throttle_classes = [AuthThrottle]

    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        auth_service.change_password(
            request.user, new_password=serializer.validated_data["new_password"], keep_session_id=_session_id(request)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionsView(EscortAPIViewMixin, APIView):
    """Devices currently logged in to this account."""

    @extend_schema(responses=SessionSerializer(many=True))
    def get(self, request):
        sessions = MemberSession.objects.filter(member=request.user).order_by("-last_used_at")
        return Response(SessionSerializer(sessions, many=True, context={"current_session_id": _session_id(request)}).data)


class LogoutOthersView(EscortAPIViewMixin, APIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        auth_service.logout_others(request.user, keep_session_id=_session_id(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class PasswordForgotView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [EmailThrottle]

    @extend_schema(request=PasswordForgotSerializer, responses=DetailSerializer)
    def post(self, request):
        serializer = PasswordForgotSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        auth_service.send_password_reset(serializer.validated_data["email"])
        return Response({"detail": "If an account exists for this email, a reset link is on its way."})


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    @extend_schema(request=PasswordResetSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        auth_service.reset_password(**serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class VerifyEmailView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    @extend_schema(request=TokenSerializer, responses=DetailSerializer)
    def post(self, request):
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        auth_service.verify_email(**serializer.validated_data)
        return Response({"detail": "Email confirmed."})


class ResendVerificationView(EscortAPIViewMixin, APIView):
    throttle_classes = [EmailThrottle]

    @extend_schema(request=None, responses=DetailSerializer)
    def post(self, request):
        auth_service.send_verification_email(request.user)
        return Response({"detail": "Verification email sent."})
