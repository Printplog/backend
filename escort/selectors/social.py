"""Reads for favourites, blocks and settings, plus the shared public-companion card query."""

from datetime import timedelta

from django.db.models import Avg, Count, Prefetch, Q, QuerySet
from django.utils import timezone

from escort.models import Block, CompanionProfile, Favourite, Member, Photo

ONLINE_WINDOW = timedelta(minutes=5)


def public_companions() -> QuerySet[CompanionProfile]:
    """Companions anyone may see: approved and not suspended."""
    return CompanionProfile.objects.filter(status=CompanionProfile.Status.APPROVED, member__is_active=True)


def approved_photos_prefetch(prefix: str = "") -> Prefetch:
    return Prefetch(
        f"{prefix}photos",
        queryset=Photo.objects.filter(status=Photo.Status.APPROVED).order_by("order", "id"),
        to_attr="approved_photos",
    )


def with_card_data(qs: QuerySet[CompanionProfile]) -> QuerySet[CompanionProfile]:
    visible = Q(reviews__status="visible")
    return (
        qs.select_related("member__settings")
        .prefetch_related(approved_photos_prefetch())
        .annotate(
            rating_avg=Avg("reviews__rating", filter=visible),
            review_total=Count("reviews", filter=visible, distinct=True),
        )
    )


def main_photo_url(companion: CompanionProfile) -> str | None:
    photos = getattr(companion, "approved_photos", None)
    if photos is None:
        photos = list(companion.photos.filter(status=Photo.Status.APPROVED).order_by("order", "id")[:1])
    return photos[0].url if photos else None


def is_online(member: Member) -> bool:
    settings = getattr(member, "settings", None)
    if settings is not None and not settings.show_online:
        return False
    return bool(member.last_seen and timezone.now() - member.last_seen < ONLINE_WINDOW)


def last_seen_text(member: Member) -> str:
    """Human 'last active' text; empty when the member hides their status."""
    settings = getattr(member, "settings", None)
    if settings is not None and not settings.show_online:
        return ""
    if not member.last_seen:
        return ""
    delta = timezone.now() - member.last_seen
    if delta < ONLINE_WINDOW:
        return "Online now"
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"Active {minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"Active {hours}h ago"
    days = hours // 24
    return "Active yesterday" if days == 1 else f"Active {days}d ago"


def favourites_for(member: Member) -> QuerySet[Favourite]:
    companions = with_card_data(public_companions())
    return (
        Favourite.objects.filter(member=member, companion__in=public_companions())
        .prefetch_related(Prefetch("companion", queryset=companions))
        .order_by("-created_at", "-id")
    )


def favourite_ids_for(member: Member) -> list[int]:
    return list(
        Favourite.objects.filter(member=member, companion__in=public_companions())
        .order_by("-created_at")
        .values_list("companion_id", flat=True)
    )


def blocks_for(member: Member) -> QuerySet[Block]:
    return Block.objects.filter(blocker=member).select_related("blocked__companion").order_by("-created_at")


def is_blocked_between(a_id: int, b_id: int) -> bool:
    return Block.objects.filter(Q(blocker_id=a_id, blocked_id=b_id) | Q(blocker_id=b_id, blocked_id=a_id)).exists()


def display_name(member: Member) -> str:
    companion = getattr(member, "companion", None)
    return companion.display_name if companion else member.first_name
