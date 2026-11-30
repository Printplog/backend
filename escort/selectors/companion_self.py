"""Reads for a companion managing their own profile."""

from django.db.models import Avg, Count, Q

from escort.models import CompanionProfile, Member, Message, Review


def own_profile(member: Member) -> CompanionProfile | None:
    return CompanionProfile.objects.filter(member=member).select_related("member").first()


def stats(companion: CompanionProfile) -> dict:
    reviews = companion.reviews.filter(status=Review.Status.VISIBLE).aggregate(avg=Avg("rating"), count=Count("id"))
    unread = (
        Message.objects.filter(conversation__companion=companion, read_at__isnull=True)
        .exclude(sender_id=companion.member_id)
        .count()
    )
    return {
        "profile_views": companion.profile_views,
        "favourites": companion.favourited_by.count(),
        "conversations": companion.conversations.filter(Q(messages__isnull=False)).distinct().count(),
        "unread_messages": unread,
        "rating": round(float(reviews["avg"]), 1) if reviews["avg"] is not None else None,
        "review_count": reviews["count"],
    }
