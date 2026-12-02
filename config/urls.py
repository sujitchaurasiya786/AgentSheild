from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="v1:swagger")),
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls", namespace="v1")),
]
