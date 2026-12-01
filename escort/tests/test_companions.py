from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from escort.models import CompanionProfile, Conversation, Favourite, Member, Message, Review

from .factories import EscortTestCase, client_for, make_companion, make_member


def url(name: str, *args) -> str:
    return reverse(f"escort:{name}", args=args)


def names(res) -> list[str]:
    return [row["name"] for row in res.data["results"]]


class BrowseVisibilityTests(EscortTestCase):
    def test_only_approved_active_searchable(self):
        make_companion(email="a@x.com", name="Visible")
        make_companion(email="b@x.com", name="Pending", status=CompanionProfile.Status.PENDING)
        make_companion(email="c@x.com", name="Suspended", status=CompanionProfile.Status.SUSPENDED)
        inactive = make_companion(email="d@x.com", name="Inactive")
        Member.objects.filter(pk=inactive.member_id).update(is_active=False)
        hidden = make_companion(email="e@x.com", name="Hidden")
        hidden.member.settings.show_in_search = False
        hidden.member.settings.save()
        res = client_for().get(url("companion-list"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(names(res), ["Visible"])

    def test_card_shape(self):
        companion = make_companion()
        author = make_member(email="r@x.com")
        Review.objects.create(author=author, companion=companion, author_name="R", rating=4, comment="Lovely evening out.")
        Review.objects.create(
            author=make_member(email="r2@x.com"), companion=companion, author_name="S", rating=5, comment="Hidden one here.", status="hidden"
        )
        card = client_for().get(url("companion-list")).data["results"][0]
        self.assertEqual(
            set(card),
            {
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
            },
        )
        self.assertEqual(card["rating"], 4.0)
        self.assertEqual(card["review_count"], 1)
        self.assertEqual(card["image"], "https://example.com/a.jpg")

    def test_online_respects_setting(self):
        companion = make_companion()
        Member.objects.filter(pk=companion.member_id).update(last_seen=timezone.now())
        self.assertTrue(client_for().get(url("companion-list")).data["results"][0]["online"])
        companion.member.settings.show_online = False
        companion.member.settings.save()
        self.assertFalse(client_for().get(url("companion-list")).data["results"][0]["online"])

    def test_no_n_plus_one(self):
        for i in range(3):
            make_companion(email=f"n{i}@x.com", name=f"N{i}")
        client = client_for()
        with CaptureQueriesContext(connection) as small:
            client.get(url("companion-list"))
        for i in range(3, 9):
            make_companion(email=f"n{i}@x.com", name=f"N{i}")
        with CaptureQueriesContext(connection) as big:
            res = client.get(url("companion-list"))
        self.assertEqual(len(res.data["results"]), 9)
        self.assertEqual(len(small.captured_queries), len(big.captured_queries))


class FilterSortTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        make_companion(email="a@x.com", name="Ann", city="Miami, FL", age=22, hourly_rate=350, availability="available_now", tags=["featured"])
        make_companion(email="b@x.com", name="Bea", city="Boston, MA", age=28, hourly_rate=450, availability="evenings")
        make_companion(email="c@x.com", name="Cat", city="Miami, FL", age=33, hourly_rate=550, availability="weekends", is_verified=False)
        make_companion(email="d@x.com", name="Dee", city="Denver, CO", age=40, hourly_rate=700, availability="by_appointment")
        self.client = client_for()

    def get(self, **params):
        return names(self.client.get(url("companion-list"), params))

    def test_filters(self):
        self.assertEqual(sorted(self.get(city="Miami, FL")), ["Ann", "Cat"])
        self.assertEqual(len(self.get(city="All")), 4)
        self.assertEqual(self.get(q="bea"), ["Bea"])
        self.assertEqual(sorted(self.get(q="miami")), ["Ann", "Cat"])
        self.assertEqual(self.get(age="18-25"), ["Ann"])
        self.assertEqual(self.get(age="26-30"), ["Bea"])
        self.assertEqual(self.get(age="31-35"), ["Cat"])
        self.assertEqual(self.get(age="36+"), ["Dee"])
        self.assertEqual(self.get(price="Under $400"), ["Ann"])
        self.assertEqual(self.get(price="$400-$500"), ["Bea"])
        self.assertEqual(self.get(price="$500-$600"), ["Cat"])
        self.assertEqual(self.get(price="Over $600"), ["Dee"])
        self.assertEqual(self.get(availability="weekends"), ["Cat"])
        self.assertNotIn("Cat", self.get(verified="true"))

    def test_sorts(self):
        self.assertEqual(self.get(sort="price_asc"), ["Ann", "Bea", "Cat", "Dee"])
        self.assertEqual(self.get(sort="price_desc"), ["Dee", "Cat", "Bea", "Ann"])
        self.assertEqual(self.get(sort="newest")[0], "Dee")
        self.assertEqual(self.get()[0], "Ann")  # featured first
        bea = CompanionProfile.objects.get(display_name="Bea")
        Review.objects.create(author=make_member(email="r@x.com"), companion=bea, author_name="R", rating=5, comment="Really great night.")
        self.assertEqual(self.get(sort="top_rated")[0], "Bea")

    def test_pagination(self):
        res = self.client.get(url("companion-list"), {"page_size": 2})
        self.assertEqual(res.data["count"], 4)
        self.assertEqual(len(res.data["results"]), 2)
        self.assertIsNotNone(res.data["next"])

    def test_cities_and_sections(self):
        self.assertEqual(self.client.get(url("companion-cities")).data, ["Boston, MA", "Denver, CO", "Miami, FL"])
        sections = self.client.get(url("companion-sections")).data
        self.assertEqual(set(sections), {"best_selling", "featured", "super_sexy", "recommended"})
        self.assertEqual([c["name"] for c in sections["featured"]], ["Ann"])


class DetailTests(EscortTestCase):
    def test_detail_shape_and_views(self):
        companion = make_companion(languages=["English"], availability="evenings")
        res = client_for().get(url("companion-detail", companion.pk))
        self.assertEqual(res.status_code, 200)
        for key in ("bio", "services", "languages", "photos", "availability", "available_days", "is_favourite", "last_seen_text"):
            self.assertIn(key, res.data)
        self.assertEqual(res.data["availability"], "Evenings Only")
        companion.refresh_from_db()
        self.assertEqual(companion.profile_views, 1)

    def test_owner_views_do_not_count(self):
        companion = make_companion()
        client_for(companion.member).get(url("companion-detail", companion.pk))
        companion.refresh_from_db()
        self.assertEqual(companion.profile_views, 0)

    def test_pending_hidden_from_strangers_visible_to_owner(self):
        companion = make_companion(status=CompanionProfile.Status.PENDING)
        self.assertEqual(client_for().get(url("companion-detail", companion.pk)).status_code, 404)
        self.assertEqual(client_for(make_member(email="x@x.com")).get(url("companion-detail", companion.pk)).status_code, 404)
        res = client_for(companion.member).get(url("companion-detail", companion.pk))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["is_own_profile"])

    def test_is_favourite(self):
        companion = make_companion()
        member = make_member(email="fan@x.com")
        Favourite.objects.create(member=member, companion=companion)
        self.assertTrue(client_for(member).get(url("companion-detail", companion.pk)).data["is_favourite"])
        self.assertFalse(client_for().get(url("companion-detail", companion.pk)).data["is_favourite"])

    def test_last_seen_text(self):
        companion = make_companion()
        Member.objects.filter(pk=companion.member_id).update(last_seen=timezone.now() - timedelta(hours=3))
        self.assertEqual(client_for().get(url("companion-detail", companion.pk)).data["last_seen_text"], "Active 3h ago")

    def test_similar_same_city_first(self):
        me = make_companion(email="me@x.com", name="Me", city="Miami, FL")
        make_companion(email="o@x.com", name="Other", city="Boston, MA")
        make_companion(email="s@x.com", name="Same", city="Miami, FL")
        res = client_for().get(url("companion-similar", me.pk))
        self.assertEqual([c["name"] for c in res.data], ["Same", "Other"])

    def test_public_id_lookup_across_public_endpoints(self):
        companion = make_companion(name="Sofia Rose")
        other = make_companion(email="other@x.com", name="Emma", city=companion.city)
        self.assertTrue(companion.public_id.startswith("sofia-rose-"))

        detail = client_for().get(url("companion-detail", companion.public_id))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["id"], companion.pk)
        self.assertEqual(detail.data["public_id"], companion.public_id)

        similar = client_for().get(url("companion-similar", companion.public_id))
        self.assertEqual(similar.status_code, 200)
        self.assertEqual([item["public_id"] for item in similar.data], [other.public_id])

        fan = make_member(email="slugfan@x.com")
        post_review = client_for(fan).post(
            url("companion-reviews", companion.public_id),
            {"author_name": "Daniel K.", "rating": 5, "comment": "Unforgettable evening together."},
        )
        self.assertEqual(post_review.status_code, 201, post_review.data)
        reviews = client_for().get(url("companion-reviews", companion.public_id))
        self.assertEqual(reviews.status_code, 200)
        self.assertEqual(len(reviews.data["results"]), 1)


class ReviewTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.companion = make_companion()
        self.member = make_member(email="fan@x.com")
        self.payload = {"author_name": "Daniel K.", "rating": 5, "comment": "Wonderful evening, thank you!"}

    def test_list_only_visible(self):
        Review.objects.create(author=self.member, companion=self.companion, author_name="A", rating=4, comment="Shown review text.")
        Review.objects.create(
            author=make_member(email="z@x.com"), companion=self.companion, author_name="B", rating=1, comment="Hidden review text.", status="hidden"
        )
        res = client_for().get(url("companion-reviews", self.companion.pk))
        self.assertEqual([r["author_name"] for r in res.data["results"]], ["A"])

    def test_anonymous_cannot_post(self):
        self.assertEqual(client_for().post(url("companion-reviews", self.companion.pk), self.payload).status_code, 401)

    def test_post_and_duplicate(self):
        client = client_for(self.member)
        res = client.post(url("companion-reviews", self.companion.pk), self.payload)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertFalse(res.data["verified"])
        again = client.post(url("companion-reviews", self.companion.pk), self.payload)
        self.assertEqual(again.status_code, 400)
        self.assertIn("already reviewed", str(again.data))

    def test_cannot_review_self(self):
        res = client_for(self.companion.member).post(url("companion-reviews", self.companion.pk), self.payload)
        self.assertEqual(res.status_code, 400)

    def test_validation(self):
        res = client_for(self.member).post(url("companion-reviews", self.companion.pk), {"author_name": "D", "rating": 6, "comment": "short"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.data), {"author_name", "rating", "comment"})

    def test_verified_after_chatting(self):
        conversation = Conversation.objects.create(member=self.member, companion=self.companion)
        Message.objects.create(conversation=conversation, sender=self.member, text="Hi there!")
        res = client_for(self.member).post(url("companion-reviews", self.companion.pk), self.payload)
        self.assertTrue(res.data["verified"])
