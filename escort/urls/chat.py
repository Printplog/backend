from django.urls import path

from escort.views import chat

urlpatterns = [
    path("conversations/", chat.ConversationListView.as_view(), name="conversations"),
    path("conversations/unread/", chat.UnreadTotalView.as_view(), name="conversations-unread"),
    path("conversations/realtime/", chat.RealtimeConfigView.as_view(), name="conversations-realtime"),
    path("conversations/realtime/auth/", chat.RealtimeAuthView.as_view(), name="conversations-realtime-auth"),
    path("conversations/<int:conversation_id>/", chat.ConversationDetailView.as_view(), name="conversation-detail"),
    path("conversations/<int:conversation_id>/messages/", chat.MessageListView.as_view(), name="conversation-messages"),
    path("conversations/<int:conversation_id>/read/", chat.MarkReadView.as_view(), name="conversation-read"),
    path("conversations/<int:conversation_id>/typing/", chat.TypingView.as_view(), name="conversation-typing"),
]
