from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.serializers import RegisterSerializer
from wallet.models import PromoCode, PromoCodeRedemption, Wallet
from wallet.promo_codes import PromoCodeError, redeem_promo_code

User = get_user_model()


def signup(data, ip="10.0.0.1"):
    request = RequestFactory().post("/api/auth/register/", REMOTE_ADDR=ip)
    payload = {"username": "newbie", "email": "newbie@t.com", "password": "secret-123", **data}
    serializer = RegisterSerializer(data=payload, context={"request": request})
    return serializer


class PromoCodeModelTests(TestCase):
    def test_code_is_saved_uppercase_with_default_five_dollars(self):
        promo = PromoCode.objects.create(code="  welcome5 ")
        self.assertEqual(promo.code, "WELCOME5")
        self.assertEqual(promo.amount, Decimal("5.00"))

    def test_unavailable_reasons(self):
        now = timezone.now()
        self.assertIsNone(PromoCode(code="A", is_active=True).unavailable_reason(now))
        self.assertIn("no longer active", PromoCode(code="A", is_active=False).unavailable_reason(now))
        self.assertIn("expired", PromoCode(code="A", expires_at=now - timedelta(seconds=1)).unavailable_reason(now))
        self.assertIn("usage limit", PromoCode(code="A", max_uses=2, times_used=2).unavailable_reason(now))
        self.assertIsNone(PromoCode(code="A", max_uses=2, times_used=1).unavailable_reason(now))


class RedeemPromoCodeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", email="u1@t.com", password="x")
        self.promo = PromoCode.objects.create(code="WELCOME", amount=Decimal("5.00"), max_uses=1)

    def test_redeem_credits_bonus_balance_and_counts_use(self):
        redemption = redeem_promo_code(user=self.user, code="welcome", ip_address="1.2.3.4")
        wallet = Wallet.objects.get(user=self.user)
        self.promo.refresh_from_db()
        self.assertEqual(wallet.bonus_balance, Decimal("5.00"))
        self.assertEqual(wallet.balance, Decimal("0.00"))
        self.assertEqual(self.promo.times_used, 1)
        self.assertEqual(redemption.bonus.amount_granted, Decimal("5.00"))
        self.assertEqual(redemption.ip_address, "1.2.3.4")

    def test_usage_limit_blocks_next_user(self):
        redeem_promo_code(user=self.user, code="WELCOME")
        other = User.objects.create_user(username="u2", email="u2@t.com", password="x")
        with self.assertRaisesMessage(PromoCodeError, "usage limit"):
            redeem_promo_code(user=other, code="WELCOME")

    def test_one_code_per_user(self):
        PromoCode.objects.create(code="SECOND")
        redeem_promo_code(user=self.user, code="WELCOME")
        with self.assertRaisesMessage(PromoCodeError, "already used"):
            redeem_promo_code(user=self.user, code="SECOND")


class SignupWithPromoCodeTests(TestCase):
    def test_signup_with_valid_code_gets_bonus(self):
        PromoCode.objects.create(code="WELCOME", amount=Decimal("7.50"))
        serializer = signup({"promo_code": "welcome"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()
        self.assertEqual(Wallet.objects.get(user=user).bonus_balance, Decimal("7.50"))
        self.assertTrue(PromoCodeRedemption.objects.filter(user=user).exists())

    def test_signup_without_code_still_works(self):
        serializer = signup({"promo_code": ""})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()
        self.assertEqual(Wallet.objects.get(user=user).bonus_balance, Decimal("0.00"))

    def test_signup_with_unknown_or_inactive_code_is_rejected(self):
        PromoCode.objects.create(code="OFF", is_active=False)
        for code in ["NOPE", "OFF"]:
            serializer = signup({"promo_code": code})
            self.assertFalse(serializer.is_valid())
            self.assertIn("promo_code", serializer.errors)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_code_used_up_between_check_and_save_rolls_back_account(self):
        promo = PromoCode.objects.create(code="LAST", max_uses=1)
        serializer = signup({"promo_code": "LAST"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        PromoCode.objects.filter(pk=promo.pk).update(times_used=1)
        from rest_framework.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            serializer.save()
        self.assertFalse(User.objects.filter(username="newbie").exists())


class AdminPromoCodeApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="boss", email="b@t.com", password="x", is_staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.url = "/api/admin/promo-codes/"

    def test_non_admin_is_forbidden(self):
        regular = User.objects.create_user(username="joe", email="j@t.com", password="x")
        client = APIClient()
        client.force_authenticate(regular)
        self.assertEqual(client.get(self.url).status_code, 403)

    def test_create_defaults_to_five_dollars_and_rejects_duplicates(self):
        res = self.client.post(self.url, {"code": "launch"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["code"], "LAUNCH")
        self.assertEqual(Decimal(res.data["amount"]), Decimal("5.00"))
        dup = self.client.post(self.url, {"code": "LAUNCH"}, format="json")
        self.assertEqual(dup.status_code, 400)

    def test_rejects_bad_amount_and_code(self):
        self.assertEqual(self.client.post(self.url, {"code": "OK1", "amount": "0"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.url, {"code": "has space"}, format="json").status_code, 400)

    def test_update_list_redemptions_and_delete_rules(self):
        promo = PromoCode.objects.create(code="EDIT")
        res = self.client.patch(f"{self.url}{promo.id}/", {"amount": "10.00", "is_active": False}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        promo.refresh_from_db()
        self.assertEqual(promo.amount, Decimal("10.00"))
        self.assertFalse(promo.is_active)

        promo.is_active = True
        promo.save()
        user = User.objects.create_user(username="u9", email="u9@t.com", password="x")
        redeem_promo_code(user=user, code="EDIT")
        res = self.client.get(f"{self.url}{promo.id}/redemptions/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["results"][0]["user"]["username"], "u9")

        self.assertEqual(self.client.delete(f"{self.url}{promo.id}/").status_code, 400)
        unused = PromoCode.objects.create(code="UNUSED")
        self.assertEqual(self.client.delete(f"{self.url}{unused.id}/").status_code, 204)

    def test_stats(self):
        PromoCode.objects.create(code="LIVE1", amount=Decimal("5.00"))
        PromoCode.objects.create(code="OFF1", is_active=False)
        PromoCode.objects.create(code="FULL1", max_uses=1, times_used=1)
        PromoCode.objects.create(code="OLD1", expires_at=timezone.now() - timedelta(days=1))
        user = User.objects.create_user(username="s1", email="s1@t.com", password="x")
        redeem_promo_code(user=user, code="LIVE1")
        res = self.client.get(f"{self.url}stats/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["total_codes"], 4)
        self.assertEqual(res.data["live_codes"], 1)
        self.assertEqual(res.data["total_signups"], 1)
        self.assertEqual(res.data["signups_last_7_days"], 1)
        self.assertEqual(Decimal(res.data["total_bonus_given"]), Decimal("5.00"))
        self.assertEqual(Decimal(res.data["bonus_still_unspent"]), Decimal("5.00"))


class PromoCodeStateGridTests(TestCase):
    """Every promo code state x every action that reads or changes it."""

    STATES = {
        "live": dict(is_active=True),
        "live_with_room": dict(is_active=True, max_uses=2, times_used=1),
        "off": dict(is_active=False),
        "expired": dict(is_active=True, expires_at_days=-1),
        "future_expiry": dict(is_active=True, expires_at_days=3),
        "used_up": dict(is_active=True, max_uses=1, times_used=1),
    }
    # state -> (signup allowed?, counted as live in stats?)
    EXPECTED = {
        "live": (True, True),
        "live_with_room": (True, True),
        "off": (False, False),
        "expired": (False, False),
        "future_expiry": (True, True),
        "used_up": (False, False),
    }

    def make(self, state):
        cfg = dict(self.STATES[state])
        days = cfg.pop("expires_at_days", None)
        if days is not None:
            cfg["expires_at"] = timezone.now() + timedelta(days=days)
        return PromoCode.objects.create(code=f"GRID-{state}".upper(), **cfg)

    def test_signup_and_stats_per_state(self):
        admin = User.objects.create_user(username="gridadmin", email="ga@t.com", password="x", is_staff=True)
        client = APIClient()
        client.force_authenticate(admin)
        for state, (signup_ok, counted_live) in self.EXPECTED.items():
            with self.subTest(state=state):
                PromoCode.objects.all().delete()
                promo = self.make(state)
                before = promo.times_used
                serializer = signup({"promo_code": promo.code, "username": f"u_{state}", "email": f"{state}@t.com"})
                self.assertEqual(serializer.is_valid(), signup_ok, serializer.errors)
                if signup_ok:
                    user = serializer.save()
                    promo.refresh_from_db()
                    self.assertEqual(promo.times_used, before + 1)
                    self.assertEqual(Wallet.objects.get(user=user).bonus_balance, promo.amount)
                    PromoCodeRedemption.objects.filter(promo_code=promo).delete()
                    PromoCode.objects.filter(pk=promo.pk).update(times_used=before)
                else:
                    self.assertFalse(User.objects.filter(username=f"u_{state}").exists())
                stats = client.get("/api/admin/promo-codes/stats/").data
                self.assertEqual(stats["live_codes"], 1 if counted_live else 0)

    def test_delete_per_state_only_when_unused(self):
        admin = User.objects.create_user(username="gridadmin2", email="ga2@t.com", password="x", is_staff=True)
        client = APIClient()
        client.force_authenticate(admin)
        for state in self.STATES:
            for used in (False, True):
                with self.subTest(state=state, used=used):
                    PromoCodeRedemption.objects.all().delete()
                    PromoCode.objects.all().delete()
                    promo = self.make(state)
                    if used:
                        user = User.objects.create_user(username=f"d_{state}", email=f"d_{state}@t.com", password="x")
                        PromoCodeRedemption.objects.create(promo_code=promo, user=user, amount=promo.amount)
                    res = client.delete(f"/api/admin/promo-codes/{promo.id}/")
                    self.assertEqual(res.status_code, 400 if used else 204)
                    self.assertEqual(PromoCode.objects.filter(pk=promo.pk).exists(), used)
                    User.objects.filter(username=f"d_{state}").delete()
