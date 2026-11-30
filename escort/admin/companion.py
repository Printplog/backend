from django.contrib import admin, messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from escort.models import CompanionProfile, Photo, Review, VerificationRequest
from escort.services import moderation


def _thumb(url: str | None, height: int = 80) -> str:
    if not url:
        return "-"
    return format_html('<img src="{}" style="height:{}px;width:auto;object-fit:cover" alt="">', url, height)


class PhotoInline(admin.TabularInline):
    model = Photo
    extra = 0
    fields = ["preview", "order", "status", "created_at"]
    readonly_fields = ["preview", "created_at"]

    @admin.display(description="Photo")
    def preview(self, photo: Photo) -> str:
        return _thumb(photo.url)


def _run(modeladmin, request, queryset, fn, done: str) -> None:
    ok = 0
    for obj in queryset:
        try:
            fn(obj)
            ok += 1
        except moderation.ModerationError as exc:
            modeladmin.message_user(request, str(exc), messages.WARNING)
    if ok:
        modeladmin.message_user(request, f"{done}: {ok}.", messages.SUCCESS)


@admin.register(CompanionProfile)
class CompanionProfileAdmin(admin.ModelAdmin):
    list_display = ["display_name", "main_photo", "member_email", "city", "status", "is_verified", "hourly_rate", "submitted_at"]
    list_filter = ["status", "is_verified", "availability"]
    search_fields = ["display_name", "city", "member__email"]
    readonly_fields = ["member", "submitted_at", "reviewed_at", "reviewed_by", "profile_views", "created_at", "updated_at", "status", "is_verified"]
    inlines = [PhotoInline]
    actions = ["approve", "reject", "suspend"]
    fieldsets = (
        ("Review", {"fields": ("status", "is_verified", "rejection_reason", "submitted_at", "reviewed_at", "reviewed_by")}),
        ("Profile", {"fields": ("member", "display_name", "age", "city", "bio", "height", "body_type", "hair", "eyes", "languages")}),
        ("Dates and rates", {"fields": ("hourly_rate", "services", "available_days", "availability", "availability_note", "is_available_now")}),
        ("Home page", {"fields": ("tags", "profile_views", "created_at", "updated_at")}),
    )

    @admin.display(description="Photo")
    def main_photo(self, obj: CompanionProfile) -> str:
        first = obj.photos.order_by("order", "id").first()
        return _thumb(first.url if first else None, 48)

    @admin.display(description="Email", ordering="member__email")
    def member_email(self, obj: CompanionProfile) -> str:
        return obj.member.email

    @admin.action(description="Approve and publish (ID must be approved first)")
    def approve(self, request, queryset):
        _run(self, request, queryset, lambda c: moderation.approve_companion(c, request.user), "Approved")

    @admin.action(description="Reject with a reason")
    def reject(self, request, queryset):
        if request.POST.get("confirm") == "yes":
            reason = request.POST.get("reason", "")
            _run(self, request, queryset, lambda c: moderation.reject_companion(c, request.user, reason), "Rejected")
            return None
        return TemplateResponse(request, "admin/escort/reject_reason.html", {**self.admin_site.each_context(request), "queryset": queryset})

    @admin.action(description="Suspend (hide from the site)")
    def suspend(self, request, queryset):
        _run(self, request, queryset, lambda c: moderation.suspend_companion(c, request.user), "Suspended")


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    """The photo moderation queue: filter by Pending."""

    list_display = ["preview", "companion", "status", "order", "created_at"]
    list_filter = ["status"]
    search_fields = ["companion__display_name"]
    readonly_fields = ["preview", "companion", "image", "external_url", "created_at"]
    actions = ["approve", "reject"]

    @admin.display(description="Photo")
    def preview(self, photo: Photo) -> str:
        return _thumb(photo.url, 120)

    @admin.action(description="Approve photos")
    def approve(self, request, queryset):
        _run(self, request, queryset, lambda p: moderation.set_photo_status(p, request.user, approved=True), "Approved")

    @admin.action(description="Reject photos")
    def reject(self, request, queryset):
        _run(self, request, queryset, lambda p: moderation.set_photo_status(p, request.user, approved=False), "Rejected")


@admin.register(VerificationRequest)
class VerificationRequestAdmin(admin.ModelAdmin):
    """ID checks. Files open through a staff-only view and are deleted once decided."""

    list_display = ["companion", "status", "has_files", "created_at", "reviewed_at"]
    list_filter = ["status"]
    search_fields = ["companion__display_name", "companion__member__email"]
    fields = ["companion", "status", "id_document_link", "selfie_link", "confirmed_adult", "confirmed_own_photos", "accepted_terms", "reviewed_at", "reviewed_by", "created_at"]
    readonly_fields = fields
    actions = ["approve", "reject"]

    def has_add_permission(self, request) -> bool:
        return False

    def get_urls(self):
        custom = [
            path(
                "<int:pk>/file/<str:which>/",
                self.admin_site.admin_view(self.file_view),
                name="escort_verificationrequest_file",
            ),
        ]
        return custom + super().get_urls()

    def file_view(self, request, pk: int, which: str):
        if which not in ("id_document", "selfie"):
            raise Http404
        verification = get_object_or_404(VerificationRequest, pk=pk)
        if not self.has_view_permission(request, verification):
            raise Http404
        stored = getattr(verification, which)
        if not stored:
            raise Http404("This file was deleted after the decision.")
        response = FileResponse(stored.open("rb"))
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    def _link(self, obj: VerificationRequest, which: str) -> str:
        if not getattr(obj, which):
            return "Deleted after decision" if obj.status != VerificationRequest.Status.PENDING else "Not uploaded"
        url = reverse("admin:escort_verificationrequest_file", args=[obj.pk, which])
        return format_html('<a href="{}" target="_blank" rel="noopener">Open</a>', url)

    @admin.display(description="ID document")
    def id_document_link(self, obj) -> str:
        return self._link(obj, "id_document")

    @admin.display(description="Selfie")
    def selfie_link(self, obj) -> str:
        return self._link(obj, "selfie")

    @admin.display(boolean=True, description="Files present")
    def has_files(self, obj) -> bool:
        return bool(obj.id_document and obj.selfie)

    @admin.action(description="Approve ID (deletes the files)")
    def approve(self, request, queryset):
        _run(self, request, queryset, lambda v: moderation.decide_verification(v, request.user, approved=True), "Approved")

    @admin.action(description="Reject ID (deletes the files)")
    def reject(self, request, queryset):
        _run(self, request, queryset, lambda v: moderation.decide_verification(v, request.user, approved=False), "Rejected")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["companion", "author_name", "rating", "verified", "status", "created_at"]
    list_filter = ["status", "rating", "verified"]
    search_fields = ["companion__display_name", "author_name", "comment"]
    readonly_fields = ["author", "companion", "author_name", "rating", "comment", "verified", "created_at"]
    actions = ["hide", "show"]

    @admin.action(description="Hide reviews")
    def hide(self, request, queryset):
        _run(self, request, queryset, lambda r: moderation.set_review_visibility(r, request.user, visible=False), "Hidden")

    @admin.action(description="Show reviews")
    def show(self, request, queryset):
        _run(self, request, queryset, lambda r: moderation.set_review_visibility(r, request.user, visible=True), "Shown")
