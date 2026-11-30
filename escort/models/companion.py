from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from escort.storage import private_storage

from .member import Member

RATE_MIN = 50
RATE_MAX = 5000
MIN_PHOTOS = 3
MAX_PHOTOS = 6


class CompanionProfile(models.Model):
    """A companion's public profile and their application to be listed."""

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

    class Tag(models.TextChoices):
        FEATURED = "featured", "Featured"
        BEST_SELLING = "best_selling", "Best selling"
        SUPER_SEXY = "super_sexy", "Super sexy"
        RECOMMENDED = "recommended", "Recommended"

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="companion")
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

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_status_display()})"

    @property
    def is_public(self) -> bool:
        return self.status == self.Status.APPROVED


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
