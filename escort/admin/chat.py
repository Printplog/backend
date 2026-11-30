from django.contrib import admin, messages

from escort.models import AuditLog, Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ["created_at", "sender", "text", "read_at", "is_flagged"]
    readonly_fields = fields
    can_delete = False
    ordering = ["created_at"]

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ["id", "member", "companion", "created_at", "last_message_at"]
    search_fields = ["member__email", "companion__display_name"]
    readonly_fields = ["member", "companion", "created_at", "last_message_at"]
    inlines = [MessageInline]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        # Viewable, never editable: staff read chats only to handle reports.
        return request.method in ("GET", "HEAD") and super().has_view_permission(request, obj)


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    """The flagged-message queue: filter by 'is flagged'."""

    list_display = ["id", "conversation", "sender", "short_text", "is_flagged", "created_at"]
    list_filter = ["is_flagged", "created_at"]
    search_fields = ["text", "sender__email"]
    readonly_fields = ["conversation", "sender", "text", "created_at", "read_at", "is_flagged"]
    actions = ["unflag"]

    def has_add_permission(self, request) -> bool:
        return False

    @admin.display(description="Text")
    def short_text(self, message: Message) -> str:
        return message.text[:80]

    @admin.action(description="Unflag selected messages (reviewed, fine)")
    def unflag(self, request, queryset):
        ids = list(queryset.filter(is_flagged=True).values_list("pk", flat=True))
        queryset.filter(pk__in=ids).update(is_flagged=False)
        for pk in ids:
            AuditLog.objects.create(actor=request.user, action="unflag_message", target=f"message:{pk}")
        self.message_user(request, f"Unflagged {len(ids)} message(s).", messages.SUCCESS)
