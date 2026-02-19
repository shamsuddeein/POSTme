"""Core URL routes."""

from __future__ import annotations

from django.urls import path

from .views import HomeView, SearchView

app_name = "core"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("search/", SearchView.as_view(), name="search"),
]
