from django.urls import path

from .coverage_views import CoverageProgressView, MostWantedView
from .data_views import ContributionCreateView, SurveyView
from .views import (BuildingAccessibilityView, BuildingDetailView, BuildingEntrancesView, BuildingListView,
                    BuildingMarkersView, CategoryListView)

urlpatterns = [
    path("", BuildingListView.as_view(), name="building-list"),
    path("map/", BuildingMarkersView.as_view(), name="building-markers"),
    path("coverage/", CoverageProgressView.as_view(), name="building-coverage"),
    path("most-wanted/", MostWantedView.as_view(), name="building-most-wanted"),
    path("categories/", CategoryListView.as_view(), name="building-categories"),
    path("<uuid:pk>/", BuildingDetailView.as_view(), name="building-detail"),
    path("<uuid:pk>/accessibility/", BuildingAccessibilityView.as_view(), name="building-accessibility"),
    path("<uuid:pk>/entrances/", BuildingEntrancesView.as_view(), name="building-entrances"),
    path("<uuid:pk>/contributions/", ContributionCreateView.as_view(), name="building-contribute"),
    path("<uuid:pk>/survey/", SurveyView.as_view(), name="building-survey"),
]
