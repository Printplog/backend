from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from escort.models import Member, MemberSession, MemberSettings
from escort.services.auth import email_verification_token, uid_for

from .factories import PASSWORD, EscortTestCase, client_for, make_member


def url(name: str) -> str:
    return reverse(f"escort:{name}")


class SignupLoginTests(EscortTestCase):
    def test_signup_creates_member_settings_session_and_email(self):
        client = client_for()
        with self.captureOnCommitCallbacks(execute=True):
            res = client.post(
                url("auth-signup"),
                {"first_name": "Daniel", "email": "Dan@Example.com", "password": PASSWORD, "confirmed_adult": True},
            )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["email"], "dan@example.com")
        member = Member.objects.get(email="dan@example.com")
        self.assertTrue(MemberSettings.objects.filter(member=member).exists())
        self.assertNotEqual(member.password, PASSWORD)  # hashed, never plain text
        self.assertIn("ec_session", res.cookies)
        self.assertTrue(res.cookies["ec_session"]["httponly"])
        self.assertEqual(client.get(url("auth-me")).status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_signup_is_not_a_sharptoolz_account(self):
        client_for().post(
            url("auth-signup"),
            {"first_name": "Daniel", "email": "dan@example.com", "password": PASSWORD, "confirmed_adult": True},
        )
        self.assertFalse(get_user_model().objects.filter(email="dan@example.com").exists())

    def test_signup_validation(self):
        res = client_for().post(
            url("auth-signup"), {"first_name": "D", "email": "x@example.com", "password": "123", "confirmed_adult": False}
        )
        self.assertEqual(res.status_code, 400)
        for field in ("confirmed_adult", "first_name"):
            self.assertIn(field, res.data)

    def test_duplicate_email_rejected(self):
        make_member(email="taken@example.com")
        res = client_for().post(
            url("auth-signup"),
            {"first_name": "Dan", "email": "taken@example.com", "password": PASSWORD, "confirmed_adult": True},
        )
        self.assertEqual(res.status_code, 400)

    def test_login_wrong_password_is_generic_401(self):
        make_member()
        res = client_for().post(url("auth-login"), {"email": "member@example.com", "password": "nope-nope"})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(str(res.data["detail"]), "Email or password is incorrect.")

    def test_suspended_member_cannot_login(self):
        make_member(is_active=False)
        res = client_for().post(url("auth-login"), {"email": "member@example.com", "password": PASSWORD})
        self.assertEqual(res.status_code, 401)

    def test_login_logout(self):
        make_member()
        client = client_for()
        res = client.post(url("auth-login"), {"email": "MEMBER@example.com", "password": PASSWORD})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(MemberSession.objects.count(), 1)
        self.assertEqual(client.post(url("auth-logout")).status_code, 204)
        self.assertEqual(MemberSession.objects.count(), 0)
        self.assertEqual(client.get(url("auth-me")).status_code, 401)

    def test_login_requires_csrf(self):
        make_member()
        res = client_for(enforce_csrf=True).post(url("auth-login"), {"email": "member@example.com", "password": PASSWORD})
        self.assertEqual(res.status_code, 403)

    def test_login_with_csrf_token(self):
        make_member()
        client = client_for(enforce_csrf=True)
        client.get(url("auth-csrf"))
        token = client.cookies["csrftoken"].value
        res = client.post(url("auth-login"), {"email": "member@example.com", "password": PASSWORD}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200)

    def test_logged_in_unsafe_request_requires_csrf(self):
        member = make_member()
        res = client_for(member, enforce_csrf=True).patch(url("auth-me"), {"first_name": "Danny"})
        self.assertEqual(res.status_code, 403)

    def test_expired_or_bogus_cookie_is_anonymous(self):
        client = client_for()
        client.cookies["ec_session"] = "not-a-real-token"
        self.assertEqual(client.get(url("auth-me")).status_code, 401)

    def test_sharptoolz_auth_does_not_open_dating_site(self):
        staff = get_user_model().objects.create_user(username="staff1", email="staff@example.com", password=PASSWORD)
        client = client_for()
        client.force_authenticate(user=None)
        client.force_login(staff)
        self.assertEqual(client.get(url("auth-me")).status_code, 401)


class AccountTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.member = make_member()
        self.client = client_for(self.member)

    def test_update_name_and_email(self):
        self.member.email_verified = True
        self.member.save()
        res = self.client.patch(url("auth-me"), {"first_name": "Danny", "email": "new@example.com"})
        self.assertEqual(res.status_code, 200, res.data)
        self.member.refresh_from_db()
        self.assertEqual(self.member.first_name, "Danny")
        self.assertFalse(self.member.email_verified)

    def test_cannot_change_role_or_verified(self):
        self.client.patch(url("auth-me"), {"role": "companion", "email_verified": True})
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, Member.Role.MEMBER)
        self.assertFalse(self.member.email_verified)

    def test_change_password_keeps_this_session_only(self):
        other = client_for(self.member)
        res = self.client.post(
            url("auth-password-change"), {"current_password": PASSWORD, "new_password": "Brand-new-pass-77"}
        )
        self.assertEqual(res.status_code, 204, getattr(res, "data", None))
        self.assertEqual(self.client.get(url("auth-me")).status_code, 200)
        self.assertEqual(other.get(url("auth-me")).status_code, 401)

    def test_change_password_wrong_current(self):
        res = self.client.post(url("auth-password-change"), {"current_password": "wrong", "new_password": "Brand-new-pass-77"})
        self.assertEqual(res.status_code, 400)

    def test_sessions_and_logout_others(self):
        other = client_for(self.member)
        sessions = self.client.get(url("auth-sessions")).data
        self.assertEqual(len(sessions), 2)
        self.assertEqual(sum(1 for s in sessions if s["current"]), 1)
        self.assertEqual(self.client.post(url("auth-logout-others")).status_code, 204)
        self.assertEqual(self.client.get(url("auth-me")).status_code, 200)
        self.assertEqual(other.get(url("auth-me")).status_code, 401)

    def test_delete_account(self):
        self.assertEqual(self.client.delete(url("auth-me"), {"confirm": "nope"}).status_code, 400)
        self.assertEqual(self.client.delete(url("auth-me"), {"confirm": "DELETE"}).status_code, 204)
        self.assertFalse(Member.objects.filter(pk=self.member.pk).exists())


class PasswordResetTests(EscortTestCase):
    def test_full_reset_flow_single_use_and_logs_out(self):
        member = make_member()
        logged_in = client_for(member)
        self.assertEqual(client_for().post(url("auth-password-forgot"), {"email": "member@example.com"}).status_code, 200)
        link = next(line for line in mail.outbox[0].body.splitlines() if "reset-password" in line)
        query = dict(part.split("=", 1) for part in link.split("?", 1)[1].split("&"))
        res = client_for().post(
            url("auth-password-reset"), {"uid": query["uid"], "token": query["token"], "password": "Fresh-start-2027"}
        )
        self.assertEqual(res.status_code, 204, getattr(res, "data", None))
        again = client_for().post(
            url("auth-password-reset"), {"uid": query["uid"], "token": query["token"], "password": "Another-one-2028"}
        )
        self.assertEqual(again.status_code, 400)
        self.assertEqual(logged_in.get(url("auth-me")).status_code, 401)
        ok = client_for().post(url("auth-login"), {"email": "member@example.com", "password": "Fresh-start-2027"})
        self.assertEqual(ok.status_code, 200)

    def test_unknown_email_same_answer_no_mail(self):
        res = client_for().post(url("auth-password-forgot"), {"email": "ghost@example.com"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_verify_email(self):
        member = make_member()
        res = client_for().post(
            url("auth-verify-email"), {"uid": uid_for(member), "token": email_verification_token.make_token(member)}
        )
        self.assertEqual(res.status_code, 200)
        member.refresh_from_db()
        self.assertTrue(member.email_verified)
