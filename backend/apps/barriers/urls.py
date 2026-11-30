from django.urls import path

from .views import (BarrierDetailView, BarrierListCreateView, MediaView, ModerateView, ModerationDetailView,
                    ModerationListView, MyReportsView, ResolveView)

public = [
    path("barriers/", BarrierListCreateView.as_view(), name="barrier-list"),
    path("barriers/<uuid:pk>/", BarrierDetailView.as_view(), name="barrier-detail"),
    path("my-reports/", MyReportsView.as_view(), name="my-reports"),
    path("media/<uuid:pk>/", MediaView.as_view(), name="barrier-media"),
]

admin = [
    path("admin/reports/", ModerationListView.as_view(), name="moderation-list"),
    path("admin/reports/<uuid:pk>/", ModerationDetailView.as_view(), name="moderation-detail"),
    path("admin/barriers/<uuid:pk>/moderate/", ModerateView.as_view(), name="barrier-moderate"),
    path("admin/barriers/<uuid:pk>/resolve/", ResolveView.as_view(), name="barrier-resolve"),
]

urlpatterns = public + admin
