from rest_framework.routers import DefaultRouter
from .views import (
    TemplateViewSet, AdminTemplateViewSet, PublicTemplateTrackingView,
    PurchasedTemplateViewSet, ToolViewSet, CountryViewSet, FontViewSet, SiteSettingsViewSet,
    TutorialViewSet, TransformVariableViewSet, ReferralViewSet,
    DownloadDoc, IncrementDownloads, RemoveBackgroundView, AdminOverview, AdminUsers, AdminUserDetails, AdminDocuments, AdminDocumentDetailView,
    WalletStatsView, WalletListView, WalletAdjustView, PendingRequestsView, ApproveRequestView, RejectRequestView, TransactionHistoryView,
    PayoutListView, PayoutApproveView, PayoutRejectView,
    AiChatView, AiChatSessionViewSet, ContactView,
    OwnerSupportRealtimeAuthView, OwnerSupportSettingsView, PublicSupportRealtimeAuthView,
    PublicTrackingSupportReplyView, PublicTrackingSupportThreadView,
    PublicTrackingSupportTypingView, PublicTrackingSupportView, ResendWebhookView,
    SupportEmailVerificationConfirmView, SupportEmailVerificationRequestView,
    TrackingSupportMessageDetailView, TrackingSupportMessageListView,
    TrackingSupportReplyView, TrackingSupportTypingView,
)
from api.views.promo_codes import AdminPromoCodeViewSet
from django.urls import path
from django.urls import include
from django.http import HttpResponse
from .views.api_platform import (
    ApiAccessStatusView,
    ApiActivateView,
    ApiCustomerConfigurationView,
    ApiKeyDeleteView,
    ApiKeyListCreateView,
    ApiKeyRotateView,
)
from .views.admin_api import AdminApiCustomersView, AdminApiCustomerStatusView, AdminApiKeyDeleteView

def health_check(request):
    return HttpResponse("OK")

router = DefaultRouter()
router.register(r'tools', ToolViewSet, basename='tool')
router.register(r'countries', CountryViewSet, basename='country')
router.register(r'templates', TemplateViewSet, basename='template')
router.register(r'admin/templates', AdminTemplateViewSet, basename='admin-template')
router.register(r'purchased-templates', PurchasedTemplateViewSet, basename='purchased-template')
router.register(r'tutorials', TutorialViewSet, basename='tutorial')
router.register(r'fonts', FontViewSet, basename='font')
router.register(r'settings', SiteSettingsViewSet, basename='settings')
router.register(r'transform-variables', TransformVariableViewSet, basename='transform-variable')
router.register(r'ai-chat/sessions', AiChatSessionViewSet, basename='ai-chat-session')
router.register(r'referrals', ReferralViewSet, basename='referral')
router.register(r'admin/promo-codes', AdminPromoCodeViewSet, basename='admin-promo-codes')

urlpatterns = [
    path("v1/", include("api.v1_urls")),
    path("api-access/", ApiAccessStatusView.as_view(), name="api-access-status"),
    path("api-access/activate/", ApiActivateView.as_view(), name="api-access-activate"),
    path("api-access/configuration/", ApiCustomerConfigurationView.as_view(), name="api-access-configuration"),
    path("api-access/keys/", ApiKeyListCreateView.as_view(), name="api-key-list-create"),
    path("api-access/keys/<uuid:key_id>/", ApiKeyDeleteView.as_view(), name="api-key-delete"),
    path("api-access/keys/<uuid:key_id>/rotate/", ApiKeyRotateView.as_view(), name="api-key-rotate"),
    path("track/<str:tracking_id>/", PublicTemplateTrackingView.as_view(), name="track-template"),
    path("download-doc/", DownloadDoc.as_view(), name="download-doc"),
    path("increment-downloads/", IncrementDownloads.as_view(), name="increment-downloads"),
    path("remove-background/", RemoveBackgroundView.as_view(), name="remove-background"),
    path("ai-chat/", AiChatView.as_view(), name="ai-chat"),
    path("contact/", ContactView.as_view(), name="contact"),
    path("tracking-support/", PublicTrackingSupportView.as_view(), name="tracking-support-create"),
    path("tracking-support/verify-email/request/", SupportEmailVerificationRequestView.as_view(), name="tracking-support-email-request"),
    path("tracking-support/verify-email/confirm/", SupportEmailVerificationConfirmView.as_view(), name="tracking-support-email-confirm"),
    path("tracking-support/<uuid:message_id>/", PublicTrackingSupportThreadView.as_view(), name="tracking-support-public-thread"),
    path("tracking-support/<uuid:message_id>/replies/", PublicTrackingSupportReplyView.as_view(), name="tracking-support-public-reply"),
    path("tracking-support/<uuid:message_id>/typing/", PublicTrackingSupportTypingView.as_view(), name="tracking-support-public-typing"),
    path("tracking-support/<uuid:message_id>/realtime-auth/", PublicSupportRealtimeAuthView.as_view(), name="tracking-support-public-realtime-auth"),
    path("support/settings/", OwnerSupportSettingsView.as_view(), name="tracking-support-settings"),
    path("support/messages/", TrackingSupportMessageListView.as_view(), name="tracking-support-list"),
    path("support/realtime-auth/", OwnerSupportRealtimeAuthView.as_view(), name="tracking-support-owner-realtime-auth"),
    path("support/messages/<uuid:message_id>/", TrackingSupportMessageDetailView.as_view(), name="tracking-support-detail"),
    path("support/messages/<uuid:message_id>/replies/", TrackingSupportReplyView.as_view(), name="tracking-support-reply"),
    path("support/messages/<uuid:message_id>/typing/", TrackingSupportTypingView.as_view(), name="tracking-support-typing"),
    path("webhooks/resend/", ResendWebhookView.as_view(), name="resend-webhook"),

    # Admin views
    path("admin/overview/", AdminOverview.as_view(), name="admin-overview"),
    path("admin/api-customers/", AdminApiCustomersView.as_view(), name="admin-api-customers"),
    path("admin/api-customers/<int:user_id>/", AdminApiCustomerStatusView.as_view(), name="admin-api-customer-status"),
    path("admin/api-customers/<int:user_id>/keys/<uuid:key_id>/", AdminApiKeyDeleteView.as_view(), name="admin-api-key-delete"),
    path("admin/users/", AdminUsers.as_view(), name="admin-users"),
    path("admin/users/<int:user_id>/", AdminUserDetails.as_view(), name="admin-user-details"),
    path("admin/documents/", AdminDocuments.as_view(), name="admin-documents"),
    path("admin/documents/<uuid:document_id>/", AdminDocumentDetailView.as_view(), name="admin-document-detail"),
    
    # Admin Wallet Management
    path("admin/wallet/stats/", WalletStatsView.as_view(), name="admin-wallet-stats"),
    path("admin/wallet/", WalletListView.as_view(), name="admin-wallet-list"),
    path("admin/wallet/adjust/", WalletAdjustView.as_view(), name="admin-wallet-adjust"),
    path("admin/wallet/pending/", PendingRequestsView.as_view(), name="admin-wallet-pending"),
    path("admin/wallet/approve/", ApproveRequestView.as_view(), name="admin-wallet-approve"),
    path("admin/wallet/reject/", RejectRequestView.as_view(), name="admin-wallet-reject"),
    path("admin/wallet/transactions/", TransactionHistoryView.as_view(), name="admin-wallet-transactions"),

    # Admin Referral Payout Requests
    path("admin/payouts/", PayoutListView.as_view(), name="admin-payouts-list"),
    path("admin/payouts/approve/", PayoutApproveView.as_view(), name="admin-payouts-approve"),
    path("admin/payouts/reject/", PayoutRejectView.as_view(), name="admin-payouts-reject"),

    path("health/", health_check, name="health-check"),
]
urlpatterns += router.urls
