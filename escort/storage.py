"""Storage for private verification files (ID documents, selfies).

They must never be reachable by a public URL. With object storage configured
they go to the private bucket (only staff get short-lived signed links);
otherwise they stay on local disk outside MEDIA_ROOT, which is publicly served.
"""

from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage


def private_storage() -> Storage:
    if getattr(settings, "AWS_STORAGE_BUCKET_NAME", ""):
        from api.storage_backends import MediaStorage

        return MediaStorage(location="escort-private")
    return FileSystemStorage(location=str(Path(settings.BASE_DIR) / "private_media" / "escort"))
