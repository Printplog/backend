"""Dating-site API, mounted at /api/escort/. One module per domain."""

from django.conf import settings
from django.urls import path
from drf_spectacular.views import SpectacularAPIView

from escort.schema import SCHEMA_SETTINGS

from . import auth, chat, companion_self, companions, managed, social

app_name = "escort"

urlpatterns = [
    *auth.urlpatterns,
    *companions.urlpatterns,
    *companion_self.urlpatterns,
    *social.urlpatterns,
    *chat.urlpatterns,
    *managed.urlpatterns,
]

# The contract the frontend generates its types from. Development only.
if settings.DEBUG:
    urlpatterns.append(
        path("schema/", SpectacularAPIView.as_view(custom_settings=SCHEMA_SETTINGS), name="schema"),
    )
