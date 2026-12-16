"""Root URL configuration for factverse_project."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("facts.urls")),
]
