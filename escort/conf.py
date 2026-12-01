"""Settings for the dating site, read from the environment with safe defaults.

Kept here so the shared SharpToolz settings file only needs the app added to
INSTALLED_APPS.
"""

import os

from django.conf import settings

# Where links in emails point (password reset, email confirmation).
_DEFAULT_FRONTEND_URL = (
    "https://escort.sharptoolz.com" if getattr(settings, "IS_PRODUCTION", False) else "http://localhost:5180"
)
FRONTEND_URL = os.getenv("ESCORT_FRONTEND_URL", _DEFAULT_FRONTEND_URL).rstrip("/")
FROM_EMAIL = os.getenv("ESCORT_FROM_EMAIL") or settings.DEFAULT_FROM_EMAIL

SESSION_COOKIE_NAME = "ec_session"
SESSION_DAYS_REMEMBER = 30
SESSION_DAYS_SHORT = 1
COOKIE_SECURE = getattr(settings, "COOKIE_SECURE", False)
COOKIE_SAMESITE = "Lax"

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
IS_PRODUCTION = getattr(settings, "IS_PRODUCTION", False)
TESTING = getattr(settings, "TESTING", False)
