from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from escort.models import Conversation, Member, Message
from escort.selectors.social import is_online, last_seen_text, main_photo_url


class OtherPartySerializer(serializers.Serializer):
    id = serializers.IntegerField(help_text="Companion profile id when the other side is a companion, else member id.")
    public_id = serializers.CharField(allow_null=True, required=False)
    member_id = serializers.IntegerField()
    name = serializers.CharField()
    avatar = serializers.CharField(allow_null=True)
    verified = serializers.BooleanField()
    is_companion = serializers.BooleanField()
    availability_code = serializers.CharField(allow_null=True, required=False)
    online = serializers.BooleanField()
    last_seen_text = serializers.CharField()


class LastMessageSerializer(serializers.Serializer):
    text = serializers.CharField()
    from_me = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class ConversationSerializer(serializers.ModelSerializer):
    """Inbox row. Expects selectors.chat annotations and context['member']."""

    other = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField(read_only=True)
    updated_at = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ["id", "other", "last_message", "unread_count", "updated_at"]

    @extend_schema_field(OtherPartySerializer)
    def get_other(self, conversation: Conversation) -> dict:
        me: Member = self.context["member"]
        companion = conversation.companion
        if conversation.member_id == me.pk:
            other = companion.member
            return {
                "id": companion.pk,
                "public_id": companion.public_id,
                "member_id": other.pk,
                "name": companion.display_name,
                "avatar": main_photo_url(companion),
                "verified": bool(companion.is_verified and companion.is_live),
                "is_companion": True,
                "availability_code": companion.availability,
                "online": is_online(other),
                "last_seen_text": last_seen_text(other),
            }
        other = conversation.member
        return {
            "id": other.pk,
            "public_id": None,
            "member_id": other.pk,
            "name": other.first_name,
            "avatar": None,
            "verified": False,
            "is_companion": False,
            "availability_code": None,
            "online": is_online(other),
            "last_seen_text": last_seen_text(other),
        }

    @extend_schema_field(LastMessageSerializer(allow_null=True))
    def get_last_message(self, conversation: Conversation) -> dict | None:
        if getattr(conversation, "last_text", None) is None:
            return None
        return {
            "text": conversation.last_text,
            "from_me": conversation.last_sender_id == self.context["member"].pk,
            "created_at": conversation.last_created_at,
        }

    @extend_schema_field(serializers.DateTimeField())
    def get_updated_at(self, conversation: Conversation):
        return conversation.last_message_at or conversation.created_at


class ConversationStartSerializer(serializers.Serializer):
    companion_id = serializers.IntegerField()


class MessageSerializer(serializers.ModelSerializer):
    """Expects context['member'] and context['hide_read_receipts'] (the other side turned them off)."""

    from_me = serializers.SerializerMethodField()
    read_at = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ["id", "text", "from_me", "created_at", "read_at"]

    def get_from_me(self, message: Message) -> bool:
        return message.sender_id == self.context["member"].pk

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_read_at(self, message: Message):
        if message.sender_id == self.context["member"].pk and self.context.get("hide_read_receipts"):
            return None
        return message.read_at


class MessageCreateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=1000, trim_whitespace=True, allow_blank=False)


class MessagePageSerializer(serializers.Serializer):
    results = MessageSerializer(many=True)
    has_more = serializers.BooleanField()


class UnreadTotalSerializer(serializers.Serializer):
    total = serializers.IntegerField()


class MarkReadSerializer(serializers.Serializer):
    updated = serializers.IntegerField()


class TypingSerializer(serializers.Serializer):
    is_typing = serializers.BooleanField(default=True)


class TypingResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()


class RealtimeConfigSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    key = serializers.CharField(allow_blank=True)
    cluster = serializers.CharField(allow_blank=True)
    member_channel = serializers.CharField()


class RealtimeAuthRequestSerializer(serializers.Serializer):
    socket_id = serializers.CharField()
    channel_name = serializers.CharField()


class RealtimeAuthResponseSerializer(serializers.Serializer):
    auth = serializers.CharField()
