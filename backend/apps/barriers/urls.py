from django.urls import path

from .views import (BarrierDetailView, BarrierListCreateView, MediaView, ModerateView, ModerationDetailView,
                    ModerationListView, MyReportsView, ResolveView)

public = [
    path("barriers/", BarrierListCreateView.as_view(), name="barrier-list"),
    path("barriers/<uuid:pk>/", BarrierDetailView.as_view(), name="barrier-detail"),
    path("my-reports/", MyReportsView.as_view(), name="my-reports"),
    path("media/<uuid:pk>/", MediaView.as_view(), name="barrier-media"),
]

from apps.buildings.data_views import (ContributionQueueView, ContributionReviewView, DataQualityView,  # noqa: E402
                                      MyContributionsView, SurveyQueueView)

public += [path("my-contributions/", MyContributionsView.as_view(), name="my-contributions")]

admin = [
    path("admin/contributions/", ContributionQueueView.as_view(), name="contribution-queue"),
    path("admin/contributions/<uuid:pk>/review/", ContributionReviewView.as_view(), name="contribution-review"),
    path("admin/survey-queue/", SurveyQueueView.as_view(), name="survey-queue"),
    path("admin/data-quality/", DataQualityView.as_view(), name="data-quality"),
    path("admin/reports/", ModerationListView.as_view(), name="moderation-list"),
    path("admin/reports/<uuid:pk>/", ModerationDetailView.as_view(), name="moderation-detail"),
    path("admin/barriers/<uuid:pk>/moderate/", ModerateView.as_view(), name="barrier-moderate"),
    path("admin/barriers/<uuid:pk>/resolve/", ResolveView.as_view(), name="barrier-resolve"),
]

urlpatterns = public + admin
