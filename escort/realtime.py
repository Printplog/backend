"""Real-time Pusher helpers for EliteCompanions & SharpToolz companion chat."""

import logging
import re
import threading
import time

from django.conf import settings

from api.utils.support_realtime import (
    _publish_pusher_event,
    authorize_private_channel,
    owner_channel,
    public_realtime_config,
)
from escort.models import Conversation, MemberSettings, Message

logger = logging.getLogger(__name__)

_CONV_CHANNEL_RE = re.compile(r"^private-escort-conv-(\d+)$")
_MEMBER_CHANNEL_RE = re.compile(r"^private-escort-member-(\d+)$")


def conversation_channel(conversation_id: int) -> str:
    return f"private-escort-conv-{int(conversation_id)}"


def member_channel(member_id: int) -> str:
    return f"private-escort-member-{int(member_id)}"


def parse_conversation_channel(channel_name: str) -> int | None:
    match = _CONV_CHANNEL_RE.match(str(channel_name or "").strip())
    return int(match.group(1)) if match else None


def parse_member_channel(channel_name: str) -> int | None:
    match = _MEMBER_CHANNEL_RE.match(str(channel_name or "").strip())
    return int(match.group(1)) if match else None


def _dispatch_realtime(fn) -> None:
    """Publish asynchronously in live traffic, and synchronously during tests."""
    if getattr(settings, "TESTING", False):
        fn()
        return

    def _runner():
        try:
            fn()
        except Exception:
            logger.exception("Escort Pusher dispatch failed")

    threading.Thread(target=_runner, daemon=True).start()


def _dedupe_channels(channels: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for ch in channels:
        if ch and ch not in seen:
            seen.add(ch)
            ordered.append(ch)
    return ordered


def _chat_channels(conversation: Conversation) -> list[str]:
    companion = conversation.companion
    channels = [
        conversation_channel(conversation.pk),
        member_channel(conversation.member_id),
        member_channel(companion.member_id),
    ]
    if companion.owner_id:
        channels.append(owner_channel(companion.owner_id))
    return _dedupe_channels(channels)


def publish_escort_message(conversation: Conversation, message: Message) -> None:
    channels = _chat_channels(conversation)
    payload = {
        "conversation_id": conversation.pk,
        "profile_id": conversation.companion_id,
        "message_id": message.pk,
        "sender_member_id": message.sender_id,
        "created_at": message.created_at.isoformat(),
    }
    _dispatch_realtime(lambda: _publish_pusher_event(channels, "escort.message", payload))


def publish_escort_read(conversation: Conversation, *, reader_member_id: int) -> None:
    if MemberSettings.objects.filter(member_id=reader_member_id, read_receipts=False).exists():
        return
    other_id = conversation.other_user_id(reader_member_id)
    channels = [conversation_channel(conversation.pk), member_channel(other_id)]
    if conversation.companion.owner_id:
        channels.append(owner_channel(conversation.companion.owner_id))
    payload = {
        "conversation_id": conversation.pk,
        "profile_id": conversation.companion_id,
        "reader_member_id": int(reader_member_id),
    }
    _dispatch_realtime(lambda: _publish_pusher_event(_dedupe_channels(channels), "escort.read", payload))


def publish_escort_typing(
    conversation: Conversation,
    *,
    sender_member_id: int,
    is_typing: bool = True,
    sender_name: str = "",
) -> None:
    other_id = conversation.other_user_id(sender_member_id)
    channels = [conversation_channel(conversation.pk), member_channel(other_id)]
    if conversation.companion.owner_id:
        channels.append(owner_channel(conversation.companion.owner_id))
    payload = {
        "conversation_id": conversation.pk,
        "profile_id": conversation.companion_id,
        "sender_member_id": int(sender_member_id),
        "sender_name": str(sender_name or "")[:80],
        "is_typing": bool(is_typing),
        "sent_at": time.time(),
    }
    _dispatch_realtime(lambda: _publish_pusher_event(_dedupe_channels(channels), "escort.typing", payload))


__all__ = [
    "authorize_private_channel",
    "conversation_channel",
    "member_channel",
    "parse_conversation_channel",
    "parse_member_channel",
    "public_realtime_config",
    "publish_escort_message",
    "publish_escort_read",
    "publish_escort_typing",
]
