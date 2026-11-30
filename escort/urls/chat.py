from django.urls import path

from escort.views import chat

urlpatterns = [
    path("conversations/", chat.ConversationListView.as_view(), name="conversations"),
    path("conversations/unread/", chat.UnreadTotalView.as_view(), name="conversations-unread"),
    path("conversations/<int:conversation_id>/", chat.ConversationDetailView.as_view(), name="conversation-detail"),
    path("conversations/<int:conversation_id>/messages/", chat.MessageListView.as_view(), name="conversation-messages"),
    path("conversations/<int:conversation_id>/read/", chat.MarkReadView.as_view(), name="conversation-read"),
]
