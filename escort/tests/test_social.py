from django.urls import reverse

from escort.models import Block, CompanionProfile, Conversation, Favourite, Message, Report, Review

from .factories import EscortTestCase, client_for, make_companion, make_member


def url(name: str, *args) -> str:
    return reverse(f"escort:{name}", args=args)


class SettingsTests(EscortTestCase):
    def test_get_and_patch_own_settings_only(self):
        me, other = make_member(), make_member(email="other@example.com")
        client = client_for(me)
        self.assertTrue(client.get(url("me-settings")).data["read_receipts"])
        res = client.patch(url("me-settings"), {"read_receipts": False, "newsletter": True, "member": other.pk})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertFalse(res.data["read_receipts"])
        other.settings.refresh_from_db()
        self.assertTrue(other.settings.read_receipts)
        self.assertFalse(client_for(other).get(url("me-settings")).data["newsletter"])

    def test_requires_login(self):
        self.assertEqual(client_for().get(url("me-settings")).status_code, 401)


class FavouriteTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.me = make_member()
        self.client = client_for(self.me)
        self.sofia = make_companion()
        self.emma = make_companion(email="emma@example.com", name="Emma")

    def test_add_is_idempotent_and_listed(self):
        for _ in range(2):
            res = self.client.put(url("favourite-detail", self.sofia.pk))
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.data["saved"])
        self.assertEqual(Favourite.objects.filter(member=self.me).count(), 1)
        listing = self.client.get(url("favourites")).data
        self.assertEqual(listing["count"], 1)
        card = listing["results"][0]
        self.assertEqual(card["name"], "Sofia")
        self.assertEqual(card["image"], "https://example.com/a.jpg")
        self.assertIsNotNone(card["saved_at"])

    def test_ids_remove_and_clear(self):
        self.client.put(url("favourite-detail", self.sofia.pk))
        self.client.put(url("favourite-detail", self.emma.pk))
        self.assertCountEqual(self.client.get(url("favourite-ids")).data["ids"], [self.sofia.pk, self.emma.pk])
        self.assertEqual(self.client.delete(url("favourite-detail", self.sofia.pk)).status_code, 200)
        self.assertEqual(self.client.delete(url("favourite-detail", self.sofia.pk)).status_code, 200)  # idempotent
        self.assertEqual(self.client.get(url("favourite-ids")).data["ids"], [self.emma.pk])
        self.assertEqual(self.client.delete(url("favourites")).status_code, 204)
        self.assertEqual(self.client.get(url("favourite-ids")).data["ids"], [])

    def test_only_public_companions(self):
        pending = make_companion(email="p@example.com", name="Pending", status=CompanionProfile.Status.PENDING)
        self.assertEqual(self.client.put(url("favourite-detail", pending.pk)).status_code, 404)
        self.client.put(url("favourite-detail", self.sofia.pk))
        self.sofia.status = CompanionProfile.Status.SUSPENDED
        self.sofia.save()
        self.assertEqual(self.client.get(url("favourites")).data["count"], 0)
        self.assertEqual(self.client.get(url("favourite-ids")).data["ids"], [])

    def test_rating_on_card(self):
        Review.objects.create(author=self.me, companion=self.sofia, author_name="Dan", rating=4, comment="Lovely evening out.")
        Review.objects.create(
            author=make_member(email="x@example.com"), companion=self.sofia, author_name="X", rating=5, comment="Great time!"
        )
        Review.objects.create(
            author=make_member(email="y@example.com"), companion=self.sofia, author_name="Y", rating=1,
            comment="Hidden one.", status=Review.Status.HIDDEN,
        )
        self.client.put(url("favourite-detail", self.sofia.pk))
        card = self.client.get(url("favourites")).data["results"][0]
        self.assertEqual(card["rating"], 4.5)
        self.assertEqual(card["review_count"], 2)


class BlockTests(EscortTestCase):
    def test_block_list_unblock(self):
        me, other = make_member(), make_member(email="other@example.com", first_name="Olly")
        client = client_for(me)
        self.assertEqual(client.post(url("blocks"), {"member_id": me.pk}).status_code, 400)
        res = client.post(url("blocks"), {"member_id": other.pk})
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(client.post(url("blocks"), {"member_id": other.pk}).status_code, 201)  # idempotent
        self.assertEqual(Block.objects.count(), 1)
        self.assertEqual(client.get(url("blocks")).data[0]["name"], "Olly")
        self.assertEqual(client.delete(url("block-detail", other.pk)).status_code, 204)
        self.assertEqual(Block.objects.count(), 0)

    def test_block_by_companion_id(self):
        me = make_member()
        sofia = make_companion()
        res = client_for(me).post(url("blocks"), {"companion_id": sofia.pk})
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["member_id"], sofia.member_id)
        self.assertEqual(res.data["name"], "Sofia")

    def test_needs_a_target(self):
        self.assertEqual(client_for(make_member()).post(url("blocks"), {}).status_code, 400)


class ReportTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.me = make_member()
        self.client = client_for(self.me)
        self.sofia = make_companion()

    def test_report_companion(self):
        res = self.client.post(
            url("reports"), {"target_type": "companion", "target_id": self.sofia.pk, "reason": "fake", "details": "Stolen photos"}
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(Report.objects.get().status, Report.Status.OPEN)

    def test_validation(self):
        bad = [
            {"target_type": "companion", "target_id": 99999, "reason": "fake"},
            {"target_type": "nope", "target_id": self.sofia.pk, "reason": "fake"},
            {"target_type": "companion", "target_id": self.sofia.pk, "reason": "because"},
            {"target_type": "member", "target_id": self.me.pk, "reason": "other"},
        ]
        for body in bad:
            self.assertIn(self.client.post(url("reports"), body).status_code, (400, 404), body)
        self.assertEqual(Report.objects.count(), 0)

    def test_message_report_only_from_own_chat(self):
        conversation = Conversation.objects.create(member=self.me, companion=self.sofia)
        message = Message.objects.create(conversation=conversation, sender=self.sofia.member, text="Hi there")
        outsider = client_for(make_member(email="out@example.com"))
        self.assertEqual(
            outsider.post(url("reports"), {"target_type": "message", "target_id": message.pk, "reason": "scam"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(url("reports"), {"target_type": "message", "target_id": message.pk, "reason": "scam"}).status_code,
            201,
        )

    def test_uses_report_throttle(self):
        from escort.auth import ReportThrottle
        from escort.views.social import ReportCreateView

        self.assertIn(ReportThrottle, ReportCreateView.throttle_classes)
