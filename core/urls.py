"""Core URL routes."""

from __future__ import annotations

from django.urls import path

from .views import AboutView, ContactView, CookiesView, HomeView, PrivacyView, RulesView, SearchView, TermsView

app_name = "core"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("search/", SearchView.as_view(), name="search"),
    path("about/", AboutView.as_view(), name="about"),
    path("rules/", RulesView.as_view(), name="rules"),
    path("terms/", TermsView.as_view(), name="terms"),
    path("privacy/", PrivacyView.as_view(), name="privacy"),
    path("cookies/", CookiesView.as_view(), name="cookies"),
    path("contact/", ContactView.as_view(), name="contact"),
]
