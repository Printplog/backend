from django.contrib.auth import password_validation
from rest_framework import serializers

from escort.models import Member, MemberSession


class MeSerializer(serializers.ModelSerializer):
    companion_status = serializers.SerializerMethodField()
    companion_id = serializers.SerializerMethodField()

    class Meta:
        model = Member
        fields = ["id", "email", "first_name", "role", "email_verified", "companion_status", "companion_id", "date_joined"]
        read_only_fields = ["id", "role", "email_verified", "companion_status", "companion_id", "date_joined"]

    def get_companion_status(self, member: Member) -> str | None:
        companion = getattr(member, "companion", None)
        return companion.status if companion else None

    def get_companion_id(self, member: Member) -> int | None:
        companion = getattr(member, "companion", None)
        return companion.pk if companion else None

    def validate_first_name(self, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Please enter your first name.")
        return value

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if Member.objects.filter(email=value).exclude(pk=self.instance.pk if self.instance else None).exists():
            raise serializers.ValidationError("This email is already in use.")
        return value


class SignupSerializer(serializers.Serializer):
    first_name = serializers.CharField(min_length=2, max_length=40, trim_whitespace=True)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    confirmed_adult = serializers.BooleanField()

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if Member.objects.filter(email=value).exists():
            raise serializers.ValidationError("An account with this email already exists. Try logging in.")
        return value

    def validate_confirmed_adult(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("You must confirm you are 18 or older.")
        return value

    def validate(self, attrs):
        try:
            password_validation.validate_password(
                attrs["password"], Member(email=attrs["email"], first_name=attrs["first_name"])
            )
        except Exception as exc:  # ValidationError from Django -> field error
            raise serializers.ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    remember = serializers.BooleanField(default=True)


class TokenLoginSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        member: Member = self.context["request"].user
        if not member.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Your current password is not right."})
        try:
            password_validation.validate_password(attrs["new_password"], member)
        except Exception as exc:
            raise serializers.ValidationError({"new_password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        return attrs


class PasswordForgotSerializer(serializers.Serializer):
    email = serializers.EmailField()


class TokenSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetSerializer(TokenSerializer):
    password = serializers.CharField(write_only=True)


class DeleteAccountSerializer(serializers.Serializer):
    confirm = serializers.CharField()

    def validate_confirm(self, value: str) -> str:
        if value != "DELETE":
            raise serializers.ValidationError("Type DELETE to confirm.")
        return value


class SessionSerializer(serializers.ModelSerializer):
    current = serializers.SerializerMethodField()

    class Meta:
        model = MemberSession
        fields = ["id", "created_at", "last_used_at", "user_agent", "current"]

    def get_current(self, session: MemberSession) -> bool:
        return session.pk == self.context.get("current_session_id")


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()
