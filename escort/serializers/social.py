from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from escort.models import Block, CompanionProfile, MemberSettings, Report
from escort.selectors.social import display_name, main_photo_url


class CompanionCardSerializer(serializers.ModelSerializer):
    """Card shown in grids. Expects the queryset from selectors.social.with_card_data."""

    name = serializers.CharField(source="display_name")
    location = serializers.CharField(source="city")
    rate = serializers.IntegerField(source="hourly_rate", allow_null=True)
    verified = serializers.BooleanField(source="is_verified")
    image = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = CompanionProfile
        fields = ["id", "public_id", "name", "age", "location", "rate", "image", "verified", "rating", "review_count"]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_image(self, companion: CompanionProfile) -> str | None:
        return main_photo_url(companion)

    @extend_schema_field(serializers.FloatField(allow_null=True))
    def get_rating(self, companion: CompanionProfile) -> float | None:
        value = getattr(companion, "rating_avg", None)
        return round(float(value), 1) if value is not None else None

    def get_review_count(self, companion: CompanionProfile) -> int:
        return int(getattr(companion, "review_total", 0) or 0)


class FavouriteSerializer(CompanionCardSerializer):
    saved_at = serializers.SerializerMethodField()

    class Meta(CompanionCardSerializer.Meta):
        fields = [*CompanionCardSerializer.Meta.fields, "saved_at"]

    @extend_schema_field(serializers.DateTimeField())
    def get_saved_at(self, companion: CompanionProfile):
        return self.context["saved_at"].get(companion.pk)


class FavouriteIdsSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField())


class FavouriteStateSerializer(serializers.Serializer):
    companion_id = serializers.IntegerField()
    saved = serializers.BooleanField()


class MemberSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemberSettings
        fields = [
            "notify_messages",
            "notify_replies",
            "notify_favourites_online",
            "newsletter",
            "show_online",
            "show_in_search",
            "read_receipts",
        ]


class BlockSerializer(serializers.ModelSerializer):
    member_id = serializers.IntegerField(source="blocked_id")
    name = serializers.SerializerMethodField()
    blocked_at = serializers.DateTimeField(source="created_at")

    class Meta:
        model = Block
        fields = ["member_id", "name", "blocked_at"]

    def get_name(self, block: Block) -> str:
        return display_name(block.blocked)


class BlockCreateSerializer(serializers.Serializer):
    """Block by member id, or by companion profile id (from a profile page)."""

    member_id = serializers.IntegerField(required=False)
    companion_id = serializers.IntegerField(required=False)

    def validate(self, attrs):
        if not attrs.get("member_id") and not attrs.get("companion_id"):
            raise serializers.ValidationError("Send member_id or companion_id.")
        return attrs


class ReportSerializer(serializers.ModelSerializer):
    details = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    # Plain string in the schema: avoids an enum-name clash with the companion "status" choices.
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Report
        fields = ["id", "target_type", "target_id", "reason", "details", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


