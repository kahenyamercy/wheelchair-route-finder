from django.urls import path

from .views import RouteCreateView, RouteDetailView

urlpatterns = [
    path("", RouteCreateView.as_view(), name="route-create"),
    path("<uuid:pk>/", RouteDetailView.as_view(), name="route-detail"),
]
