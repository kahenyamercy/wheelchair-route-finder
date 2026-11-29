from django.urls import path

from .views import CoverageAreaListView, CoverageCheckView, HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("coverage-areas/", CoverageAreaListView.as_view(), name="coverage-areas"),
    path("coverage-areas/check/", CoverageCheckView.as_view(), name="coverage-check"),
]
