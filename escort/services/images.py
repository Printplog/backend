"""Pillow helpers for uploads: validate, strip metadata, resize, re-encode."""

import io
import uuid

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from escort import conf

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_SIDE = 1600
JPEG_QUALITY = 85


def max_upload_bytes() -> int:
    return conf.MAX_UPLOAD_BYTES


def _check_size(upload: UploadedFile, field: str) -> None:
    if upload.size > max_upload_bytes():
        limit_mb = max_upload_bytes() // (1024 * 1024) or 1
        raise ValidationError({field: f"That file is too large. The limit is {limit_mb} MB."})


def _open_verified(upload: UploadedFile, field: str) -> Image.Image:
    """Open an image only if Pillow can fully verify it and it is an allowed format."""
    try:
        upload.seek(0)
        probe = Image.open(upload)
        probe.verify()
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError({field: "That file is not a valid image."}) from exc
    if image.format not in IMAGE_FORMATS:
        raise ValidationError({field: "Use a JPEG, PNG or WebP image."})
    return image


def process_photo(upload: UploadedFile, field: str = "image") -> ContentFile:
    """
    Validate an uploaded photo and return a clean JPEG.

    Re-encoding drops all EXIF/metadata (it can hold the GPS location of
    someone's home), and the result is resized so the longest side is 1600px.
    """
    if getattr(upload, "content_type", None) not in IMAGE_TYPES:
        raise ValidationError({field: "Use a JPEG, PNG or WebP image."})
    _check_size(upload, field)
    image = _open_verified(upload, field)
    image = ImageOps.exif_transpose(image)  # keep the visible orientation before metadata is dropped
    if image.mode not in ("RGB", "L"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    elif image.mode == "L":
        image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)  # no exif= argument: metadata is gone
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def process_document(upload: UploadedFile, field: str, *, allow_pdf: bool) -> ContentFile:
    """Validate an ID document / selfie. Images are re-encoded (metadata stripped); PDFs are checked by signature."""
    _check_size(upload, field)
    content_type = getattr(upload, "content_type", "")
    if allow_pdf and content_type == "application/pdf":
        upload.seek(0)
        head = upload.read(5)
        if head != b"%PDF-":
            raise ValidationError({field: "That file is not a valid PDF."})
        upload.seek(0)
        return ContentFile(upload.read(), name=f"{uuid.uuid4().hex}.pdf")
    if content_type not in IMAGE_TYPES:
        allowed = "a JPEG, PNG, WebP image or a PDF" if allow_pdf else "a JPEG, PNG or WebP image"
        raise ValidationError({field: f"Upload {allowed}."})
    return process_photo(upload, field)
