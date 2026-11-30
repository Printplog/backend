from django.urls import path

from escort.views import social

urlpatterns = [
    path("me/settings/", social.SettingsView.as_view(), name="me-settings"),
    path("me/favourites/", social.FavouriteListView.as_view(), name="favourites"),
    path("me/favourites/ids/", social.FavouriteIdsView.as_view(), name="favourite-ids"),
    path("me/favourites/<int:companion_id>/", social.FavouriteDetailView.as_view(), name="favourite-detail"),
    path("me/blocks/", social.BlockListView.as_view(), name="blocks"),
    path("me/blocks/<int:member_id>/", social.BlockDetailView.as_view(), name="block-detail"),
    path("reports/", social.ReportCreateView.as_view(), name="reports"),
]
