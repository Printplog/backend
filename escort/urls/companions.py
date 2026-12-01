from django.urls import path

from escort.views import companions as views

urlpatterns = [
    path("companions/", views.CompanionListView.as_view(), name="companion-list"),
    path("companions/cities/", views.CompanionCitiesView.as_view(), name="companion-cities"),
    path("companions/sections/", views.CompanionSectionsView.as_view(), name="companion-sections"),
    path("companions/<str:pk>/", views.CompanionDetailView.as_view(), name="companion-detail"),
    path("companions/<str:pk>/similar/", views.CompanionSimilarView.as_view(), name="companion-similar"),
    path("companions/<str:pk>/reviews/", views.CompanionReviewsView.as_view(), name="companion-reviews"),
]
