"""Reads for conversations and messages. Participants only."""

from django.db.models import Count, F, OuterRef, Prefetch, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404

from escort.models import CompanionProfile, Conversation, Member, Message

from .social import approved_photos_prefetch


def _participant_filter(member: Member) -> Q:
    return Q(member=member) | Q(companion__member=member)


def _annotated(member: Member) -> QuerySet[Conversation]:
    """Conversations with everything the inbox row needs, in a constant number of queries."""
    latest = Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at", "-id")
    companions = CompanionProfile.objects.select_related("member__settings").prefetch_related(approved_photos_prefetch())
    return (
        Conversation.objects.select_related("member__settings", "member__companion")
        .prefetch_related(Prefetch("companion", queryset=companions))
        .annotate(
            unread_count=Count(
                "messages", filter=Q(messages__read_at__isnull=True) & ~Q(messages__sender=member), distinct=True
            ),
            last_text=Subquery(latest.values("text")[:1]),
            last_sender_id=Subquery(latest.values("sender_id")[:1]),
            last_created_at=Subquery(latest.values("created_at")[:1]),
            activity=Coalesce(F("last_message_at"), F("created_at")),
        )
    )


def conversations_for(member: Member) -> QuerySet[Conversation]:
    """The inbox, newest activity first. A companion only sees a thread once the member has written."""
    return (
        _annotated(member)
        .filter(Q(member=member) | Q(companion__member=member, last_message_at__isnull=False))
        .order_by("-activity", "-id")
    )


def conversation_for(member: Member, conversation_id: int) -> Conversation:
    """One inbox row; 404 for anyone who isn't a participant."""
    return get_object_or_404(_annotated(member).filter(_participant_filter(member)), pk=conversation_id)


def participant_conversation(member: Member, conversation_id: int) -> Conversation:
    """Plain conversation row for writes; 404 for non-participants."""
    return get_object_or_404(
        Conversation.objects.select_related("companion__member", "member").filter(_participant_filter(member)),
        pk=conversation_id,
    )


def total_unread(member: Member) -> int:
    return (
        Message.objects.filter(conversation__in=Conversation.objects.filter(_participant_filter(member)))
        .filter(read_at__isnull=True)
        .exclude(sender=member)
        .count()
    )


def messages_page(
    conversation: Conversation, *, before: int | None, after: int | None, limit: int
) -> tuple[list[Message], bool]:
    """Ascending messages. `after` = only newer ones (polling); otherwise the newest page, or older than `before`."""
    qs = Message.objects.filter(conversation=conversation)
    if after is not None:
        rows = list(qs.filter(id__gt=after).order_by("id")[: limit + 1])
        return rows[:limit], len(rows) > limit
    if before is not None:
        qs = qs.filter(id__lt=before)
    rows = list(qs.order_by("-id")[: limit + 1])
    return list(reversed(rows[:limit])), len(rows) > limit
