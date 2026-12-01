"""Chat workflows: starting conversations, sending, reading, and the safety filter."""

import re

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from escort.models import CompanionProfile, Conversation, Member, Message
from escort.realtime import publish_escort_message, publish_escort_read
from escort.selectors.social import is_blocked_between, public_companions

# Things scammers use to move people off the platform or ask for money. Flagged
# messages are still delivered but land in the moderators' queue.
_PHONE = re.compile(r"(?:\+?\d[\s().-]*){8,}")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PAYMENT = re.compile(
    r"\b(cash\s?app|venmo|zelle|paypal|gift\s?cards?|wire\s?transfer|western\s?union|crypto|bitcoin|btc|usdt|"
    r"send\s+(?:me\s+)?money)\b",
    re.IGNORECASE,
)

BLOCKED_MESSAGE = "You can't message this member."


def is_suspicious(text: str) -> bool:
    return bool(_PHONE.search(text) or _EMAIL.search(text) or _PAYMENT.search(text))


def start_conversation(member: Member, companion_id: int) -> Conversation:
    companion = get_object_or_404(public_companions(), pk=companion_id)
    if companion.member_id == member.pk:
        raise ValidationError({"companion_id": "You can't start a chat with your own profile."})
    if is_blocked_between(member.pk, companion.member_id):
        raise PermissionDenied(BLOCKED_MESSAGE)
    conversation, _ = Conversation.objects.get_or_create(member=member, companion=companion)
    return conversation


def _assert_can_send(member: Member, conversation: Conversation) -> None:
    other_id = conversation.other_user_id(member.pk)
    if is_blocked_between(member.pk, other_id):
        raise PermissionDenied(BLOCKED_MESSAGE)
    companion = conversation.companion
    if companion.status != CompanionProfile.Status.APPROVED or not Member.objects.filter(pk=other_id, is_active=True).exists():
        raise PermissionDenied("This member is no longer available.")


@transaction.atomic
def send_message(member: Member, conversation: Conversation, text: str) -> Message:
    _assert_can_send(member, conversation)
    message = Message.objects.create(
        conversation=conversation, sender=member, text=text, is_flagged=is_suspicious(text)
    )
    Conversation.objects.filter(pk=conversation.pk).update(last_message_at=message.created_at)
    transaction.on_commit(lambda: publish_escort_message(conversation, message))
    return message


def mark_read(member: Member, conversation: Conversation) -> int:
    updated = (
        Message.objects.filter(conversation=conversation, read_at__isnull=True)
        .exclude(sender=member)
        .update(read_at=timezone.now())
    )
    if updated > 0:
        publish_escort_read(conversation, reader_member_id=member.pk)
    return updated
