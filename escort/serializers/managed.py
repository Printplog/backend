"""Serializers for SharpToolz-managed EliteCompanions profiles."""

from rest_framework import serializers

from escort.models import CompanionProfile, Review
from escort.selectors import managed as managed_selectors
from escort.serializers.companion_self import OwnPhotoSerializer


class ManagedOwnerSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()


class ManagedReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["id", "author_name", "rating", "comment", "verified", "status", "created_at"]
        read_only_fields = fields


class ManagedProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="member.email", read_only=True)
    password = serializers.CharField(source="managed_password", read_only=True)
    is_active = serializers.BooleanField(source="member.is_active", read_only=True)
    show_in_search = serializers.SerializerMethodField()
    show_online = serializers.SerializerMethodField()
    photos = OwnPhotoSerializer(many=True, read_only=True)
    reviews = serializers.SerializerMethodField()
    stats = serializers.SerializerMethodField()
    subscription_status = serializers.SerializerMethodField()
    is_live = serializers.SerializerMethodField()
    is_test_profile = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()
    needs_renewal_reminder = serializers.SerializerMethodField()
    test_notice = serializers.SerializerMethodField()
    unread_messages_count = serializers.SerializerMethodField()
    owner = serializers.SerializerMethodField()

    class Meta:
        model = CompanionProfile
        fields = [
            "id",
            "public_id",
            "display_name",
            "email",
            "password",
            "auth_token",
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
            "is_verified",
            "tags",
            "status",
            "is_active",
            "show_in_search",
            "show_online",
            "profile_views",
            "is_test",
            "subscription_status",
            "is_live",
            "is_test_profile",
            "subscription_started_at",
            "subscription_expires_at",
            "days_remaining",
            "needs_renewal_reminder",
            "test_notice",
            "credentials_email_sent_at",
            "unread_messages_count",
            "photos",
            "reviews",
            "stats",
            "owner",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_show_in_search(self, obj: CompanionProfile) -> bool:
        settings_row = getattr(obj.member, "settings", None)
        return bool(settings_row.show_in_search) if settings_row is not None else True

    def get_show_online(self, obj: CompanionProfile) -> bool:
        settings_row = getattr(obj.member, "settings", None)
        return bool(settings_row.show_online) if settings_row is not None else True

    def get_reviews(self, obj: CompanionProfile) -> list[dict]:
        return ManagedReviewSerializer(managed_selectors.list_profile_reviews(obj), many=True).data

    def get_stats(self, obj: CompanionProfile) -> dict:
        return managed_selectors.profile_metrics(obj)

    def get_subscription_status(self, obj: CompanionProfile) -> str:
        return obj.effective_subscription_status

    def get_is_live(self, obj: CompanionProfile) -> bool:
        return obj.is_live

    def get_is_test_profile(self, obj: CompanionProfile) -> bool:
        return obj.is_test_profile

    def get_days_remaining(self, obj: CompanionProfile) -> int:
        return obj.days_remaining

    def get_needs_renewal_reminder(self, obj: CompanionProfile) -> bool:
        return obj.needs_renewal_reminder

    def get_test_notice(self, obj: CompanionProfile) -> str | None:
        return obj.test_notice

    def get_unread_messages_count(self, obj: CompanionProfile) -> int:
        unread_map = self.context.get("unread_map")
        if unread_map is not None:
            return unread_map.get(obj.pk, 0)
        return managed_selectors.unread_messages_by_profile([obj]).get(obj.pk, 0)

    def get_owner(self, obj: CompanionProfile) -> dict | None:
        if not obj.owner:
            return None
        return {
            "id": obj.owner.pk,
            "username": obj.owner.username,
            "email": obj.owner.email,
        }
