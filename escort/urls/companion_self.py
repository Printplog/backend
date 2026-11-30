from django.urls import path

from escort.views import companion_self as views

urlpatterns = [
    path("companion/application/", views.ApplicationView.as_view(), name="companion-application"),
    path("companion/application/submit/", views.ApplicationSubmitView.as_view(), name="companion-application-submit"),
    path("companion/photos/", views.PhotoListView.as_view(), name="companion-photos"),
    path("companion/photos/reorder/", views.PhotoReorderView.as_view(), name="companion-photos-reorder"),
    path("companion/photos/<int:pk>/", views.PhotoDetailView.as_view(), name="companion-photo-detail"),
    path("companion/photos/<int:pk>/make-main/", views.PhotoMakeMainView.as_view(), name="companion-photo-make-main"),
    path("companion/verification/", views.VerificationView.as_view(), name="companion-verification"),
    path("companion/profile/", views.OwnProfileView.as_view(), name="companion-profile"),
    path("companion/availability/", views.AvailabilityView.as_view(), name="companion-availability"),
    path("companion/stats/", views.StatsView.as_view(), name="companion-stats"),
]
