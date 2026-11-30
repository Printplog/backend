from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import Client, override_settings
from django.urls import reverse

from escort.models import AuditLog, CompanionProfile, Photo, VerificationRequest
from escort.services import moderation

from .factories import EscortTestCase, client_for, make_companion
from .helpers_media import TempMediaMixin


def make_staff(username="mod", **extra):
    return get_user_model().objects.create_user(
        username=username, email=f"{username}@example.com", password="Mod-pass-2026", is_staff=True, is_superuser=True, **extra
    )


class ModerationServiceTests(TempMediaMixin, EscortTestCase):
    def setUp(self):
        super().setUp()
        self.staff = make_staff()
        self.companion = make_companion(status=CompanionProfile.Status.PENDING)
        Photo.objects.create(companion=self.companion, external_url="https://example.com/p.jpg", status=Photo.Status.PENDING)
        self.verification = VerificationRequest.objects.create(
            companion=self.companion, confirmed_adult=True, confirmed_own_photos=True, accepted_terms=True
        )
        self.verification.id_document.save("id.pdf", ContentFile(b"%PDF-1.4 test"), save=False)
        self.verification.selfie.save("selfie.jpg", ContentFile(b"jpegbytes"), save=False)
        self.verification.save()

    def test_approve_requires_id_check_first(self):
        with self.assertRaises(moderation.ModerationError):
            moderation.approve_companion(self.companion, self.staff)

    def test_verification_decision_deletes_files(self):
        storage = self.verification.id_document.storage
        id_name, selfie_name = self.verification.id_document.name, self.verification.selfie.name
        self.assertTrue(storage.exists(id_name))
        moderation.decide_verification(self.verification, self.staff, approved=True)
        self.verification.refresh_from_db()
        self.assertEqual(self.verification.status, "approved")
        self.assertFalse(self.verification.id_document)
        self.assertFalse(storage.exists(id_name))
        self.assertFalse(storage.exists(selfie_name))
        self.assertTrue(AuditLog.objects.filter(action="verification_approved", actor=self.staff).exists())

    def test_full_approval_publishes(self):
        moderation.decide_verification(self.verification, self.staff, approved=True)
        moderation.approve_companion(self.companion, self.staff)
        self.companion.refresh_from_db()
        self.assertEqual(self.companion.status, "approved")
        self.assertTrue(self.companion.is_verified)
        self.assertFalse(self.companion.photos.filter(status="pending").exists())
        self.assertEqual(client_for().get(reverse("escort:companion-detail", args=[self.companion.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="companion_approved").exists())

    def test_reject_needs_reason(self):
        with self.assertRaises(moderation.ModerationError):
            moderation.reject_companion(self.companion, self.staff, "  ")
        moderation.reject_companion(self.companion, self.staff, "Photos are blurry.")
        self.companion.refresh_from_db()
        self.assertEqual(self.companion.status, "rejected")
        self.assertEqual(self.companion.rejection_reason, "Photos are blurry.")

    def test_suspend_hides_from_browse(self):
        moderation.decide_verification(self.verification, self.staff, approved=True)
        moderation.approve_companion(self.companion, self.staff)
        moderation.suspend_companion(self.companion, self.staff)
        res = client_for().get(reverse("escort:companion-list"))
        self.assertEqual(res.data["count"], 0)


# The project uses a manifest static storage; admin templates need plain static files in tests.
@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class AdminTests(TempMediaMixin, EscortTestCase):
    def setUp(self):
        super().setUp()
        self.staff = make_staff()
        self.companion = make_companion(status=CompanionProfile.Status.PENDING)
        self.verification = VerificationRequest.objects.create(companion=self.companion)
        self.verification.id_document.save("id.pdf", ContentFile(b"%PDF-1.4 secret"), save=True)
        self.file_url = reverse("admin:escort_verificationrequest_file", args=[self.verification.pk, "id_document"])

    def test_file_view_staff_only(self):
        anonymous = Client()
        self.assertEqual(anonymous.get(self.file_url).status_code, 302)  # sent to admin login
        regular = get_user_model().objects.create_user(username="joe", email="joe@example.com", password="Joe-pass-2026")
        client = Client()
        client.force_login(regular)
        self.assertEqual(client.get(self.file_url).status_code, 302)
        client.force_login(self.staff)
        res = client.get(self.file_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(b"".join(res.streaming_content), b"%PDF-1.4 secret")
        self.assertIn("no-store", res["Cache-Control"])

    def test_member_session_cannot_open_admin_file(self):
        client = client_for(self.companion.member)
        self.assertEqual(client.get(self.file_url).status_code, 302)

    def test_admin_reject_action_with_reason(self):
        client = Client()
        client.force_login(self.staff)
        changelist = reverse("admin:escort_companionprofile_changelist")
        res = client.post(changelist, {"action": "reject", "_selected_action": [self.companion.pk]})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Reject with this reason")
        client.post(
            changelist,
            {"action": "reject", "_selected_action": [self.companion.pk], "confirm": "yes", "reason": "Please add clearer photos."},
        )
        self.companion.refresh_from_db()
        self.assertEqual(self.companion.status, "rejected")
        self.assertEqual(self.companion.rejection_reason, "Please add clearer photos.")

    def test_admin_pages_load(self):
        client = Client()
        client.force_login(self.staff)
        for name in ("companionprofile", "photo", "verificationrequest", "review"):
            self.assertEqual(client.get(reverse(f"admin:escort_{name}_changelist")).status_code, 200, name)
        self.assertEqual(client.get(reverse("admin:escort_verificationrequest_change", args=[self.verification.pk])).status_code, 200)
