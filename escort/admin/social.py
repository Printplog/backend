from django.contrib import admin, messages
from django.utils import timezone

from escort.models import AuditLog, Block, Favourite, MemberSession, Report
from escort.services.social import reported_member


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Moderation queue for member reports."""

    list_display = ["id", "reason", "target_type", "target_id", "reporter", "status", "created_at", "handled_by"]
    list_filter = ["status", "reason", "target_type"]
    search_fields = ["reporter__email", "details"]
    readonly_fields = ["reporter", "target_type", "target_id", "reason", "details", "created_at", "handled_by", "handled_at"]
    fields = [*readonly_fields, "status"]
    actions = ["dismiss", "mark_actioned", "suspend_reported_member"]

    def has_add_permission(self, request) -> bool:
        return False

    def _close(self, request, queryset, new_status: str, action: str) -> int:
        count = 0
        for report in queryset:
            report.status = new_status
            report.handled_by = request.user
            report.handled_at = timezone.now()
            report.save(update_fields=["status", "handled_by", "handled_at"])
            AuditLog.objects.create(actor=request.user, action=action, target=f"report:{report.pk}")
            count += 1
        return count

    @admin.action(description="Dismiss selected reports")
    def dismiss(self, request, queryset):
        n = self._close(request, queryset, Report.Status.DISMISSED, "dismiss_report")
        self.message_user(request, f"Dismissed {n} report(s).", messages.SUCCESS)

    @admin.action(description="Mark selected reports as actioned")
    def mark_actioned(self, request, queryset):
        n = self._close(request, queryset, Report.Status.ACTIONED, "action_report")
        self.message_user(request, f"Marked {n} report(s) as actioned.", messages.SUCCESS)

    @admin.action(description="Suspend the reported member (logs them out everywhere)")
    def suspend_reported_member(self, request, queryset):
        suspended = 0
        for report in queryset:
            member = reported_member(report)
            if member is None:
                continue
            if member.is_active:
                member.is_active = False
                member.save(update_fields=["is_active"])
                MemberSession.objects.filter(member=member).delete()
                AuditLog.objects.create(
                    actor=request.user, action="suspend_member", target=f"member:{member.pk}", note=f"report:{report.pk}"
                )
                suspended += 1
        self._close(request, queryset, Report.Status.ACTIONED, "action_report")
        self.message_user(request, f"Suspended {suspended} member(s).", messages.SUCCESS)


@admin.register(Favourite)
class FavouriteAdmin(ReadOnlyAdmin):
    list_display = ["member", "companion", "created_at"]
    search_fields = ["member__email", "companion__display_name"]


@admin.register(Block)
class BlockAdmin(ReadOnlyAdmin):
    list_display = ["blocker", "blocked", "created_at"]
    search_fields = ["blocker__email", "blocked__email"]


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "actor", "action", "target", "note"]
    list_filter = ["action"]
    search_fields = ["target", "note"]

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
