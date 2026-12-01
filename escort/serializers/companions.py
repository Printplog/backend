from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from escort.models import CompanionProfile, Review
from escort.selectors import companions as selectors


def _main_photo_url(companion: CompanionProfile) -> str | None:
    photos = getattr(companion, "approved_photos", None)
    if photos is None:
        photos = list(companion.photos.filter(status="approved").order_by("order", "id")[:1])
    return photos[0].url if photos else None


def _rating(companion: CompanionProfile) -> float | None:
    value = getattr(companion, "rating_avg", None)
    return round(float(value), 1) if value is not None else None


class CompanionCardSerializer(serializers.ModelSerializer):
    """What a profile card shows (home sections, browse, favourites, similar)."""

    name = serializers.CharField(source="display_name")
    location = serializers.CharField(source="city")
    rate = serializers.IntegerField(source="hourly_rate", allow_null=True)
    image = serializers.SerializerMethodField()
    verified = serializers.SerializerMethodField()
    is_test_profile = serializers.SerializerMethodField()
    availability_code = serializers.CharField(source="availability", read_only=True)
    rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()
    online = serializers.SerializerMethodField()

    class Meta:
        model = CompanionProfile
        fields = [
            "id",
            "public_id",
            "name",
            "age",
            "location",
            "rate",
            "image",
            "verified",
            "is_test_profile",
            "availability_code",
            "rating",
            "review_count",
            "is_available_now",
            "online",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_image(self, obj: CompanionProfile) -> str | None:
        return _main_photo_url(obj)

    def get_verified(self, obj: CompanionProfile) -> bool:
        return bool(obj.is_verified and obj.is_live)

    def get_is_test_profile(self, obj: CompanionProfile) -> bool:
        return obj.is_test_profile

    @extend_schema_field(serializers.FloatField(allow_null=True))
    def get_rating(self, obj: CompanionProfile) -> float | None:
        return _rating(obj)

    def get_review_count(self, obj: CompanionProfile) -> int:
        return int(getattr(obj, "review_total", 0) or 0)

    def get_online(self, obj: CompanionProfile) -> bool:
        return selectors.is_online(obj.member)


class CompanionDetailSerializer(CompanionCardSerializer):
    availability = serializers.CharField(source="get_availability_display")
    services = serializers.ListField(child=serializers.CharField())
    languages = serializers.ListField(child=serializers.CharField())
    available_days = serializers.ListField(child=serializers.CharField())
    photos = serializers.SerializerMethodField()
    is_favourite = serializers.SerializerMethodField()
    last_seen_text = serializers.SerializerMethodField()
    is_own_profile = serializers.SerializerMethodField()
    test_notice = serializers.SerializerMethodField()

    class Meta(CompanionCardSerializer.Meta):
        fields = CompanionCardSerializer.Meta.fields + [
            "bio",
            "services",
            "languages",
            "height",
            "body_type",
            "hair",
            "eyes",
            "availability",
            "availability_code",
            "available_days",
            "availability_note",
            "photos",
            "is_favourite",
            "last_seen_text",
            "is_own_profile",
            "test_notice",
        ]
        read_only_fields = fields

    def get_photos(self, obj: CompanionProfile) -> list[str]:
        return [p.url for p in getattr(obj, "approved_photos", [])]

    def get_is_favourite(self, obj: CompanionProfile) -> bool:
        return selectors.is_favourite(obj, self.context.get("viewer"))

    def get_last_seen_text(self, obj: CompanionProfile) -> str:
        return selectors.last_seen_text(obj.member)

    def get_is_own_profile(self, obj: CompanionProfile) -> bool:
        viewer = self.context.get("viewer")
        return getattr(viewer, "pk", None) == obj.member_id

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_test_notice(self, obj: CompanionProfile) -> str | None:
        return obj.test_notice


class SectionsSerializer(serializers.Serializer):
    best_selling = CompanionCardSerializer(many=True)
    featured = CompanionCardSerializer(many=True)
    super_sexy = CompanionCardSerializer(many=True)
    recommended = CompanionCardSerializer(many=True)


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["id", "author_name", "rating", "comment", "created_at", "verified"]
        read_only_fields = fields


class ReviewCreateSerializer(serializers.Serializer):
    author_name = serializers.CharField(min_length=2, max_length=40, trim_whitespace=True)
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(min_length=10, max_length=600, trim_whitespace=True)
