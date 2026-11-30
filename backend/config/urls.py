from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.preference_views import PreferenceOptionsView, PreferencesView

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/buildings/", include("apps.buildings.urls")),
    path("api/routes/", include("apps.routing.urls")),
    path("api/", include("apps.barriers.urls")),
    path("api/preferences/", PreferencesView.as_view(), name="preferences"),
    path("api/preferences/options/", PreferenceOptionsView.as_view(), name="preference-options"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
]
