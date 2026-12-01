"""SharpToolz user & admin URL routes for managing EliteCompanions profiles."""

from django.urls import path

from escort.views import managed

urlpatterns = [
    # SharpToolz User endpoints
    path("manage/defaults/", managed.ManagedEscortDefaultsView.as_view(), name="manage-defaults"),
    path("manage/realtime/", managed.ManagedEscortRealtimeConfigView.as_view(), name="manage-realtime"),
    path("manage/realtime/auth/", managed.ManagedEscortRealtimeAuthView.as_view(), name="manage-realtime-auth"),
    path("manage/profiles/", managed.ManagedEscortProfileListCreateView.as_view(), name="manage-profiles"),
    path("manage/profiles/<int:profile_id>/", managed.ManagedEscortProfileDetailView.as_view(), name="manage-profile-detail"),
    path("manage/profiles/<int:profile_id>/upgrade/", managed.ManagedEscortProfileUpgradeView.as_view(), name="manage-profile-upgrade"),
    path("manage/profiles/<int:profile_id>/renew/", managed.ManagedEscortProfileRenewView.as_view(), name="manage-profile-renew"),
    path("manage/profiles/<int:profile_id>/send-credentials/", managed.ManagedEscortSendCredentialsView.as_view(), name="manage-profile-send-credentials"),
    path("manage/profiles/<int:profile_id>/photos/", managed.ManagedEscortPhotoListCreateView.as_view(), name="manage-profile-photos"),
    path("manage/profiles/<int:profile_id>/photos/<int:photo_id>/", managed.ManagedEscortPhotoDeleteView.as_view(), name="manage-profile-photo-delete"),
    path("manage/profiles/<int:profile_id>/photos/<int:photo_id>/make-main/", managed.ManagedEscortPhotoMakeMainView.as_view(), name="manage-profile-photo-main"),
    path("manage/profiles/<int:profile_id>/photos/reorder/", managed.ManagedEscortPhotoReorderView.as_view(), name="manage-profile-photo-reorder"),
    path("manage/profiles/<int:profile_id>/reviews/", managed.ManagedEscortReviewListCreateView.as_view(), name="manage-profile-reviews"),
    path("manage/profiles/<int:profile_id>/reviews/<int:review_id>/", managed.ManagedEscortReviewDetailView.as_view(), name="manage-profile-review-detail"),
    path("manage/profiles/<int:profile_id>/conversations/", managed.ManagedEscortConversationListView.as_view(), name="manage-profile-conversations"),
    path("manage/profiles/<int:profile_id>/conversations/<int:conversation_id>/messages/", managed.ManagedEscortConversationMessagesView.as_view(), name="manage-profile-messages"),
    path("manage/profiles/<int:profile_id>/conversations/<int:conversation_id>/read/", managed.ManagedEscortConversationReadView.as_view(), name="manage-profile-read"),
    path("manage/profiles/<int:profile_id>/conversations/<int:conversation_id>/typing/", managed.ManagedEscortConversationTypingView.as_view(), name="manage-profile-typing"),
    # SharpToolz Admin endpoints
    path("admin/settings/", managed.EscortAdminSettingsView.as_view(), name="admin-settings"),
    path("admin/profiles/", managed.EscortAdminProfileListView.as_view(), name="admin-profiles"),
    path("admin/profiles/<int:profile_id>/", managed.ManagedEscortProfileDetailView.as_view(admin_mode=True), name="admin-profile-detail"),
    path("admin/profiles/<int:profile_id>/subscription/", managed.EscortAdminSubscriptionView.as_view(), name="admin-profile-subscription"),
    path("admin/profiles/<int:profile_id>/send-credentials/", managed.ManagedEscortSendCredentialsView.as_view(admin_mode=True), name="admin-profile-send-credentials"),
    path("admin/profiles/<int:profile_id>/photos/", managed.ManagedEscortPhotoListCreateView.as_view(admin_mode=True), name="admin-profile-photos"),
    path("admin/profiles/<int:profile_id>/photos/<int:photo_id>/", managed.ManagedEscortPhotoDeleteView.as_view(admin_mode=True), name="admin-profile-photo-delete"),
    path("admin/profiles/<int:profile_id>/photos/<int:photo_id>/make-main/", managed.ManagedEscortPhotoMakeMainView.as_view(admin_mode=True), name="admin-profile-photo-main"),
    path("admin/profiles/<int:profile_id>/photos/reorder/", managed.ManagedEscortPhotoReorderView.as_view(admin_mode=True), name="admin-profile-photo-reorder"),
    path("admin/profiles/<int:profile_id>/reviews/", managed.ManagedEscortReviewListCreateView.as_view(admin_mode=True), name="admin-profile-reviews"),
    path("admin/profiles/<int:profile_id>/reviews/<int:review_id>/", managed.ManagedEscortReviewDetailView.as_view(admin_mode=True), name="admin-profile-review-detail"),
    path("admin/profiles/<int:profile_id>/conversations/", managed.ManagedEscortConversationListView.as_view(admin_mode=True), name="admin-profile-conversations"),
    path("admin/profiles/<int:profile_id>/conversations/<int:conversation_id>/messages/", managed.ManagedEscortConversationMessagesView.as_view(admin_mode=True), name="admin-profile-messages"),
    path("admin/profiles/<int:profile_id>/conversations/<int:conversation_id>/read/", managed.ManagedEscortConversationReadView.as_view(admin_mode=True), name="admin-profile-read"),
    path("admin/profiles/<int:profile_id>/conversations/<int:conversation_id>/typing/", managed.ManagedEscortConversationTypingView.as_view(admin_mode=True), name="admin-profile-typing"),
]
