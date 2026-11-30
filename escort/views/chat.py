from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from escort.auth import EscortAPIViewMixin, MessageThrottle
from escort.models import MemberSettings
from escort.selectors import chat as chat_selectors
from escort.serializers.chat import (
    ConversationSerializer,
    ConversationStartSerializer,
    MarkReadSerializer,
    MessageCreateSerializer,
    MessagePageSerializer,
    MessageSerializer,
    UnreadTotalSerializer,
)
from escort.services import chat as chat_service

from escort.pagination import EscortPagination, paginated

DEFAULT_LIMIT = 30
MAX_LIMIT = 100


def _int_param(request, name: str) -> int | None:
    value = request.query_params.get(name)
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def _hide_read_receipts(conversation, member) -> bool:
    """True when the other participant has read receipts turned off."""
    other_id = conversation.other_user_id(member.pk)
    return MemberSettings.objects.filter(member_id=other_id, read_receipts=False).exists()


class ConversationListView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=paginated(ConversationSerializer, "PaginatedConversationList"))
    def get(self, request):
        paginator = EscortPagination()
        page = paginator.paginate_queryset(chat_selectors.conversations_for(request.user), request, view=self)
        data = ConversationSerializer(page, many=True, context={"member": request.user}).data
        return paginator.get_paginated_response(data)

    @extend_schema(request=ConversationStartSerializer, responses={201: ConversationSerializer})
    def post(self, request):
        serializer = ConversationStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = chat_service.start_conversation(request.user, serializer.validated_data["companion_id"])
        row = chat_selectors.conversation_for(request.user, conversation.pk)
        return Response(ConversationSerializer(row, context={"member": request.user}).data, status=status.HTTP_201_CREATED)


class UnreadTotalView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=UnreadTotalSerializer)
    def get(self, request):
        return Response({"total": chat_selectors.total_unread(request.user)})


class ConversationDetailView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=ConversationSerializer)
    def get(self, request, conversation_id: int):
        row = chat_selectors.conversation_for(request.user, conversation_id)
        return Response(ConversationSerializer(row, context={"member": request.user}).data)


class MessageListView(EscortAPIViewMixin, APIView):
    def get_throttles(self):
        if self.request.method == "POST":
            return [MessageThrottle(), *super().get_throttles()]
        return super().get_throttles()

    @extend_schema(
        parameters=[
            OpenApiParameter("before", int, description="Only messages older than this id (load more)."),
            OpenApiParameter("after", int, description="Only messages newer than this id (polling)."),
            OpenApiParameter("limit", int, description=f"Page size, default {DEFAULT_LIMIT}, max {MAX_LIMIT}."),
        ],
        responses=MessagePageSerializer,
    )
    def get(self, request, conversation_id: int):
        conversation = chat_selectors.participant_conversation(request.user, conversation_id)
        limit = min(max(_int_param(request, "limit") or DEFAULT_LIMIT, 1), MAX_LIMIT)
        rows, has_more = chat_selectors.messages_page(
            conversation, before=_int_param(request, "before"), after=_int_param(request, "after"), limit=limit
        )
        context = {"member": request.user, "hide_read_receipts": _hide_read_receipts(conversation, request.user)}
        return Response({"results": MessageSerializer(rows, many=True, context=context).data, "has_more": has_more})

    @extend_schema(request=MessageCreateSerializer, responses={201: MessageSerializer})
    def post(self, request, conversation_id: int):
        conversation = chat_selectors.participant_conversation(request.user, conversation_id)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = chat_service.send_message(request.user, conversation, serializer.validated_data["text"])
        context = {"member": request.user, "hide_read_receipts": _hide_read_receipts(conversation, request.user)}
        return Response(MessageSerializer(message, context=context).data, status=status.HTTP_201_CREATED)


class MarkReadView(EscortAPIViewMixin, APIView):
    @extend_schema(request=None, responses=MarkReadSerializer)
    def post(self, request, conversation_id: int):
        conversation = chat_selectors.participant_conversation(request.user, conversation_id)
        return Response({"updated": chat_service.mark_read(request.user, conversation)})
