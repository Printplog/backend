"""SharpToolz user & admin API views for creating and controlling EliteCompanions profiles."""

from urllib.parse import urlparse

from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import SiteSettings
from api.permissions import IsAdminOnly
from api.utils.support_realtime import owner_channel
from escort.models import CompanionProfile, Conversation, Photo, Review
from escort.realtime import (
    authorize_private_channel,
    parse_conversation_channel,
    parse_member_channel,
    public_realtime_config,
    publish_escort_typing,
)
from escort.selectors import chat as chat_selectors
from escort.selectors import managed as managed_selectors
from escort.serializers.chat import ConversationSerializer, MessageSerializer
from escort.serializers.companion_self import DAY_OPTIONS, OwnPhotoSerializer, PhotoReorderSerializer, PhotoUploadSerializer, SERVICE_OPTIONS
from escort.serializers.managed import ManagedProfileSerializer, ManagedReviewSerializer
from escort.services import managed as managed_service


def _resolve_profile(request, profile_id: int, *, admin_mode: bool = False) -> CompanionProfile | None:
    if admin_mode:
        return managed_selectors.get_admin_profile(profile_id)
    return managed_selectors.get_user_profile(request.user, profile_id)


def _options_payload() -> dict:
    return {
        "services": SERVICE_OPTIONS,
        "days": DAY_OPTIONS,
        "availability": [{"value": v, "label": label} for v, label in CompanionProfile.Availability.choices],
        "tags": [{"value": v, "label": label} for v, label in CompanionProfile.Tag.choices],
    }


class ManagedEscortDefaultsView(APIView):
    """Returns defaults, options, wallet balance, and monthly price for creating a companion profile."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        existing_count = CompanionProfile.objects.filter(owner=request.user).count()
        return Response(
            {
                "monthly_price": float(managed_selectors.get_monthly_price()),
                "wallet_balance": managed_selectors.get_wallet_balance(request.user),
                "escort_site_url": managed_selectors.get_escort_site_url(),
                "existing_profiles_count": existing_count,
                "owner_email": getattr(request.user, "email", "") or "",
                "owner_email_verified": bool(
                    getattr(request.user, "is_superuser", False) or getattr(request.user, "email_verified", False)
                ),
                "options": _options_payload(),
            }
        )


class ManagedEscortProfileListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profiles = managed_selectors.list_user_profiles(request.user)
        unread_map = managed_selectors.unread_messages_by_profile(profiles)
        monthly_price = float(managed_selectors.get_monthly_price())
        active_subs = sum(1 for p in profiles if p.effective_subscription_status == "active")
        expiring_soon = sum(
            1 for p in profiles if p.effective_subscription_status == "active" and p.days_remaining <= 5
        )
        expired_count = sum(1 for p in profiles if p.effective_subscription_status == "expired")

        return Response(
            {
                "results": ManagedProfileSerializer(profiles, many=True, context={"unread_map": unread_map}).data,
                "count": len(profiles),
                "active_subscriptions_count": active_subs,
                "monthly_total_due": round(active_subs * monthly_price, 2),
                "expiring_soon_count": expiring_soon,
                "expired_count": expired_count,
                "unread_messages_total": sum(unread_map.values()),
                "monthly_price": monthly_price,
                "wallet_balance": managed_selectors.get_wallet_balance(request.user),
                "escort_site_url": managed_selectors.get_escort_site_url(),
                "owner_email": getattr(request.user, "email", "") or "",
                "owner_email_verified": bool(
                    getattr(request.user, "is_superuser", False) or getattr(request.user, "email_verified", False)
                ),
            }
        )

    def post(self, request):
        try:
            companion = managed_service.create_managed_profile(user=request.user, data=request.data)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        email_sent = False
        email_error = None
        if bool(request.data.get("send_credentials_email", False)):
            try:
                managed_service.send_managed_credentials_email(companion)
                email_sent = True
            except managed_service.EscortEmailError as exc:
                email_error = str(exc)

        payload = dict(ManagedProfileSerializer(companion).data)
        payload["credentials_email_sent"] = email_sent
        if email_error:
            payload["credentials_email_error"] = email_error
        return Response(payload, status=status.HTTP_201_CREATED)


class ManagedEscortProfileDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def get(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ManagedProfileSerializer(companion).data)

    def put(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            companion = managed_service.update_managed_profile(companion=companion, data=request.data)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        companion = _resolve_profile(request, companion.pk, admin_mode=self.admin_mode) or companion
        return Response(ManagedProfileSerializer(companion).data)

    patch = put

    def delete(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        managed_service.delete_managed_profile(companion)
        return Response({"status": "deleted"})


class ManagedEscortProfileUpgradeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            companion = managed_service.upgrade_managed_profile(user=request.user, companion=companion)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedProfileSerializer(companion).data)


class ManagedEscortProfileRenewView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            companion = managed_service.renew_managed_profile(user=request.user, companion=companion)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedProfileSerializer(companion).data)


class ManagedEscortSendCredentialsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        if not self.admin_mode and not getattr(request.user, "is_superuser", False) and not getattr(request.user, "email_verified", False):
            return Response(
                {"error": "Verify your SharpToolz account email before emailing account details."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            recipient = managed_service.send_managed_credentials_email(companion)
        except managed_service.EscortEmailError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        companion.refresh_from_db()
        return Response(
            {
                "sent": True,
                "recipient": recipient,
                "credentials_email_sent_at": companion.credentials_email_sent_at,
                "profile": ManagedProfileSerializer(companion).data,
            }
        )


class ManagedEscortPhotoListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def get(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(OwnPhotoSerializer(companion.photos.all(), many=True).data)

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PhotoUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        photo = managed_service.add_managed_photo(companion, serializer.validated_data["image"])
        return Response(OwnPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)


class ManagedEscortPhotoDeleteView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def delete(self, request, profile_id: int, photo_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        photo = get_object_or_404(Photo, pk=photo_id, companion=companion)
        managed_service.delete_managed_photo(photo)
        return Response(OwnPhotoSerializer(companion.photos.all(), many=True).data)


class ManagedEscortPhotoMakeMainView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def post(self, request, profile_id: int, photo_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        photo = get_object_or_404(Photo, pk=photo_id, companion=companion)
        managed_service.make_main_photo(photo)
        return Response(OwnPhotoSerializer(companion.photos.all(), many=True).data)


class ManagedEscortPhotoReorderView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PhotoReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        managed_service.reorder_managed_photos(companion, serializer.validated_data["ids"])
        return Response(OwnPhotoSerializer(companion.photos.all(), many=True).data)


class ManagedEscortReviewListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def get(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        reviews = managed_selectors.list_profile_reviews(companion)
        return Response(ManagedReviewSerializer(reviews, many=True).data)

    def post(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            review = managed_service.create_managed_review(companion, request.data)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class ManagedEscortReviewDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def patch(self, request, profile_id: int, review_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        review = get_object_or_404(Review, pk=review_id, companion=companion)
        try:
            review = managed_service.update_managed_review(review, request.data)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedReviewSerializer(review).data)

    def delete(self, request, profile_id: int, review_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        review = get_object_or_404(Review, pk=review_id, companion=companion)
        review.delete()
        return Response({"status": "deleted"})


class ManagedEscortConversationListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def get(self, request, profile_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        rows = managed_selectors.list_profile_conversations(companion)
        return Response(ConversationSerializer(rows, many=True, context={"member": companion.member}).data)


class ManagedEscortConversationMessagesView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def get(self, request, profile_id: int, conversation_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        conversation = chat_selectors.participant_conversation(companion.member, conversation_id)
        if conversation.companion_id != companion.pk:
            return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        raw_before = request.query_params.get("before")
        try:
            before_id = int(raw_before) if raw_before not in (None, "") else None
        except ValueError:
            before_id = None
        rows, has_more = chat_selectors.messages_page(conversation, before=before_id, after=None, limit=60)
        return Response(
            {
                "results": MessageSerializer(rows, many=True, context={"member": companion.member, "hide_read_receipts": False}).data,
                "has_more": has_more,
            }
        )

    def post(self, request, profile_id: int, conversation_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        message = managed_service.send_managed_reply(companion, conversation_id, request.data.get("text", ""))
        return Response(
            MessageSerializer(message, context={"member": companion.member, "hide_read_receipts": False}).data,
            status=status.HTTP_201_CREATED,
        )


class ManagedEscortConversationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def post(self, request, profile_id: int, conversation_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        updated = managed_service.mark_managed_conversation_read(companion, conversation_id)
        return Response({"updated": updated})


class ManagedEscortConversationTypingView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    admin_mode = False

    def get_permissions(self):
        return [IsAdminOnly()] if self.admin_mode else [permissions.IsAuthenticated()]

    def post(self, request, profile_id: int, conversation_id: int):
        companion = _resolve_profile(request, profile_id, admin_mode=self.admin_mode)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        conversation = chat_selectors.participant_conversation(companion.member, conversation_id)
        if conversation.companion_id != companion.pk:
            return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        is_typing = bool(request.data.get("is_typing", True))
        publish_escort_typing(
            conversation,
            sender_member_id=companion.member_id,
            is_typing=is_typing,
            sender_name=companion.display_name,
        )
        return Response({"ok": True})


class ManagedEscortRealtimeConfigView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response({**public_realtime_config(), "owner_channel": owner_channel(request.user.pk)})


class ManagedEscortRealtimeAuthView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        socket_id = str(request.data.get("socket_id") or "").strip()
        channel_name = str(request.data.get("channel_name") or "").strip()
        if not socket_id or not channel_name:
            return Response({"error": "socket_id and channel_name are required."}, status=status.HTTP_400_BAD_REQUEST)

        is_admin = bool(request.user.is_staff or request.user.is_superuser)
        allowed = channel_name == owner_channel(request.user.pk)

        if not allowed:
            conv_id = parse_conversation_channel(channel_name)
            if conv_id is not None:
                qs = Conversation.objects.filter(pk=conv_id)
                if not is_admin:
                    qs = qs.filter(companion__owner=request.user)
                allowed = qs.exists()
            else:
                member_id = parse_member_channel(channel_name)
                if member_id is not None:
                    qs = CompanionProfile.objects.filter(member_id=member_id)
                    if not is_admin:
                        qs = qs.filter(owner=request.user)
                    allowed = qs.exists()

        if not allowed:
            return Response({"error": "Not authorized for this channel."}, status=status.HTTP_403_FORBIDDEN)

        try:
            auth_payload = authorize_private_channel(socket_id, channel_name)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(auth_payload)


class EscortAdminSettingsView(APIView):
    permission_classes = [IsAdminOnly]

    def get(self, request):
        return Response({"escort_site_url": managed_selectors.get_escort_site_url()})

    def patch(self, request):
        raw_url = str(request.data.get("escort_site_url", "") or "").strip().rstrip("/")
        if raw_url:
            if not raw_url.startswith(("http://", "https://")):
                raw_url = f"https://{raw_url}"
            parsed = urlparse(raw_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return Response(
                    {"error": "Enter a valid website URL (e.g. https://elitecompanions.sharptoolz.com)."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        else:
            normalized = ""

        site_settings = SiteSettings.get_settings()
        site_settings.escort_site_url = normalized
        site_settings.save(update_fields=["escort_site_url", "updated_at"])
        return Response({"escort_site_url": normalized})


class EscortAdminProfileListView(APIView):
    permission_classes = [IsAdminOnly]

    def get(self, request):
        search = request.query_params.get("search") or ""
        status_filter = (request.query_params.get("status") or "all").strip().lower()
        profiles, stats = managed_selectors.list_admin_profiles(search=search, status_filter=status_filter)
        unread_map = managed_selectors.unread_messages_by_profile(profiles)
        return Response(
            {
                "results": ManagedProfileSerializer(profiles, many=True, context={"unread_map": unread_map}).data,
                "count": len(profiles),
                "monthly_price": float(managed_selectors.get_monthly_price()),
                "escort_site_url": managed_selectors.get_escort_site_url(),
                "stats": stats,
                "options": _options_payload(),
            }
        )

    def post(self, request):
        try:
            companion = managed_service.create_managed_profile(
                user=request.user,
                data=request.data,
                admin_mode=True,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedProfileSerializer(companion).data, status=status.HTTP_201_CREATED)


class EscortAdminSubscriptionView(APIView):
    permission_classes = [IsAdminOnly]

    def post(self, request, profile_id: int):
        companion = managed_selectors.get_admin_profile(profile_id)
        if not companion:
            return Response({"error": "Companion profile not found."}, status=status.HTTP_404_NOT_FOUND)
        action = str(request.data.get("action") or "").strip().lower()
        try:
            days = int(request.data.get("days", managed_service.SUBSCRIPTION_CYCLE_DAYS))
        except (TypeError, ValueError):
            days = managed_service.SUBSCRIPTION_CYCLE_DAYS
        try:
            companion = managed_service.admin_update_subscription(companion=companion, action=action, days=days)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ManagedProfileSerializer(companion).data)
