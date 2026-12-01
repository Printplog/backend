"""Reads for the public browse pages."""

from datetime import timedelta

from django.db.models import Avg, Case, Count, F, IntegerField, Prefetch, Q, QuerySet, Value, When
from django.utils import timezone

from escort.models import CompanionProfile, Favourite, Member, Photo, Review

ONLINE_WINDOW = timedelta(minutes=5)

AGE_RANGES = {"18-25": (18, 25), "26-30": (26, 30), "31-35": (31, 35), "36+": (36, 99)}
PRICE_RANGES = {
    "Under $400": (None, 399),
    "$400-$500": (400, 500),
    "$500-$600": (500, 600),
    "Over $600": (601, None),
}
SORTS = ("recommended", "top_rated", "price_asc", "price_desc", "newest")

_VISIBLE_REVIEWS = Q(reviews__status=Review.Status.VISIBLE)


def _with_card_data(qs: QuerySet[CompanionProfile]) -> QuerySet[CompanionProfile]:
    approved_photos = Photo.objects.filter(status=Photo.Status.APPROVED).order_by("order", "id")
    return (
        qs.select_related("member", "member__settings")
        .annotate(
            rating_avg=Avg("reviews__rating", filter=_VISIBLE_REVIEWS),
            review_total=Count("reviews", filter=_VISIBLE_REVIEWS, distinct=True),
        )
        .prefetch_related(Prefetch("photos", queryset=approved_photos, to_attr="approved_photos"))
    )


def public_companions() -> QuerySet[CompanionProfile]:
    """Companions anyone may see: approved, active account, visible in search."""
    return _with_card_data(
        CompanionProfile.objects.filter(
            status=CompanionProfile.Status.APPROVED,
            member__is_active=True,
            member__settings__show_in_search=True,
        )
    )


def lookup_filter(identifier: int | str) -> Q:
    raw = str(identifier).strip()
    if raw.isdigit():
        return Q(public_id=raw) | Q(pk=int(raw))
    return Q(public_id=raw)


def companion_for_viewer(pk: int | str, viewer) -> CompanionProfile | None:
    """A public companion, or the viewer's own profile whatever its status."""
    filt = lookup_filter(pk)
    found = public_companions().filter(filt).first()
    if found is None and isinstance(viewer, Member):
        found = _with_card_data(CompanionProfile.objects.filter(filt, member=viewer)).first()
    return found


def _featured_first() -> Case:
    # JSON text match works on SQLite (dev/tests) and Postgres alike.
    return Case(When(tags__icontains='"featured"', then=Value(0)), default=Value(1), output_field=IntegerField())


def filter_and_sort(qs: QuerySet[CompanionProfile], params) -> QuerySet[CompanionProfile]:
    city = (params.get("city") or "").strip()
    if city and city != "All":
        qs = qs.filter(city__iexact=city)

    q = (params.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(display_name__icontains=q) | Q(city__icontains=q))

    age = AGE_RANGES.get(params.get("age") or "")
    if age:
        qs = qs.filter(age__gte=age[0], age__lte=age[1])

    price = PRICE_RANGES.get(params.get("price") or "")
    if price:
        low, high = price
        if low is not None:
            qs = qs.filter(hourly_rate__gte=low)
        if high is not None:
            qs = qs.filter(hourly_rate__lte=high)

    availability = params.get("availability")
    if availability in CompanionProfile.Availability.values:
        qs = qs.filter(availability=availability)

    if (params.get("verified") or "").lower() in ("1", "true", "yes"):
        qs = qs.filter(is_verified=True)

    sort = params.get("sort") or "recommended"
    rating_desc = F("rating_avg").desc(nulls_last=True)
    if sort == "top_rated":
        return qs.order_by(rating_desc, "-review_total", "id")
    if sort == "price_asc":
        return qs.order_by(F("hourly_rate").asc(nulls_last=True), "id")
    if sort == "price_desc":
        return qs.order_by(F("hourly_rate").desc(nulls_last=True), "id")
    if sort == "newest":
        return qs.order_by("-created_at", "-id")
    return qs.annotate(featured_rank=_featured_first()).order_by("featured_rank", rating_desc, "id")


def cities() -> list[str]:
    values = public_companions().exclude(city="").values_list("city", flat=True).distinct()
    return sorted(set(values))


def by_tag(tag: str, limit: int = 12) -> list[CompanionProfile]:
    return list(
        public_companions().filter(tags__icontains=f'"{tag}"').order_by(F("rating_avg").desc(nulls_last=True), "id")[:limit]
    )


def similar(companion: CompanionProfile, limit: int = 4) -> list[CompanionProfile]:
    same_city = Case(When(city__iexact=companion.city, then=Value(0)), default=Value(1), output_field=IntegerField())
    return list(
        public_companions()
        .exclude(pk=companion.pk)
        .annotate(city_rank=same_city)
        .order_by("city_rank", F("rating_avg").desc(nulls_last=True), "id")[:limit]
    )


def visible_reviews(companion: CompanionProfile) -> QuerySet[Review]:
    return companion.reviews.filter(status=Review.Status.VISIBLE).order_by("-created_at", "-id")


def is_favourite(companion: CompanionProfile, viewer) -> bool:
    return isinstance(viewer, Member) and Favourite.objects.filter(member=viewer, companion=companion).exists()


def is_online(member: Member) -> bool:
    settings_row = getattr(member, "settings", None)
    if settings_row is not None and not settings_row.show_online:
        return False
    return bool(member.last_seen and timezone.now() - member.last_seen <= ONLINE_WINDOW)


def last_seen_text(member: Member) -> str:
    settings_row = getattr(member, "settings", None)
    if settings_row is not None and not settings_row.show_online:
        return ""
    if not member.last_seen:
        return ""
    delta = timezone.now() - member.last_seen
    if delta <= ONLINE_WINDOW:
        return "Online now"
    if delta < timedelta(hours=1):
        return f"Active {max(1, int(delta.total_seconds() // 60))}m ago"
    if delta < timedelta(days=1):
        return f"Active {int(delta.total_seconds() // 3600)}h ago"
    if delta < timedelta(days=2):
        return "Active yesterday"
    if delta < timedelta(days=7):
        return f"Active {delta.days} days ago"
    return "Active over a week ago"
