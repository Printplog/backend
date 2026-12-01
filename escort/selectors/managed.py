"""Read queries for SharpToolz-managed EliteCompanions profiles."""

import os
from decimal import Decimal

from django.db.models import Avg, Count, Q
from django.utils import timezone

from api.models import SiteSettings, Tool
from escort.models import CompanionProfile, Conversation, Message, Review
from escort.selectors import chat as chat_selectors
from wallet.models import Wallet


def get_monthly_price() -> Decimal:
    tool = Tool.objects.filter(slug="escort").first()
    return tool.price if tool and tool.price else Decimal("15.00")


def get_escort_site_url() -> str:
    configured = (SiteSettings.get_settings().escort_site_url or "").strip().rstrip("/")
    if configured:
        return configured
    return (os.getenv("ESCORT_APP_URL") or os.getenv("ESCORT_FRONTEND_URL") or "").strip().rstrip("/")


def get_wallet_balance(user) -> float:
    wallet = Wallet.objects.filter(user=user).first()
    return float(wallet.spendable_balance) if wallet else 0.0


def sync_expired_profiles(profiles: list[CompanionProfile]) -> None:
    now = timezone.now()
    for profile in profiles:
        if (
            profile.owner_id is not None
            and not profile.is_test
            and profile.subscription_status == CompanionProfile.SubscriptionStatus.ACTIVE
            and profile.subscription_expires_at
            and profile.subscription_expires_at <= now
        ):
            profile.subscription_status = CompanionProfile.SubscriptionStatus.EXPIRED
            profile.save(update_fields=["subscription_status", "updated_at"])


def _base_managed_qs():
    return CompanionProfile.objects.select_related("member", "member__settings", "owner").prefetch_related("photos")


def list_user_profiles(user) -> list[CompanionProfile]:
    profiles = list(_base_managed_qs().filter(owner=user).order_by("-created_at"))
    sync_expired_profiles(profiles)
    return profiles


def get_user_profile(user, profile_id: int) -> CompanionProfile | None:
    profile = _base_managed_qs().filter(owner=user, pk=profile_id).first()
    if profile:
        sync_expired_profiles([profile])
    return profile


def get_admin_profile(profile_id: int) -> CompanionProfile | None:
    profile = _base_managed_qs().filter(pk=profile_id).first()
    if profile:
        sync_expired_profiles([profile])
    return profile


def unread_messages_by_profile(profiles: list[CompanionProfile]) -> dict[int, int]:
    if not profiles:
        return {}
    profile_ids = [p.pk for p in profiles]
    member_by_profile = {p.pk: p.member_id for p in profiles}
    rows = (
        Message.objects.filter(
            conversation__companion_id__in=profile_ids,
            read_at__isnull=True,
        )
        .values("conversation__companion_id", "sender_id")
    )
    counts: dict[int, int] = {}
    for row in rows:
        cid = row["conversation__companion_id"]
        if row["sender_id"] != member_by_profile.get(cid):
            counts[cid] = counts.get(cid, 0) + 1
    return counts


def profile_metrics(companion: CompanionProfile) -> dict:
    visible = Q(status=Review.Status.VISIBLE)
    agg = companion.reviews.aggregate(
        rating_avg=Avg("rating", filter=visible),
        visible_count=Count("id", filter=visible),
        total_count=Count("id"),
    )
    conversations_count = Conversation.objects.filter(companion=companion, last_message_at__isnull=False).count()
    unread_count = (
        Message.objects.filter(conversation__companion=companion, read_at__isnull=True)
        .exclude(sender_id=companion.member_id)
        .count()
    )
    rating_avg = agg["rating_avg"]
    return {
        "profile_views": companion.profile_views,
        "favourites": companion.favourited_by.count(),
        "conversations": conversations_count,
        "unread_messages": unread_count,
        "rating": round(float(rating_avg), 1) if rating_avg is not None else None,
        "review_count": int(agg["visible_count"] or 0),
        "total_review_count": int(agg["total_count"] or 0),
    }


def list_profile_reviews(companion: CompanionProfile) -> list[Review]:
    return list(companion.reviews.order_by("-created_at", "-id"))


def list_profile_conversations(companion: CompanionProfile):
    return list(chat_selectors.conversations_for(companion.member))


def list_admin_profiles(*, search: str = "", status_filter: str = "all") -> tuple[list[CompanionProfile], dict]:
    base_qs = _base_managed_qs()
    all_profiles = list(base_qs.order_by("-created_at"))
    sync_expired_profiles(all_profiles)

    unread_by_profile = unread_messages_by_profile(all_profiles)

    def _is_hidden(p: CompanionProfile) -> bool:
        settings_row = getattr(p.member, "settings", None)
        return settings_row is not None and not settings_row.show_in_search

    stats = {
        "total_profiles": len(all_profiles),
        "live_profiles": sum(1 for p in all_profiles if p.effective_subscription_status == "active"),
        "showcase_profiles": sum(1 for p in all_profiles if p.owner_id is None),
        "test_profiles": sum(1 for p in all_profiles if p.effective_subscription_status == "test"),
        "expired_profiles": sum(1 for p in all_profiles if p.effective_subscription_status == "expired"),
        "hidden_profiles": sum(1 for p in all_profiles if _is_hidden(p)),
        "unread_messages_total": sum(unread_by_profile.values()),
    }

    filtered_qs = base_qs
    clean_search = search.strip()
    if clean_search:
        filtered_qs = filtered_qs.filter(
            Q(display_name__icontains=clean_search)
            | Q(city__icontains=clean_search)
            | Q(member__email__icontains=clean_search)
            | Q(owner__username__icontains=clean_search)
            | Q(owner__email__icontains=clean_search)
        )
    filtered = list(filtered_qs.order_by("-created_at"))
    sync_expired_profiles(filtered)

    if status_filter in ("active", "live"):
        filtered = [p for p in filtered if p.effective_subscription_status == "active"]
    elif status_filter == "showcase":
        filtered = [p for p in filtered if p.owner_id is None]
    elif status_filter == "user_owned":
        filtered = [p for p in filtered if p.owner_id is not None]
    elif status_filter == "not_available":
        filtered = [p for p in filtered if p.availability == CompanionProfile.Availability.NOT_AVAILABLE]
    elif status_filter == "test":
        filtered = [p for p in filtered if p.effective_subscription_status == "test"]
    elif status_filter == "expired":
        filtered = [p for p in filtered if p.effective_subscription_status == "expired"]
    elif status_filter == "hidden":
        filtered = [p for p in filtered if _is_hidden(p)]
    elif status_filter == "unread":
        filtered = [p for p in filtered if unread_by_profile.get(p.pk, 0) > 0]

    return filtered, stats
