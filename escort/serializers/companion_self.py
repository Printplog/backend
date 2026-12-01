from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from escort.models import CompanionProfile, Photo, VerificationRequest
from escort.models.companion import RATE_MAX, RATE_MIN

SERVICE_OPTIONS = [
    "Dinner Dates",
    "Romantic Evenings",
    "Weekend Getaways",
    "Concerts & Shows",
    "Coffee & Brunch",
    "Museum Tours",
    "Event Plus-One",
    "Art & Culture",
    "Nightlife",
    "Wine Evenings",
]
DAY_OPTIONS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BIO_MIN = 50
BIO_MAX = 600


def _unique_in(values: list[str], allowed: list[str], label: str) -> list[str]:
    bad = [v for v in values if v not in allowed]
    if bad:
        raise serializers.ValidationError(f"Unknown {label}: {', '.join(bad)}.")
    # Keep the canonical order and drop duplicates.
    return [a for a in allowed if a in values]


class OwnPhotoSerializer(serializers.ModelSerializer):
    url = serializers.CharField(read_only=True)
    is_main = serializers.SerializerMethodField()

    class Meta:
        model = Photo
        fields = ["id", "url", "status", "order", "is_main"]
        read_only_fields = fields

    def get_is_main(self, photo: Photo) -> bool:
        return photo.order == 0


class VerificationStatusSerializer(serializers.ModelSerializer):
    """Never exposes the files themselves, only whether they were received."""

    has_id_document = serializers.SerializerMethodField()
    has_selfie = serializers.SerializerMethodField()

    class Meta:
        model = VerificationRequest
        fields = ["status", "has_id_document", "has_selfie", "confirmed_adult", "confirmed_own_photos", "accepted_terms"]
        read_only_fields = fields

    def get_has_id_document(self, obj: VerificationRequest) -> bool:
        return bool(obj.id_document)

    def get_has_selfie(self, obj: VerificationRequest) -> bool:
        return bool(obj.selfie)


class _EditableFieldsMixin(serializers.ModelSerializer):
    display_name = serializers.CharField(min_length=2, max_length=40, required=False, trim_whitespace=True)
    age = serializers.IntegerField(min_value=18, max_value=99, required=False, allow_null=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True, trim_whitespace=True)
    bio = serializers.CharField(max_length=BIO_MAX, required=False, allow_blank=True, trim_whitespace=True)
    hourly_rate = serializers.IntegerField(min_value=RATE_MIN, max_value=RATE_MAX, required=False, allow_null=True)
    services = serializers.ListField(child=serializers.CharField(), required=False, max_length=len(SERVICE_OPTIONS))
    available_days = serializers.ListField(child=serializers.CharField(), required=False, max_length=7)
    availability_note = serializers.CharField(max_length=200, required=False, allow_blank=True, trim_whitespace=True)

    def validate_services(self, value):
        return _unique_in(value, SERVICE_OPTIONS, "service")

    def validate_available_days(self, value):
        return _unique_in(value, DAY_OPTIONS, "day")


class ApplicationSerializer(_EditableFieldsMixin):
    """The 'become a companion' draft. Everything optional until submit."""

    status = serializers.CharField(read_only=True)
    photos = OwnPhotoSerializer(many=True, read_only=True)
    verification = serializers.SerializerMethodField()
    application_step = serializers.IntegerField(min_value=0, max_value=4, required=False)

    class Meta:
        model = CompanionProfile
        fields = [
            "id",
            "public_id",
            "status",
            "display_name",
            "age",
            "city",
            "bio",
            "hourly_rate",
            "services",
            "available_days",
            "availability_note",
            "application_step",
            "submitted_at",
            "rejection_reason",
            "photos",
            "verification",
        ]
        read_only_fields = ["id", "public_id", "status", "submitted_at", "rejection_reason", "photos", "verification"]

    def get_verification(self, obj: CompanionProfile) -> dict | None:
        verification = getattr(obj, "verification", None)
        return VerificationStatusSerializer(verification).data if verification else None


class OwnProfileSerializer(_EditableFieldsMixin):
    """A companion's own full profile, for the dashboard."""

    photos = OwnPhotoSerializer(many=True, read_only=True)
    languages = serializers.ListField(child=serializers.CharField(max_length=30), required=False, max_length=10)
    verification = serializers.SerializerMethodField()
    is_test_profile = serializers.SerializerMethodField()
    test_notice = serializers.SerializerMethodField()
    show_in_search = serializers.SerializerMethodField()

    class Meta:
        model = CompanionProfile
        fields = [
            "id",
            "public_id",
            "status",
            "is_verified",
            "is_test_profile",
            "test_notice",
            "show_in_search",
            "rejection_reason",
            "submitted_at",
            "display_name",
            "age",
            "city",
            "bio",
            "height",
            "body_type",
            "hair",
            "eyes",
            "languages",
            "hourly_rate",
            "services",
            "available_days",
            "availability",
            "availability_note",
            "is_available_now",
            "profile_views",
            "photos",
            "verification",
        ]
        read_only_fields = [
            "id",
            "public_id",
            "status",
            "is_verified",
            "is_test_profile",
            "test_notice",
            "show_in_search",
            "rejection_reason",
            "submitted_at",
            "is_available_now",
            "profile_views",
            "photos",
            "verification",
        ]
        extra_kwargs = {
            "height": {"required": False},
            "body_type": {"required": False},
            "hair": {"required": False},
            "eyes": {"required": False},
            "availability": {"required": False},
        }

    def get_verification(self, obj: CompanionProfile) -> dict | None:
        verification = getattr(obj, "verification", None)
        return VerificationStatusSerializer(verification).data if verification else None

    def get_is_test_profile(self, obj: CompanionProfile) -> bool:
        return obj.is_test_profile

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_test_notice(self, obj: CompanionProfile) -> str | None:
        return obj.test_notice

    def get_show_in_search(self, obj: CompanionProfile) -> bool:
        settings_row = getattr(obj.member, "settings", None)
        return bool(settings_row.show_in_search) if settings_row is not None else True

    def validate_bio(self, value: str) -> str:
        if value and len(value) < BIO_MIN:
            raise serializers.ValidationError(f"Write at least {BIO_MIN} characters.")
        return value


class PhotoUploadSerializer(serializers.Serializer):
    image = serializers.FileField()


class PhotoReorderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), min_length=1)


class VerificationUploadSerializer(serializers.Serializer):
    id_document = serializers.FileField(required=False)
    selfie = serializers.FileField(required=False)
    confirmed_adult = serializers.BooleanField(required=False)
    confirmed_own_photos = serializers.BooleanField(required=False)
    accepted_terms = serializers.BooleanField(required=False)


class AvailabilitySerializer(serializers.Serializer):
    is_available_now = serializers.BooleanField()


class StatsSerializer(serializers.Serializer):
    profile_views = serializers.IntegerField()
    favourites = serializers.IntegerField()
    conversations = serializers.IntegerField()
    unread_messages = serializers.IntegerField()
    rating = serializers.FloatField(allow_null=True)
    review_count = serializers.IntegerField()


class EmptyApplicationSerializer(serializers.Serializer):
    status = serializers.CharField()
