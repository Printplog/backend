from datetime import timedelta
from decimal import Decimal

from django.db.models import F, ProtectedError, Q, Sum
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from wallet.models import DepositBonus, PromoCode, PromoCodeRedemption, normalize_promo_code


class PromoCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PromoCode
        fields = [
            "id", "code", "amount", "is_active", "max_uses", "times_used",
            "expires_at", "note", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "times_used", "created_at", "updated_at"]

    def validate_code(self, value):
        code = normalize_promo_code(value)
        if len(code) < 3:
            raise serializers.ValidationError("Code must be at least 3 characters.")
        if not all(ch.isalnum() or ch in "-_" for ch in code):
            raise serializers.ValidationError("Use only letters, numbers, dashes and underscores.")
        clash = PromoCode.objects.filter(code=code)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A promo code with this name already exists.")
        return code

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value

    def validate_max_uses(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError("Max uses must be at least 1, or empty for unlimited.")
        return value


class PromoCodeRedemptionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = PromoCodeRedemption
        fields = ["id", "user", "amount", "ip_address", "created_at"]

    def get_user(self, obj):
        return {"id": obj.user_id, "username": obj.user.username, "email": obj.user.email}


class PromoCodePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class AdminPromoCodeViewSet(viewsets.ModelViewSet):
    """Admin management of signup promo codes."""

    permission_classes = [IsAdminUser]
    serializer_class = PromoCodeSerializer
    pagination_class = PromoCodePagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = PromoCode.objects.all()
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(code__icontains=search)
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        promo = self.get_object()
        try:
            promo.delete()
        except ProtectedError:
            return Response(
                {"detail": "This code has already been used, so it can't be deleted. Turn it off instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        now = timezone.now()
        live = PromoCode.objects.filter(is_active=True).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        ).exclude(max_uses__isnull=False, times_used__gte=F("max_uses"))
        redemptions = PromoCodeRedemption.objects.all()
        unspent = DepositBonus.objects.filter(
            promo_redemption__isnull=False, status=DepositBonus.Status.ACTIVE
        ).aggregate(total=Sum("amount_remaining"))["total"]
        return Response({
            "total_codes": PromoCode.objects.count(),
            "live_codes": live.count(),
            "total_signups": redemptions.count(),
            "signups_last_7_days": redemptions.filter(created_at__gte=now - timedelta(days=7)).count(),
            "total_bonus_given": str(redemptions.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")),
            "bonus_still_unspent": str(unspent or Decimal("0.00")),
        })

    @action(detail=True, methods=["get"])
    def redemptions(self, request, pk=None):
        promo = self.get_object()
        qs = promo.redemptions.select_related("user")
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(PromoCodeRedemptionSerializer(page, many=True).data)
