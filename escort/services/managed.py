"""Business workflows for SharpToolz-controlled EliteCompanions profiles."""

import logging
import smtplib
import uuid
from datetime import timedelta

from django.conf import settings as django_settings
from django.db import transaction as db_transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.html import escape
from rest_framework.exceptions import ValidationError

from api.models import SiteSettings
from api.utils.email_service import send_smtp_email
from escort.models import CompanionProfile, Member, MemberSession, MemberSettings, Photo, Review
from escort.models.companion import MAX_PHOTOS, RATE_MAX, RATE_MIN
from escort.selectors import chat as chat_selectors
from escort.selectors import managed as managed_selectors
from escort.serializers.companion_self import DAY_OPTIONS, SERVICE_OPTIONS
from escort.services import chat as chat_service
from escort.services import companion_self as companion_self_service
from escort.services import images
from wallet.models import Wallet

logger = logging.getLogger(__name__)

SUBSCRIPTION_CYCLE_DAYS = 30
ALLOWED_TAGS = set(CompanionProfile.Tag.values)
ALLOWED_AVAILABILITY = set(CompanionProfile.Availability.values)


class EscortEmailError(Exception):
    pass


def _clean_string_list(raw, *, allowed: set[str] | None = None, max_items: int = 20, max_len: int = 50) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("Expected a list.")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        val = str(item or "").strip()
        if not val:
            continue
        if len(val) > max_len:
            val = val[:max_len]
        if allowed is not None and val not in allowed:
            raise ValueError(f"Invalid option: {val}")
        if val not in seen:
            seen.add(val)
            cleaned.append(val)
        if len(cleaned) >= max_items:
            break
    return cleaned


def _parse_optional_int(raw, *, minimum: int, maximum: int, field_label: str) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_label} must be a whole number.") from exc
    if value < minimum or value > maximum:
        raise ValueError(f"{field_label} must be between {minimum} and {maximum}.")
    return value


def _extract_profile_fields(data: dict, *, partial: bool) -> dict:
    out: dict = {}

    if "display_name" in data or not partial:
        display_name = str(data.get("display_name") or "").strip()
        if len(display_name) < 2 or len(display_name) > 40:
            raise ValueError("Display name must be between 2 and 40 characters.")
        out["display_name"] = display_name

    if "age" in data:
        out["age"] = _parse_optional_int(data.get("age"), minimum=18, maximum=99, field_label="Age")
    elif not partial:
        out["age"] = 24

    if "city" in data:
        out["city"] = str(data.get("city") or "").strip()[:80]
    elif not partial:
        out["city"] = "New York, NY"

    if "bio" in data:
        out["bio"] = str(data.get("bio") or "").strip()[:600]

    for attr, max_len in (("height", 16), ("body_type", 32), ("hair", 32), ("eyes", 32)):
        if attr in data:
            out[attr] = str(data.get(attr) or "").strip()[:max_len]

    if "languages" in data:
        out["languages"] = _clean_string_list(data.get("languages"), max_items=10, max_len=30)
    elif not partial:
        out["languages"] = ["English"]

    if "hourly_rate" in data:
        out["hourly_rate"] = _parse_optional_int(
            data.get("hourly_rate"), minimum=RATE_MIN, maximum=RATE_MAX, field_label="Hourly rate"
        )
    elif not partial:
        out["hourly_rate"] = 500

    if "services" in data:
        out["services"] = _clean_string_list(
            data.get("services"), allowed=set(SERVICE_OPTIONS), max_items=len(SERVICE_OPTIONS)
        )
    elif not partial:
        out["services"] = ["Dinner Dates", "Romantic Evenings"]

    if "available_days" in data:
        out["available_days"] = _clean_string_list(
            data.get("available_days"), allowed=set(DAY_OPTIONS), max_items=len(DAY_OPTIONS)
        )
    elif not partial:
        out["available_days"] = ["Fri", "Sat", "Sun"]

    if "availability" in data:
        avail = str(data.get("availability") or "").strip()
        if avail not in ALLOWED_AVAILABILITY:
            raise ValueError("Invalid availability option.")
        out["availability"] = avail
    elif not partial:
        out["availability"] = CompanionProfile.Availability.BY_APPOINTMENT

    if "availability_note" in data:
        out["availability_note"] = str(data.get("availability_note") or "").strip()[:200]

    if "is_available_now" in data:
        out["is_available_now"] = bool(data.get("is_available_now"))

    if out.get("availability") == CompanionProfile.Availability.NOT_AVAILABLE:
        out["is_available_now"] = False

    if "is_verified" in data:
        out["is_verified"] = bool(data.get("is_verified"))

    if "tags" in data:
        out["tags"] = _clean_string_list(data.get("tags"), allowed=ALLOWED_TAGS, max_items=len(ALLOWED_TAGS))

    if "profile_views" in data:
        views = _parse_optional_int(
            data.get("profile_views"), minimum=0, maximum=10_000_000, field_label="Profile views"
        )
        out["profile_views"] = 0 if views is None else views

    return out


@db_transaction.atomic
def create_managed_profile(*, user, data: dict, admin_mode: bool = False) -> CompanionProfile:
    is_test = bool(data.get("test", not admin_mode))
    raw_email = str(data.get("email") or "").strip().lower()
    if not raw_email or "@" not in raw_email:
        raise ValueError("Please enter a valid sign-in email address.")
    if Member.objects.filter(email__iexact=raw_email).exists():
        raise ValueError("That sign-in email is already in use on EliteCompanions. Choose a unique email.")

    password = str(data.get("password") or "").strip()
    if len(password) < 4:
        raise ValueError("Please set a sign-in password of at least 4 characters.")

    fields = _extract_profile_fields(data, partial=False)
    if admin_mode and "availability" not in data:
        fields["availability"] = CompanionProfile.Availability.NOT_AVAILABLE
        fields["is_available_now"] = False
    show_in_search = bool(data.get("show_in_search", True))
    now = timezone.now()

    if admin_mode:
        if is_test:
            sub_status = CompanionProfile.SubscriptionStatus.TEST
            sub_start = None
            sub_expires = None
        else:
            sub_status = CompanionProfile.SubscriptionStatus.ACTIVE
            sub_start = now
            sub_expires = now + timedelta(days=3650)
    elif not is_test:
        price = managed_selectors.get_monthly_price()
        wallet = Wallet.objects.select_for_update().filter(user=user).first()
        if not wallet or wallet.spendable_balance < price:
            raise PermissionError(
                f"Insufficient wallet balance. Monthly Live subscription is ${price:.2f}/month. Fund your wallet with crypto to continue."
            )
        wallet.debit(
            price,
            description=f"EliteCompanions Profile ({raw_email}) - Monthly Live Subscription (30 days)",
        )
        sub_status = CompanionProfile.SubscriptionStatus.ACTIVE
        sub_start = now
        sub_expires = now + timedelta(days=SUBSCRIPTION_CYCLE_DAYS)
    else:
        sub_status = CompanionProfile.SubscriptionStatus.TEST
        sub_start = None
        sub_expires = None

    member = Member(
        email=raw_email,
        first_name=fields["display_name"][:40],
        role=Member.Role.COMPANION,
        email_verified=True,
        confirmed_adult=True,
        is_active=True,
    )
    member.set_password(password)
    member.save()

    MemberSettings.objects.update_or_create(
        member=member,
        defaults={
            "show_in_search": show_in_search,
            "show_online": bool(data.get("show_online", not admin_mode)),
        },
    )

    companion = CompanionProfile.objects.create(
        member=member,
        owner=None if admin_mode else user,
        managed_password=password,
        auth_token=uuid.uuid4().hex,
        is_test=is_test,
        subscription_status=sub_status,
        subscription_started_at=sub_start,
        subscription_expires_at=sub_expires,
        status=CompanionProfile.Status.APPROVED,
        submitted_at=now,
        reviewed_at=now,
        reviewed_by=user,
        **fields,
    )
    return companion


@db_transaction.atomic
def update_managed_profile(*, companion: CompanionProfile, data: dict) -> CompanionProfile:
    member = companion.member
    member_update_fields: list[str] = []

    if "email" in data and str(data.get("email") or "").strip():
        new_email = str(data["email"]).strip().lower()
        if "@" not in new_email:
            raise ValueError("Please enter a valid sign-in email address.")
        if Member.objects.filter(email__iexact=new_email).exclude(pk=member.pk).exists():
            raise ValueError("Another EliteCompanions account already uses that sign-in email.")
        if new_email != member.email:
            member.email = new_email
            member.email_verified = True
            member_update_fields.extend(["email", "email_verified"])

    if "password" in data and str(data.get("password") or "").strip():
        new_password = str(data["password"]).strip()
        if len(new_password) < 4:
            raise ValueError("Sign-in password must be at least 4 characters.")
        if new_password != companion.managed_password:
            member.set_password(new_password)
            companion.managed_password = new_password
            member_update_fields.append("password")

    if "is_active" in data:
        next_active = bool(data["is_active"])
        if next_active != member.is_active:
            member.is_active = next_active
            member_update_fields.append("is_active")
            if not next_active:
                MemberSession.objects.filter(member=member).delete()

    fields = _extract_profile_fields(data, partial=True)
    for attr, value in fields.items():
        setattr(companion, attr, value)

    if "display_name" in fields and fields["display_name"][:40] != member.first_name:
        member.first_name = fields["display_name"][:40]
        member_update_fields.append("first_name")

    if member_update_fields:
        member.save(update_fields=list(dict.fromkeys(member_update_fields)))

    if "show_in_search" in data:
        settings_row, _ = MemberSettings.objects.get_or_create(member=member)
        next_show = bool(data["show_in_search"])
        if settings_row.show_in_search != next_show:
            settings_row.show_in_search = next_show
            settings_row.save(update_fields=["show_in_search"])

    if "show_online" in data:
        settings_row, _ = MemberSettings.objects.get_or_create(member=member)
        next_online = bool(data["show_online"])
        if settings_row.show_online != next_online:
            settings_row.show_online = next_online
            settings_row.save(update_fields=["show_online"])

    companion.save()
    return companion


@db_transaction.atomic
def delete_managed_profile(companion: CompanionProfile) -> None:
    for photo in companion.photos.all():
        if photo.image:
            photo.image.delete(save=False)
    member = companion.member
    member.delete()


@db_transaction.atomic
def upgrade_managed_profile(*, user, companion: CompanionProfile) -> CompanionProfile:
    if companion.is_live:
        return companion

    price = managed_selectors.get_monthly_price()
    now = timezone.now()
    wallet = Wallet.objects.select_for_update().filter(user=user).first()
    if not wallet or wallet.spendable_balance < price:
        raise PermissionError(
            f"Insufficient wallet balance. Monthly Live subscription is ${price:.2f}/month. Fund your wallet with crypto to continue."
        )
    wallet.debit(
        price,
        description=f"EliteCompanions Profile ({companion.member.email}) - Live Monthly Activation (30 days)",
    )
    companion.is_test = False
    companion.subscription_status = CompanionProfile.SubscriptionStatus.ACTIVE
    companion.subscription_started_at = now
    companion.subscription_expires_at = now + timedelta(days=SUBSCRIPTION_CYCLE_DAYS)
    companion.save()
    return companion


@db_transaction.atomic
def renew_managed_profile(*, user, companion: CompanionProfile) -> CompanionProfile:
    price = managed_selectors.get_monthly_price()
    now = timezone.now()
    base_time = (
        companion.subscription_expires_at
        if companion.subscription_expires_at and companion.subscription_expires_at > now
        else now
    )
    new_expiry = base_time + timedelta(days=SUBSCRIPTION_CYCLE_DAYS)

    wallet = Wallet.objects.select_for_update().filter(user=user).first()
    if not wallet or wallet.spendable_balance < price:
        raise PermissionError(
            f"Insufficient wallet balance. Monthly renewal is ${price:.2f}. Fund your wallet with crypto to renew."
        )
    wallet.debit(
        price,
        description=f"EliteCompanions Profile ({companion.member.email}) - Monthly Subscription Renewal (30 days)",
    )
    companion.is_test = False
    companion.subscription_status = CompanionProfile.SubscriptionStatus.ACTIVE
    if not companion.subscription_started_at:
        companion.subscription_started_at = now
    companion.subscription_expires_at = new_expiry
    companion.save()
    return companion


@db_transaction.atomic
def admin_update_subscription(*, companion: CompanionProfile, action: str, days: int = SUBSCRIPTION_CYCLE_DAYS) -> CompanionProfile:
    now = timezone.now()
    clean_days = max(1, min(365, int(days or SUBSCRIPTION_CYCLE_DAYS)))
    if action == "activate":
        companion.is_test = False
        companion.subscription_status = CompanionProfile.SubscriptionStatus.ACTIVE
        companion.subscription_started_at = companion.subscription_started_at or now
        companion.subscription_expires_at = now + timedelta(days=clean_days)
    elif action == "extend":
        base = (
            companion.subscription_expires_at
            if companion.subscription_expires_at and companion.subscription_expires_at > now
            else now
        )
        companion.is_test = False
        companion.subscription_status = CompanionProfile.SubscriptionStatus.ACTIVE
        companion.subscription_started_at = companion.subscription_started_at or now
        companion.subscription_expires_at = base + timedelta(days=clean_days)
    elif action == "set_test":
        companion.is_test = True
        companion.subscription_status = CompanionProfile.SubscriptionStatus.TEST
        companion.subscription_expires_at = None
    elif action == "expire":
        companion.is_test = False
        companion.subscription_status = CompanionProfile.SubscriptionStatus.EXPIRED
        companion.subscription_expires_at = now - timedelta(seconds=1)
    else:
        raise ValueError("Invalid action. Use activate, extend, set_test, or expire.")
    companion.save()
    return companion


@db_transaction.atomic
def add_managed_photo(companion: CompanionProfile, upload) -> Photo:
    CompanionProfile.objects.select_for_update().filter(pk=companion.pk).first()
    if companion.photos.count() >= MAX_PHOTOS:
        raise ValidationError({"image": f"You can have at most {MAX_PHOTOS} photos. Remove one first."})
    content = images.process_photo(upload)
    highest = companion.photos.aggregate(m=Max("order"))["m"]
    next_order = 0 if highest is None else highest + 1
    photo = Photo(companion=companion, order=next_order, status=Photo.Status.APPROVED)
    photo.image.save(content.name, content, save=False)
    photo.save()
    return photo


def delete_managed_photo(photo: Photo) -> None:
    companion_self_service.delete_photo(photo)


def make_main_photo(photo: Photo) -> None:
    companion_self_service.make_main(photo)


def reorder_managed_photos(companion: CompanionProfile, ids: list[int]) -> None:
    companion_self_service.reorder_photos(companion, ids)


def create_managed_review(companion: CompanionProfile, data: dict) -> Review:
    author_name = str(data.get("author_name") or "").strip()
    if len(author_name) < 2 or len(author_name) > 40:
        raise ValueError("Reviewer name must be between 2 and 40 characters.")
    rating = _parse_optional_int(data.get("rating"), minimum=1, maximum=5, field_label="Rating")
    if rating is None:
        raise ValueError("Rating must be between 1 and 5.")
    comment = str(data.get("comment") or "").strip()
    if len(comment) < 10 or len(comment) > 600:
        raise ValueError("Review comment must be between 10 and 600 characters.")
    verified = bool(data.get("verified", True))
    status_val = str(data.get("status") or Review.Status.VISIBLE)
    if status_val not in Review.Status.values:
        status_val = Review.Status.VISIBLE
    days_ago = _parse_optional_int(data.get("days_ago"), minimum=0, maximum=730, field_label="Days ago")

    review = Review.objects.create(
        author=None,
        companion=companion,
        author_name=author_name,
        rating=rating,
        comment=comment,
        verified=verified,
        status=status_val,
    )
    if days_ago:
        Review.objects.filter(pk=review.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
        review.refresh_from_db()
    return review


def update_managed_review(review: Review, data: dict) -> Review:
    if "author_name" in data:
        author_name = str(data.get("author_name") or "").strip()
        if len(author_name) < 2 or len(author_name) > 40:
            raise ValueError("Reviewer name must be between 2 and 40 characters.")
        review.author_name = author_name
    if "rating" in data:
        rating = _parse_optional_int(data.get("rating"), minimum=1, maximum=5, field_label="Rating")
        if rating is None:
            raise ValueError("Rating must be between 1 and 5.")
        review.rating = rating
    if "comment" in data:
        comment = str(data.get("comment") or "").strip()
        if len(comment) < 10 or len(comment) > 600:
            raise ValueError("Review comment must be between 10 and 600 characters.")
        review.comment = comment
    if "verified" in data:
        review.verified = bool(data["verified"])
    if "status" in data:
        next_status = str(data["status"])
        if next_status not in Review.Status.values:
            raise ValueError("Invalid review status.")
        review.status = next_status
    review.save()
    return review


def send_managed_reply(companion: CompanionProfile, conversation_id: int, text: str):
    conversation = chat_selectors.participant_conversation(companion.member, conversation_id)
    if conversation.companion_id != companion.pk:
        raise ValidationError({"detail": "Conversation does not belong to this profile."})
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValidationError({"text": "Message cannot be empty."})
    if len(clean_text) > 1000:
        raise ValidationError({"text": "Message cannot exceed 1000 characters."})
    chat_service.mark_read(companion.member, conversation)
    return chat_service.send_message(companion.member, conversation, clean_text)


def mark_managed_conversation_read(companion: CompanionProfile, conversation_id: int) -> int:
    conversation = chat_selectors.participant_conversation(companion.member, conversation_id)
    if conversation.companion_id != companion.pk:
        raise ValidationError({"detail": "Conversation does not belong to this profile."})
    return chat_service.mark_read(companion.member, conversation)


def send_managed_credentials_email(companion: CompanionProfile) -> str:
    portal_url = managed_selectors.get_escort_site_url() or "https://escort.sharptoolz.com"
    login_url = f"{portal_url}/?auth=login"
    site_settings = SiteSettings.get_settings()
    from_email = (
        getattr(django_settings, "ESCORT_FROM_EMAIL", None)
        or getattr(django_settings, "DEFAULT_FROM_EMAIL", None)
        or (site_settings.support_email or "noreply@sharptoolz.com")
    )

    display_name = escape(companion.display_name)
    email_safe = escape(companion.member.email)
    password_safe = escape(companion.managed_password or "(set via reset)")
    portal_safe = escape(portal_url)
    login_safe = escape(login_url)

    html = (
        "<div style=\"font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 560px; margin: 0 auto; padding: 24px; color: #111827;\">"
        "<h2 style=\"margin: 0 0 12px; color: #be185d;\">EliteCompanions Account Ready</h2>"
        f"<p style=\"margin: 0 0 16px; line-height: 1.5;\">Your companion profile for <strong>{display_name}</strong> is ready.</p>"
        "<div style=\"background: #fdf2f8; border: 1px solid #fbcfe8; padding: 16px; margin-bottom: 18px;\">"
        f"<p style=\"margin: 0 0 6px;\"><strong>Website:</strong> <a href=\"{portal_safe}\">{portal_safe}</a></p>"
        f"<p style=\"margin: 0 0 6px;\"><strong>Sign-in Email:</strong> {email_safe}</p>"
        f"<p style=\"margin: 0;\"><strong>Password:</strong> {password_safe}</p>"
        "</div>"
        f"<p style=\"margin: 0;\"><a href=\"{login_safe}\" style=\"display: inline-block; background: #db2777; color: #ffffff; text-decoration: none; padding: 10px 18px; font-weight: 600;\">Sign In to EliteCompanions</a></p>"
        "</div>"
    )
    text = (
        f"Your EliteCompanions profile for {companion.display_name} is ready.\n\n"
        f"Website: {portal_url}\n"
        f"Sign-in Email: {companion.member.email}\n"
        f"Password: {companion.managed_password or '(use password reset)'}\n"
    )

    try:
        send_smtp_email(
            from_email=from_email,
            recipient=companion.member.email,
            subject=f"Your EliteCompanions Sign-In Details ({companion.display_name})",
            html=html,
            text=text,
        )
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        logger.exception("Failed sending EliteCompanions credentials email to %s", companion.member.email)
        raise EscortEmailError("Could not deliver credentials email right now.") from exc

    companion.credentials_email_sent_at = timezone.now()
    companion.save(update_fields=["credentials_email_sent_at", "updated_at"])
    return companion.member.email
