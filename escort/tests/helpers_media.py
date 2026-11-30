"""Temp storage + in-memory image/PDF builders for upload tests."""

import io
import shutil
import tempfile
from contextlib import ExitStack
from unittest import mock

from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from escort.models import VerificationRequest


class TempMediaMixin:
    """Points public media and the private verification storage at temp folders."""

    def setUp(self):
        super().setUp()
        self._media_dir = tempfile.mkdtemp()
        self._private_dir = tempfile.mkdtemp()
        self._stack = ExitStack()
        self._stack.enter_context(override_settings(MEDIA_ROOT=self._media_dir))
        private = FileSystemStorage(location=self._private_dir)
        for name in ("id_document", "selfie"):
            self._stack.enter_context(mock.patch.object(VerificationRequest._meta.get_field(name), "storage", private))

    def tearDown(self):
        self._stack.close()
        shutil.rmtree(self._media_dir, ignore_errors=True)
        shutil.rmtree(self._private_dir, ignore_errors=True)
        super().tearDown()


def jpeg(name: str = "photo.jpg", size=(64, 48), with_gps: bool = False) -> SimpleUploadedFile:
    image = Image.new("RGB", size, (200, 80, 120))
    buf = io.BytesIO()
    if with_gps:
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # Make
        exif[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0)}  # GPS info
        image.save(buf, format="JPEG", exif=exif)
    else:
        image.save(buf, format="JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def pdf(name: str = "id.pdf") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", content_type="application/pdf")
