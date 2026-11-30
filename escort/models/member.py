import secrets

from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


class Member(models.Model):
    """A dating-site account. Separate from SharpToolz users on purpose."""

    class Role(models.TextChoices):
        MEMBER = "member", "Member"
        COMPANION = "companion", "Companion"

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=40)
    password = models.CharField(max_length=128)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.MEMBER)
    email_verified = models.BooleanField(default=False)
    confirmed_adult = models.BooleanField(default=False, help_text="Ticked 'I am 18 or older' at sign up.")
    is_active = models.BooleanField(default=True, help_text="Untick to suspend the account.")
    last_seen = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date_joined"]

    def __str__(self) -> str:
        return self.email

    # DRF and permission checks treat a resolved member as a logged-in user.
    is_authenticated = True
    is_anonymous = False

    def set_password(self, raw: str) -> None:
        self.password = make_password(raw)

    def check_password(self, raw: str) -> bool:
        return check_password(raw, self.password)

    def get_username(self) -> str:  # used by Django's password validators
        return self.email


class MemberSession(models.Model):
    """A login on one browser. Only a hash of the cookie token is stored."""

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="sessions")
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    last_used_at = models.DateTimeField(default=timezone.now)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-last_used_at"]

    def __str__(self) -> str:
        return f"Session for {self.member} until {self.expires_at:%Y-%m-%d}"


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


class MemberSettings(models.Model):
    """Notification and privacy switches shown on /account."""

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="settings")
    notify_messages = models.BooleanField(default=True)
    notify_replies = models.BooleanField(default=True)
    notify_favourites_online = models.BooleanField(default=False)
    newsletter = models.BooleanField(default=False)
    show_online = models.BooleanField(default=True)
    show_in_search = models.BooleanField(default=True)
    read_receipts = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "member settings"

    def __str__(self) -> str:
        return f"Settings for {self.member}"
