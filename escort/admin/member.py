from django.contrib import admin, messages

from escort.models import AuditLog, Member, MemberSession, MemberSettings


class MemberSettingsInline(admin.StackedInline):
    model = MemberSettings
    can_delete = False


class MemberSessionInline(admin.TabularInline):
    model = MemberSession
    extra = 0
    can_delete = True
    fields = ["created_at", "last_used_at", "expires_at", "user_agent"]
    readonly_fields = fields
    verbose_name_plural = "Logged-in devices (delete a row to log that device out)"

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ["email", "first_name", "role", "email_verified", "is_active", "last_seen", "date_joined"]
    list_filter = ["role", "email_verified", "is_active"]
    search_fields = ["email", "first_name"]
    readonly_fields = ["password", "last_seen", "date_joined", "confirmed_adult"]
    fields = ["email", "first_name", "role", "email_verified", "confirmed_adult", "is_active", "password", "last_seen", "date_joined"]
    inlines = [MemberSettingsInline, MemberSessionInline]
    actions = ["suspend", "reinstate"]

    @admin.action(description="Suspend selected members (logs them out everywhere)")
    def suspend(self, request, queryset):
        for member in queryset:
            member.is_active = False
            member.save(update_fields=["is_active"])
            MemberSession.objects.filter(member=member).delete()
            AuditLog.objects.create(actor=request.user, action="suspend_member", target=f"member:{member.pk}")
        self.message_user(request, f"Suspended {queryset.count()} member(s).", messages.SUCCESS)

    @admin.action(description="Reinstate selected members")
    def reinstate(self, request, queryset):
        for member in queryset:
            member.is_active = True
            member.save(update_fields=["is_active"])
            AuditLog.objects.create(actor=request.user, action="reinstate_member", target=f"member:{member.pk}")
        self.message_user(request, f"Reinstated {queryset.count()} member(s).", messages.SUCCESS)
