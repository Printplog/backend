import io
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from escort.models import CompanionProfile, Conversation, Member, Message, Photo, VerificationRequest

from .factories import EscortTestCase, client_for, make_companion, make_member
from .helpers_media import TempMediaMixin, jpeg, pdf


def url(name: str, *args) -> str:
    return reverse(f"escort:{name}", args=args)


DRAFT = {
    "display_name": "Nina",
    "age": 25,
    "city": "Austin, TX",
    "bio": "I love live music, long dinners and discovering new places around the city with good company.",
    "hourly_rate": 450,
    "services": ["Dinner Dates", "Concerts & Shows"],
    "available_days": ["Fri", "Sat"],
}


class ApplicationTests(TempMediaMixin, EscortTestCase):
    def setUp(self):
        super().setUp()
        self.member = make_member()
        self.client = client_for(self.member)

    def test_get_without_profile(self):
        self.assertEqual(self.client.get(url("companion-application")).data, {"status": "none"})

    def test_anonymous_blocked(self):
        self.assertEqual(client_for().get(url("companion-application")).status_code, 401)

    def test_put_creates_draft_and_sets_role(self):
        res = self.client.put(url("companion-application"), {"display_name": "Nina", "age": 25}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "draft")
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, Member.Role.COMPANION)

    def test_put_validates_fields(self):
        res = self.client.put(url("companion-application"), {"age": 17, "services": ["Something odd"], "hourly_rate": 10}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.data), {"age", "services", "hourly_rate"})

    def test_cannot_set_status_through_application(self):
        self.client.put(url("companion-application"), {**DRAFT, "status": "approved"}, format="json")
        self.assertEqual(CompanionProfile.objects.get(member=self.member).status, "draft")

    def _complete(self):
        self.client.put(url("companion-application"), DRAFT, format="json")
        for i in range(3):
            self.assertEqual(self.client.post(url("companion-photos"), {"image": jpeg(f"p{i}.jpg")}, format="multipart").status_code, 201)
        res = self.client.post(
            url("companion-verification"),
            {"id_document": pdf(), "selfie": jpeg("selfie.jpg"), "confirmed_adult": True, "confirmed_own_photos": True, "accepted_terms": True},
            format="multipart",
        )
        self.assertEqual(res.status_code, 200, res.data)
        return res

    def test_submit_errors_then_success(self):
        self.client.put(url("companion-application"), {"display_name": "Nina"}, format="json")
        res = self.client.post(url("companion-application-submit"))
        self.assertEqual(res.status_code, 400)
        for key in ("age", "city", "bio", "hourly_rate", "services", "available_days", "photos", "verification"):
            self.assertIn(key, res.data)
        self._complete()
        res = self.client.post(url("companion-application-submit"))
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "pending")
        self.assertIsNotNone(res.data["submitted_at"])
        # Locked while under review.
        self.assertEqual(self.client.put(url("companion-application"), {"city": "Dallas"}, format="json").status_code, 400)

    def test_verification_never_exposes_files(self):
        res = self._complete()
        self.assertEqual(
            set(res.data), {"status", "has_id_document", "has_selfie", "confirmed_adult", "confirmed_own_photos", "accepted_terms"}
        )
        self.assertTrue(res.data["has_id_document"])
        body = str(self.client.get(url("companion-application")).data)
        self.assertNotIn("verification/", body)
        self.assertNotIn(".pdf", body)

    def test_verification_rejects_fake_pdf(self):
        self.client.put(url("companion-application"), DRAFT, format="json")
        fake = SimpleUploadedFile("id.pdf", b"not a pdf", content_type="application/pdf")
        res = self.client.post(url("companion-verification"), {"id_document": fake}, format="multipart")
        self.assertEqual(res.status_code, 400)


class PhotoTests(TempMediaMixin, EscortTestCase):
    def setUp(self):
        super().setUp()
        self.companion = make_companion(status=CompanionProfile.Status.DRAFT)
        self.companion.photos.all().delete()
        self.client = client_for(self.companion.member)

    def upload(self, file):
        return self.client.post(url("companion-photos"), {"image": file}, format="multipart")

    def test_non_companion_forbidden(self):
        self.assertEqual(client_for(make_member(email="x@x.com")).get(url("companion-photos")).status_code, 403)

    def test_bad_type(self):
        res = self.upload(SimpleUploadedFile("a.gif", b"GIF89a....", content_type="image/gif"))
        self.assertEqual(res.status_code, 400)
        res = self.upload(SimpleUploadedFile("a.jpg", b"definitely not jpeg", content_type="image/jpeg"))
        self.assertEqual(res.status_code, 400)

    def test_oversize(self):
        with mock.patch("escort.conf.MAX_UPLOAD_BYTES", 100):
            res = self.upload(jpeg(size=(400, 400)))
        self.assertEqual(res.status_code, 400)
        self.assertIn("too large", str(res.data))

    def test_too_many(self):
        for i in range(6):
            Photo.objects.create(companion=self.companion, external_url=f"https://example.com/{i}.jpg", order=i)
        self.assertEqual(self.upload(jpeg()).status_code, 400)

    def test_exif_stripped_and_pending(self):
        res = self.upload(jpeg(with_gps=True, size=(2400, 1200)))
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "pending")
        self.assertTrue(res.data["is_main"])
        photo = Photo.objects.get(pk=res.data["id"])
        with photo.image.open("rb") as fh:
            saved = Image.open(io.BytesIO(fh.read()))
            self.assertEqual(len(saved.getexif()), 0)
            self.assertEqual(max(saved.size), 1600)

    def test_order_main_reorder_delete(self):
        ids = [self.upload(jpeg(f"{i}.jpg")).data["id"] for i in range(3)]
        res = self.client.post(url("companion-photo-make-main", ids[2]))
        self.assertEqual([p["id"] for p in res.data], [ids[2], ids[0], ids[1]])
        res = self.client.post(url("companion-photos-reorder"), {"ids": [ids[1], ids[0], ids[2]]}, format="json")
        self.assertEqual([p["id"] for p in res.data], [ids[1], ids[0], ids[2]])
        self.assertEqual(self.client.post(url("companion-photos-reorder"), {"ids": [ids[0]]}, format="json").status_code, 400)
        self.assertEqual(self.client.delete(url("companion-photo-detail", ids[1])).status_code, 204)
        orders = list(self.companion.photos.order_by("order").values_list("order", flat=True))
        self.assertEqual(orders, [0, 1])

    def test_cannot_touch_someone_elses_photo(self):
        other = make_companion(email="o@x.com", name="Other")
        theirs = other.photos.first()
        self.assertEqual(self.client.delete(url("companion-photo-detail", theirs.pk)).status_code, 404)
        self.assertEqual(self.client.post(url("companion-photo-make-main", theirs.pk)).status_code, 404)
        self.assertTrue(Photo.objects.filter(pk=theirs.pk).exists())


class ProfileStatsTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.companion = make_companion()
        self.client = client_for(self.companion.member)

    def test_patch_cannot_change_protected_fields(self):
        res = self.client.patch(
            url("companion-profile"),
            {"hourly_rate": 600, "status": "suspended", "is_verified": False, "tags": ["featured"], "profile_views": 999},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.companion.refresh_from_db()
        self.assertEqual(self.companion.hourly_rate, 600)
        self.assertEqual(self.companion.status, "approved")
        self.assertTrue(self.companion.is_verified)
        self.assertEqual(self.companion.tags, [])
        self.assertEqual(self.companion.profile_views, 0)

    def test_patch_validation(self):
        res = self.client.patch(url("companion-profile"), {"hourly_rate": 9999, "bio": "too short"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.data), {"hourly_rate", "bio"})

    def test_availability(self):
        res = self.client.post(url("companion-availability"), {"is_available_now": True}, format="json")
        self.assertEqual(res.data, {"is_available_now": True})
        self.companion.refresh_from_db()
        self.assertTrue(self.companion.is_available_now)

    def test_stats(self):
        fan = make_member(email="fan@x.com")
        conversation = Conversation.objects.create(member=fan, companion=self.companion)
        Message.objects.create(conversation=conversation, sender=fan, text="Hello!")
        Message.objects.create(conversation=conversation, sender=self.companion.member, text="Hi!")
        self.companion.favourited_by.create(member=fan)
        data = self.client.get(url("companion-stats")).data
        self.assertEqual(data["favourites"], 1)
        self.assertEqual(data["conversations"], 1)
        self.assertEqual(data["unread_messages"], 1)

    def test_profile_requires_companion(self):
        self.assertEqual(client_for(make_member(email="m@x.com")).get(url("companion-profile")).status_code, 403)


class VerificationLockTests(TempMediaMixin, EscortTestCase):
    def test_cannot_reupload_after_approval(self):
        companion = make_companion()
        VerificationRequest.objects.create(companion=companion, status=VerificationRequest.Status.APPROVED)
        res = client_for(companion.member).post(url("companion-verification"), {"selfie": jpeg()}, format="multipart")
        self.assertEqual(res.status_code, 400)
