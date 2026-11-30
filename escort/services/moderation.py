"""
Decisions made by SharpToolz staff in the Django admin.

Every decision is written to AuditLog. Verification files (ID + selfie) are
deleted as soon as a decision is made; only the outcome is kept.
"""

from django.db import transaction
from django.utils import timezone

from escort.models import AuditLog, CompanionProfile, Member, Photo, Review, VerificationRequest


class ModerationError(Exception):
    """A decision that can't be made in the current state (shown to the moderator)."""


def _log(actor, action: str, target: str, note: str = "") -> None:
    AuditLog.objects.create(actor=actor, action=action, target=target, note=note[:300])


def _delete_private_files(verification: VerificationRequest) -> None:
    for field in ("id_document", "selfie"):
        stored = getattr(verification, field)
        if stored:
            stored.delete(save=False)
            setattr(verification, field, None)


@transaction.atomic
def decide_verification(verification: VerificationRequest, actor, *, approved: bool) -> VerificationRequest:
    if not verification.id_document or not verification.selfie:
        if verification.status == VerificationRequest.Status.PENDING:
            raise ModerationError("This verification has no ID document or selfie to review.")
    verification.status = VerificationRequest.Status.APPROVED if approved else VerificationRequest.Status.REJECTED
    verification.reviewed_at = timezone.now()
    verification.reviewed_by = actor
    _delete_private_files(verification)
    verification.save()
    companion = verification.companion
    companion.is_verified = approved and companion.status == CompanionProfile.Status.APPROVED
    companion.save(update_fields=["is_verified", "updated_at"])
    _log(actor, "verification_approved" if approved else "verification_rejected", f"companion:{companion.pk}")
    return verification


@transaction.atomic
def approve_companion(companion: CompanionProfile, actor) -> CompanionProfile:
    verification = getattr(companion, "verification", None)
    if verification is None or verification.status != VerificationRequest.Status.APPROVED:
        raise ModerationError(f"Check and approve {companion.display_name}'s ID verification first.")
    companion.status = CompanionProfile.Status.APPROVED
    companion.is_verified = True
    companion.rejection_reason = ""
    companion.reviewed_at = timezone.now()
    companion.reviewed_by = actor
    companion.save()
    companion.photos.filter(status=Photo.Status.PENDING).update(status=Photo.Status.APPROVED)
    Member.objects.filter(pk=companion.member_id).update(role=Member.Role.COMPANION)
    _log(actor, "companion_approved", f"companion:{companion.pk}")
    return companion


@transaction.atomic
def reject_companion(companion: CompanionProfile, actor, reason: str) -> CompanionProfile:
    reason = (reason or "").strip()
    if not reason:
        raise ModerationError("Give a reason so the applicant knows what to fix.")
    companion.status = CompanionProfile.Status.REJECTED
    companion.is_verified = False
    companion.rejection_reason = reason[:300]
    companion.reviewed_at = timezone.now()
    companion.reviewed_by = actor
    companion.save()
    _log(actor, "companion_rejected", f"companion:{companion.pk}", reason)
    return companion


@transaction.atomic
def suspend_companion(companion: CompanionProfile, actor, reason: str = "") -> CompanionProfile:
    companion.status = CompanionProfile.Status.SUSPENDED
    companion.is_available_now = False
    companion.reviewed_at = timezone.now()
    companion.reviewed_by = actor
    companion.save()
    _log(actor, "companion_suspended", f"companion:{companion.pk}", reason)
    return companion


def set_photo_status(photo: Photo, actor, *, approved: bool) -> Photo:
    photo.status = Photo.Status.APPROVED if approved else Photo.Status.REJECTED
    photo.save(update_fields=["status"])
    _log(actor, "photo_approved" if approved else "photo_rejected", f"photo:{photo.pk}")
    return photo


def set_review_visibility(review: Review, actor, *, visible: bool) -> Review:
    review.status = Review.Status.VISIBLE if visible else Review.Status.HIDDEN
    review.save(update_fields=["status"])
    _log(actor, "review_shown" if visible else "review_hidden", f"review:{review.pk}")
    return review
