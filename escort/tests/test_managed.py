from datetime import timedelta
from decimal import Decimal
from django.core.management import call_command

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from escort.models import CompanionProfile, Conversation, Message, Photo, Review
from escort.tests.factories import EscortTestCase, client_for, make_member
from escort.tests.helpers_media import TempMediaMixin, jpeg
from wallet.models import Wallet

User = get_user_model()


class ManagedEscortTests(TempMediaMixin, EscortTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            username="owner1",
            email="owner1@sharptoolz.com",
            password="Password123!",
            email_verified=True,
        )
        self.other_user = User.objects.create_user(
            username="owner2",
            email="owner2@sharptoolz.com",
            password="Password123!",
            email_verified=True,
        )
        self.admin_user = User.objects.create_user(
            username="admin1",
            email="admin1@sharptoolz.com",
            password="Password123!",
            is_staff=True,
            is_superuser=True,
            email_verified=True,
        )
        self.wallet, _ = Wallet.objects.get_or_create(user=self.user)
        self.wallet.balance = Decimal("50.00")
        self.wallet.save(update_fields=["balance"])

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.other_client = APIClient()
        self.other_client.force_authenticate(user=self.other_user)

        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin_user)

    def _create_payload(self, **overrides):
        data = {
            "test": True,
            "display_name": "Elena",
            "email": "elena@elitecompanions.test",
            "password": "password123",
            "age": 24,
            "city": "Miami, FL",
            "bio": "Warm, articulate companion for fine dining and gallery evenings.",
            "hourly_rate": 550,
            "services": ["Dinner Dates", "Romantic Evenings"],
            "available_days": ["Fri", "Sat"],
            "availability": CompanionProfile.Availability.EVENINGS,
            "is_verified": True,
            "show_in_search": True,
            "tags": ["featured"],
        }
        data.update(overrides)
        return data

    def test_create_test_profile_shows_unverified_notice_and_can_toggle_visibility(self):
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(), format="json")
        self.assertEqual(res.status_code, 201, res.content)
        pid = res.data["id"]
        self.assertTrue(res.data["is_test"])
        self.assertTrue(res.data["is_test_profile"])
        self.assertEqual(res.data["subscription_status"], "test")
        self.assertIsNotNone(res.data["test_notice"])

        # Wallet was NOT charged for test mode
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("50.00"))

        # Public listing shows the profile, forces verified=False, and flags is_test_profile=True
        pub_list = APIClient().get("/api/escort/companions/")
        self.assertEqual(pub_list.status_code, 200)
        card = next(item for item in pub_list.data["results"] if item["id"] == pid)
        self.assertFalse(card["verified"])
        self.assertTrue(card["is_test_profile"])

        pub_detail = APIClient().get(f"/api/escort/companions/{pid}/")
        self.assertEqual(pub_detail.status_code, 200)
        self.assertFalse(pub_detail.data["verified"])
        self.assertTrue(pub_detail.data["is_test_profile"])
        self.assertIn("test mode", pub_detail.data["test_notice"].lower())

        # Owner toggles visibility OFF -> hidden from public list and detail
        upd = self.client.patch(f"/api/escort/manage/profiles/{pid}/", {"show_in_search": False}, format="json")
        self.assertEqual(upd.status_code, 200)
        self.assertFalse(upd.data["show_in_search"])

        pub_list_after = APIClient().get("/api/escort/companions/")
        self.assertFalse(any(item["id"] == pid for item in pub_list_after.data["results"]))
        self.assertEqual(APIClient().get(f"/api/escort/companions/{pid}/").status_code, 404)

    def test_upgrade_and_renew_debit_wallet_and_clear_test_notice(self):
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(), format="json")
        self.assertEqual(res.status_code, 201)
        pid = res.data["id"]

        up = self.client.post(f"/api/escort/manage/profiles/{pid}/upgrade/", {}, format="json")
        self.assertEqual(up.status_code, 200, up.content)
        self.assertTrue(up.data["is_live"])
        self.assertFalse(up.data["is_test_profile"])
        self.assertIsNone(up.data["test_notice"])

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("35.00"))

        pub_detail = APIClient().get(f"/api/escort/companions/{pid}/")
        self.assertEqual(pub_detail.status_code, 200)
        self.assertTrue(pub_detail.data["verified"])
        self.assertFalse(pub_detail.data["is_test_profile"])
        self.assertIsNone(pub_detail.data["test_notice"])

        renew = self.client.post(f"/api/escort/manage/profiles/{pid}/renew/", {}, format="json")
        self.assertEqual(renew.status_code, 200)
        self.assertGreaterEqual(renew.data["days_remaining"], 59)

    def test_create_live_fails_when_wallet_insufficient(self):
        self.wallet.balance = Decimal("2.00")
        self.wallet.save(update_fields=["balance"])
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(test=False), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("insufficient", res.data["error"].lower())

    def test_photos_reviews_and_visitor_chat_control(self):
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(test=False), format="json")
        self.assertEqual(res.status_code, 201)
        pid = res.data["id"]
        companion = CompanionProfile.objects.get(pk=pid)

        # Upload auto-approved photo
        photo_res = self.client.post(
            f"/api/escort/manage/profiles/{pid}/photos/",
            {"image": jpeg()},
            format="multipart",
        )
        self.assertEqual(photo_res.status_code, 201, photo_res.content)
        self.assertEqual(photo_res.data["status"], Photo.Status.APPROVED)

        # Create multiple custom reviews (author=None works without unique constraint clash)
        r1 = self.client.post(
            f"/api/escort/manage/profiles/{pid}/reviews/",
            {"author_name": "Marcus T.", "rating": 5, "comment": "Unforgettable evening and great conversation.", "verified": True, "days_ago": 7},
            format="json",
        )
        r2 = self.client.post(
            f"/api/escort/manage/profiles/{pid}/reviews/",
            {"author_name": "James R.", "rating": 5, "comment": "Punctual, elegant, and genuinely warm company.", "verified": True},
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(Review.objects.filter(companion=companion).count(), 2)
        aged = Review.objects.get(pk=r1.data["id"])
        self.assertLess(aged.created_at, timezone.now() - timedelta(days=6))

        # Visitor starts conversation on the escort site
        visitor = make_member(email="visitor@example.com", first_name="Liam")
        visitor_client = client_for(visitor)
        conv_res = visitor_client.post("/api/escort/conversations/", {"companion_id": pid}, format="json")
        self.assertEqual(conv_res.status_code, 201)
        conv_id = conv_res.data["id"]
        msg_res = visitor_client.post(f"/api/escort/conversations/{conv_id}/messages/", {"text": "Hi Elena, are you free Friday?"}, format="json")
        self.assertEqual(msg_res.status_code, 201)

        # SharpToolz owner sees unread count and replies from SharpToolz
        inbox = self.client.get(f"/api/escort/manage/profiles/{pid}/conversations/")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.data), 1)
        self.assertEqual(inbox.data[0]["unread_count"], 1)

        reply = self.client.post(
            f"/api/escort/manage/profiles/{pid}/conversations/{conv_id}/messages/",
            {"text": "Yes, I am free Friday evening!"},
            format="json",
        )
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(Message.objects.filter(conversation_id=conv_id).count(), 2)

        # Other user cannot touch this profile
        self.assertEqual(self.other_client.get(f"/api/escort/manage/profiles/{pid}/").status_code, 404)

    def test_token_login_logs_into_escort_member_session(self):
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(), format="json")
        self.assertEqual(res.status_code, 201)
        token = res.data["auth_token"]

        anon = APIClient()
        login_res = anon.post("/api/escort/auth/token-login/", {"token": token}, format="json")
        self.assertEqual(login_res.status_code, 200, login_res.content)
        self.assertEqual(login_res.data["email"], "elena@elitecompanions.test")

        me_res = anon.get("/api/escort/auth/me/")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.data["companion_id"], res.data["id"])

    def test_admin_controls_and_settings(self):
        res = self.client.post("/api/escort/manage/profiles/", self._create_payload(), format="json")
        self.assertEqual(res.status_code, 201)
        pid = res.data["id"]

        # Non-admin blocked
        self.assertEqual(self.client.get("/api/escort/admin/profiles/").status_code, 403)

        # Admin sets site URL and activates subscription without charging
        set_res = self.admin_client.patch(
            "/api/escort/admin/settings/",
            {"escort_site_url": "https://elitecompanions.sharptoolz.com"},
            format="json",
        )
        self.assertEqual(set_res.status_code, 200)
        self.assertEqual(set_res.data["escort_site_url"], "https://elitecompanions.sharptoolz.com")

        sub_res = self.admin_client.post(
            f"/api/escort/admin/profiles/{pid}/subscription/",
            {"action": "activate", "days": 30},
            format="json",
        )
        self.assertEqual(sub_res.status_code, 200)
        self.assertTrue(sub_res.data["is_live"])

    def test_subscription_and_visibility_state_machine(self):
        """Table-driven verification of Test / Active / Expired x Visibility states."""
        res = self.client.post(
            "/api/escort/manage/profiles/",
            self._create_payload(test=True, is_verified=True, show_in_search=True),
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        pid = res.data["id"]

        cases = [
            # (admin_action, show_in_search, expected_sub_status, expected_is_test_profile, expected_public_status, expected_verified)
            ("set_test", True, "test", True, 200, False),
            ("set_test", False, "test", True, 404, None),
            ("activate", True, "active", False, 200, True),
            ("activate", False, "active", False, 404, None),
            ("expire", True, "expired", True, 200, False),
            ("expire", False, "expired", True, 404, None),
            ("extend", True, "active", False, 200, True),
        ]
        for action, visible, exp_status, exp_is_test, exp_http, exp_verified in cases:
            with self.subTest(action=action, visible=visible):
                sub = self.admin_client.post(
                    f"/api/escort/admin/profiles/{pid}/subscription/",
                    {"action": action, "days": 30},
                    format="json",
                )
                self.assertEqual(sub.status_code, 200)
                vis = self.client.patch(
                    f"/api/escort/manage/profiles/{pid}/",
                    {"show_in_search": visible},
                    format="json",
                )
                self.assertEqual(vis.status_code, 200)
                self.assertEqual(vis.data["subscription_status"], exp_status)
                self.assertEqual(vis.data["is_test_profile"], exp_is_test)

                pub = APIClient().get(f"/api/escort/companions/{pid}/")
                self.assertEqual(pub.status_code, exp_http)
                if exp_http == 200:
                    self.assertEqual(pub.data["verified"], exp_verified)
                    self.assertEqual(pub.data["is_test_profile"], exp_is_test)
                    if exp_is_test:
                        self.assertIsNotNone(pub.data["test_notice"])
                    else:
                        self.assertIsNone(pub.data["test_notice"])

    def test_admin_showcase_create_filter_and_not_available(self):
        call_command("seed_escort_showcase")
        # Showcase profiles are visible to admin even with owner=None
        showcase_list = self.admin_client.get("/api/escort/admin/profiles/?status=showcase")
        self.assertEqual(showcase_list.status_code, 200)
        self.assertGreaterEqual(showcase_list.data["count"], 9)
        self.assertIsNone(showcase_list.data["results"][0]["owner"])

        # Admin can create a new showcase profile without wallet debit, defaulting to not_available
        payload = self._create_payload(
            display_name="Aria",
            email="aria.showcase@escort.sharptoolz.com",
            availability="not_available",
            is_available_now=True,
            is_verified=True,
        )
        created = self.admin_client.post("/api/escort/admin/profiles/", payload, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertIsNone(created.data["owner"])
        self.assertTrue(created.data["is_live"])
        self.assertEqual(created.data["availability"], "not_available")
        self.assertFalse(created.data["is_available_now"])

        # Public card + chat OtherParty expose availability_code='not_available'
        pub_detail = APIClient().get(f"/api/escort/companions/{created.data['id']}/")
        self.assertEqual(pub_detail.status_code, 200)
        self.assertEqual(pub_detail.data["availability_code"], "not_available")

        visitor = make_member(email="aria_visitor@example.com", first_name="Mark")
        conv_res = client_for(visitor).post(
            "/api/escort/conversations/",
            {"companion_id": created.data["id"]},
            format="json",
        )
        self.assertEqual(conv_res.status_code, 201)
        self.assertEqual(conv_res.data["other"]["availability_code"], "not_available")
