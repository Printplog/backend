"""Test helpers: members, companions, and API clients logged in as a member."""

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from escort.auth import start_session
from escort.models import CompanionProfile, Member, Photo

PASSWORD = "Sunny-days-2026"


def make_member(email: str = "member@example.com", first_name: str = "Daniel", **extra) -> Member:
    member = Member(email=email, first_name=first_name, confirmed_adult=True, **extra)
    member.set_password(PASSWORD)
    member.save()
    return member


def make_companion(
    email: str = "sofia@example.com",
    name: str = "Sofia",
    status: str = CompanionProfile.Status.APPROVED,
    **fields,
) -> CompanionProfile:
    member = make_member(email=email, first_name=name, role=Member.Role.COMPANION)
    defaults = dict(
        display_name=name,
        age=24,
        city="New York, NY",
        bio="Warm, curious and always up for a good conversation over dinner.",
        hourly_rate=500,
        services=["Dinner Dates"],
        available_days=["Fri", "Sat"],
        status=status,
        is_verified=status == CompanionProfile.Status.APPROVED,
    )
    defaults.update(fields)
    companion = CompanionProfile.objects.create(member=member, **defaults)
    Photo.objects.create(companion=companion, external_url="https://example.com/a.jpg", status=Photo.Status.APPROVED)
    return companion


class _FakeRequest:
    headers: dict = {}


class _CookieJar:
    def __init__(self):
        self.cookies: dict = {}

    def set_cookie(self, key, value, **kwargs):
        self.cookies[key] = value


def client_for(member: Member | None = None, *, enforce_csrf: bool = False) -> APIClient:
    """An API client, optionally logged in as `member` through a real MemberSession cookie."""
    client = APIClient(enforce_csrf_checks=enforce_csrf)
    if member is not None:
        jar = _CookieJar()
        start_session(_FakeRequest(), jar, member, remember=True)
        for key, value in jar.cookies.items():
            client.cookies[key] = value
    return client


class EscortTestCase(TestCase):
    """Clears rate-limit counters between tests."""

    def setUp(self):
        super().setUp()
        cache.clear()
