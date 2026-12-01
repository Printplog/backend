import math
import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from escort.storage import private_storage

from .member import Member

RATE_MIN = 50
RATE_MAX = 5000
MIN_PHOTOS = 3
MAX_PHOTOS = 6


def generate_public_id(display_name: str = "") -> str:
    base = slugify(display_name)[:28].strip("-") or "companion"
    return f"{base}-{secrets.token_hex(3)}"


class CompanionProfile(models.Model):
    """A companion's public profile and their application to be listed."""

    class SubscriptionStatus(models.TextChoices):
        TEST = "test", "Test Mode"
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    class Availability(models.TextChoices):
        AVAILABLE_NOW = "available_now", "Available Now"
        EVENINGS = "evenings", "Evenings Only"
        WEEKENDS = "weekends", "Weekends Only"
        BY_APPOINTMENT = "by_appointment", "By Appointment"
        NOT_AVAILABLE = "not_available", "Not Available"

    class Tag(models.TextChoices):
        FEATURED = "featured", "Featured"
        BEST_SELLING = "best_selling", "Best selling"
        SUPER_SEXY = "super_sexy", "Super sexy"
        RECOMMENDED = "recommended", "Recommended"

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="companion")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="escort_profiles",
        help_text="SharpToolz user who created and controls this companion profile.",
    )
    managed_password = models.CharField(max_length=128, blank=True, default="")
    auth_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    is_test = models.BooleanField(default=False)
    subscription_status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.ACTIVE,
    )
    subscription_started_at = models.DateTimeField(null=True, blank=True)
    subscription_expires_at = models.DateTimeField(null=True, blank=True)
    credentials_email_sent_at = models.DateTimeField(null=True, blank=True)
    public_id = models.SlugField(max_length=64, unique=True, blank=True, db_index=True)
    display_name = models.CharField(max_length=40)
    age = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(18), MaxValueValidator(99)])
    city = models.CharField(max_length=80, blank=True)
    bio = models.TextField(max_length=600, blank=True)

    height = models.CharField(max_length=16, blank=True)
    body_type = models.CharField(max_length=32, blank=True)
    hair = models.CharField(max_length=32, blank=True)
    eyes = models.CharField(max_length=32, blank=True)
    languages = models.JSONField(default=list, blank=True)

    hourly_rate = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(RATE_MIN), MaxValueValidator(RATE_MAX)]
    )
    services = models.JSONField(default=list, blank=True)
    available_days = models.JSONField(default=list, blank=True)
    availability = models.CharField(max_length=20, choices=Availability.choices, default=Availability.BY_APPOINTMENT)
    availability_note = models.CharField(max_length=200, blank=True)
    is_available_now = models.BooleanField(default=False)

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT, db_index=True)
    is_verified = models.BooleanField(default=False, help_text="Shows the pink verified badge.")
    tags = models.JSONField(default=list, blank=True, help_text="Home page sections, e.g. featured, best_selling.")
    application_step = models.PositiveSmallIntegerField(default=0)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    rejection_reason = models.CharField(max_length=300, blank=True)
    profile_views = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "city"])]

    def save(self, *args, **kwargs):
        if not self.public_id:
            candidate = generate_public_id(self.display_name)
            while CompanionProfile.objects.filter(public_id=candidate).exists():
                candidate = generate_public_id(self.display_name)
            self.public_id = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_status_display()})"

    @property
    def is_public(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def effective_subscription_status(self) -> str:
        if self.owner_id is None:
            return self.SubscriptionStatus.ACTIVE
        if self.is_test:
            return self.SubscriptionStatus.TEST
        if self.subscription_expires_at and self.subscription_expires_at <= timezone.now():
            return self.SubscriptionStatus.EXPIRED
        if self.subscription_status == self.SubscriptionStatus.EXPIRED:
            return self.SubscriptionStatus.EXPIRED
        return self.SubscriptionStatus.ACTIVE

    @property
    def is_live(self) -> bool:
        return self.effective_subscription_status == self.SubscriptionStatus.ACTIVE

    @property
    def is_test_profile(self) -> bool:
        return self.owner_id is not None and not self.is_live

    @property
    def days_remaining(self) -> int:
        if self.owner_id is None or not self.is_live or not self.subscription_expires_at:
            return 0
        delta_seconds = (self.subscription_expires_at - timezone.now()).total_seconds()
        if delta_seconds <= 0:
            return 0
        return max(1, math.ceil(delta_seconds / 86400))

    @property
    def needs_renewal_reminder(self) -> bool:
        status_val = self.effective_subscription_status
        if status_val == self.SubscriptionStatus.EXPIRED:
            return True
        return status_val == self.SubscriptionStatus.ACTIVE and self.days_remaining <= 5

    @property
    def test_notice(self) -> str | None:
        if not self.is_test_profile:
            return None
        if self.effective_subscription_status == self.SubscriptionStatus.EXPIRED:
            return (
                "This profile is currently unverified because its subscription expired. "
                "Please avoid sending money or making bookings until verification is renewed."
            )
        return (
            "This profile is currently in test mode and has not been verified yet. "
            "Please avoid sending money or making bookings until it is verified."
        )


class Photo(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    companion = models.ForeignKey(CompanionProfile, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="escort/photos/%Y/%m/", null=True, blank=True)
    # Development seed data points at placeholder photos instead of uploads.
    external_url = models.URLField(max_length=500, blank=True)
    order = models.PositiveSmallIntegerField(default=0, help_text="0 is the main photo.")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return f"Photo {self.pk} of {self.companion.display_name}"

    @property
    def url(self) -> str:
        if self.image:
            return self.image.url
        return self.external_url


class VerificationRequest(models.Model):
    """ID document + selfie. Files are private and deleted after review."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    companion = models.OneToOneField(CompanionProfile, on_delete=models.CASCADE, related_name="verification")
    id_document = models.FileField(storage=private_storage, upload_to="verification/%Y/%m/", null=True, blank=True)
    selfie = models.FileField(storage=private_storage, upload_to="verification/%Y/%m/", null=True, blank=True)
    confirmed_adult = models.BooleanField(default=False)
    confirmed_own_photos = models.BooleanField(default=False)
    accepted_terms = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"Verification for {self.companion.display_name}"
