"""Workflows for a companion managing their own application and profile."""

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from escort.models import CompanionProfile, Member, Photo, VerificationRequest
from escort.models.companion import MAX_PHOTOS, MIN_PHOTOS
from escort.serializers.companion_self import BIO_MIN
from escort.services import images

EDITABLE_APPLICATION_STATUSES = {CompanionProfile.Status.DRAFT, CompanionProfile.Status.REJECTED}


def _ensure_editable(companion: CompanionProfile) -> None:
    if companion.status not in EDITABLE_APPLICATION_STATUSES:
        raise ValidationError({"detail": "Your application has already been submitted. Edit your profile from the dashboard."})


@transaction.atomic
def save_application(member: Member, data: dict) -> CompanionProfile:
    companion = CompanionProfile.objects.select_for_update().filter(member=member).first()
    if companion is None:
        companion = CompanionProfile(member=member, display_name=data.get("display_name") or member.first_name)
    else:
        _ensure_editable(companion)
    for field, value in data.items():
        setattr(companion, field, value)
    companion.save()
    if member.role != Member.Role.COMPANION:
        member.role = Member.Role.COMPANION
        member.save(update_fields=["role"])
    return companion


def _application_errors(companion: CompanionProfile) -> dict:
    errors: dict[str, str] = {}
    if not companion.display_name or len(companion.display_name.strip()) < 2:
        errors["display_name"] = "Add your first name."
    if not companion.age or companion.age < 18:
        errors["age"] = "You must be 18 or older."
    if not companion.city:
        errors["city"] = "Add your city."
    if len(companion.bio or "") < BIO_MIN:
        errors["bio"] = f"Write at least {BIO_MIN} characters about yourself."
    if not companion.hourly_rate:
        errors["hourly_rate"] = "Set your hourly rate."
    if not companion.services:
        errors["services"] = "Choose at least one kind of date."
    if not companion.available_days:
        errors["available_days"] = "Choose the days you are usually free."
    photo_count = companion.photos.count()
    if photo_count < MIN_PHOTOS:
        errors["photos"] = f"Add at least {MIN_PHOTOS} photos."
    elif photo_count > MAX_PHOTOS:
        errors["photos"] = f"Use at most {MAX_PHOTOS} photos."
    verification = getattr(companion, "verification", None)
    if verification is None or not verification.id_document or not verification.selfie:
        errors["verification"] = "Upload your ID and a selfie."
    elif not (verification.confirmed_adult and verification.confirmed_own_photos and verification.accepted_terms):
        errors["verification"] = "Tick all three confirmations."
    return errors


@transaction.atomic
def submit_application(member: Member) -> CompanionProfile:
    companion = CompanionProfile.objects.select_for_update().filter(member=member).first()
    if companion is None:
        raise ValidationError({"detail": "Start your application first."})
    _ensure_editable(companion)
    errors = _application_errors(companion)
    if errors:
        raise ValidationError(errors)
    companion.status = CompanionProfile.Status.PENDING
    companion.submitted_at = timezone.now()
    companion.rejection_reason = ""
    companion.save(update_fields=["status", "submitted_at", "rejection_reason", "updated_at"])
    VerificationRequest.objects.filter(companion=companion).update(status=VerificationRequest.Status.PENDING)
    return companion


def _normalise_order(companion: CompanionProfile) -> None:
    for index, photo in enumerate(companion.photos.order_by("order", "id")):
        if photo.order != index:
            Photo.objects.filter(pk=photo.pk).update(order=index)


@transaction.atomic
def add_photo(companion: CompanionProfile, upload) -> Photo:
    # Lock the profile row so two parallel uploads can't both pass the limit.
    CompanionProfile.objects.select_for_update().filter(pk=companion.pk).first()
    if companion.photos.count() >= MAX_PHOTOS:
        raise ValidationError({"image": f"You can have at most {MAX_PHOTOS} photos. Remove one first."})
    content = images.process_photo(upload)
    highest = companion.photos.aggregate(m=Max("order"))["m"]
    next_order = 0 if highest is None else highest + 1
    photo = Photo(companion=companion, order=next_order, status=Photo.Status.PENDING)
    photo.image.save(content.name, content, save=False)
    photo.save()
    return photo


@transaction.atomic
def delete_photo(photo: Photo) -> None:
    companion = photo.companion
    if photo.image:
        photo.image.delete(save=False)
    photo.delete()
    _normalise_order(companion)


@transaction.atomic
def make_main(photo: Photo) -> None:
    others = list(photo.companion.photos.exclude(pk=photo.pk).order_by("order", "id"))
    Photo.objects.filter(pk=photo.pk).update(order=0)
    for index, other in enumerate(others, start=1):
        Photo.objects.filter(pk=other.pk).update(order=index)


@transaction.atomic
def reorder_photos(companion: CompanionProfile, ids: list[int]) -> None:
    current = set(companion.photos.values_list("id", flat=True))
    if set(ids) != current or len(ids) != len(current):
        raise ValidationError({"ids": "Send every photo id exactly once."})
    for index, photo_id in enumerate(ids):
        Photo.objects.filter(pk=photo_id, companion=companion).update(order=index)


@transaction.atomic
def save_verification(companion: CompanionProfile, data: dict) -> VerificationRequest:
    verification, _ = VerificationRequest.objects.get_or_create(companion=companion)
    if verification.status == VerificationRequest.Status.APPROVED:
        raise ValidationError({"detail": "Your identity is already verified."})
    for field, allow_pdf in (("id_document", True), ("selfie", False)):
        upload = data.get(field)
        if upload is None:
            continue
        content = images.process_document(upload, field, allow_pdf=allow_pdf)
        old = getattr(verification, field)
        if old:
            old.delete(save=False)
        getattr(verification, field).save(content.name, content, save=False)
    for flag in ("confirmed_adult", "confirmed_own_photos", "accepted_terms"):
        if flag in data:
            setattr(verification, flag, data[flag])
    verification.status = VerificationRequest.Status.PENDING
    verification.save()
    return verification


def update_profile(companion: CompanionProfile, data: dict) -> CompanionProfile:
    for field, value in data.items():
        setattr(companion, field, value)
    companion.save()
    return companion


def set_available(companion: CompanionProfile, available: bool) -> CompanionProfile:
    companion.is_available_now = available
    companion.save(update_fields=["is_available_now", "updated_at"])
    return companion
