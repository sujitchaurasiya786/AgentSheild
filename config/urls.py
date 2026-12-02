from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("web.urls", namespace="web")),
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls", namespace="v1")),
]
