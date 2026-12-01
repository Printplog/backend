from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .companion import CompanionProfile
from .member import Member


class Favourite(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="favourites")
    companion = models.ForeignKey(CompanionProfile, on_delete=models.CASCADE, related_name="favourited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["member", "companion"], name="escort_unique_favourite")]

    def __str__(self) -> str:
        return f"{self.member} likes {self.companion.display_name}"


class Review(models.Model):
    class Status(models.TextChoices):
        VISIBLE = "visible", "Visible"
        HIDDEN = "hidden", "Hidden by moderator"

    author = models.ForeignKey(Member, null=True, blank=True, on_delete=models.CASCADE, related_name="reviews_written")
    companion = models.ForeignKey(CompanionProfile, on_delete=models.CASCADE, related_name="reviews")
    # Public name shown on the review, e.g. "Daniel K."
    author_name = models.CharField(max_length=40)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=600)
    # True when the author actually chatted with the companion before reviewing.
    verified = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.VISIBLE, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["author", "companion"],
                condition=models.Q(author__isnull=False),
                name="escort_one_review_per_companion",
            )
        ]

    def __str__(self) -> str:
        return f"{self.rating}* for {self.companion.display_name} by {self.author_name}"


class Block(models.Model):
    blocker = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="blocked_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="escort_unique_block"),
            models.CheckConstraint(condition=~models.Q(blocker=models.F("blocked")), name="escort_no_self_block"),
        ]

    def __str__(self) -> str:
        return f"{self.blocker} blocked {self.blocked}"


class Report(models.Model):
    class TargetType(models.TextChoices):
        MEMBER = "member", "Member"
        COMPANION = "companion", "Companion profile"
        MESSAGE = "message", "Message"
        PHOTO = "photo", "Photo"
        REVIEW = "review", "Review"

    class Reason(models.TextChoices):
        FAKE = "fake", "Fake profile or photos"
        UNDERAGE = "underage", "May be under 18"
        HARASSMENT = "harassment", "Harassment or abuse"
        SCAM = "scam", "Scam or asking for money"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        OTHER = "other", "Something else"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACTIONED = "actioned", "Action taken"
        DISMISSED = "dismissed", "Dismissed"

    reporter = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="reports_made")
    target_type = models.CharField(max_length=16, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=16, choices=Reason.choices)
    details = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Report {self.pk}: {self.get_reason_display()} ({self.target_type} {self.target_id})"


class AuditLog(models.Model):
    """Every moderator action (SharpToolz staff in Django admin), so decisions can be traced later."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=64)
    target = models.CharField(max_length=120)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.actor}: {self.action} {self.target}"
