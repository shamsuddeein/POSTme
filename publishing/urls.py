"""Publishing URL routes."""

from __future__ import annotations

from django.urls import path

from .views import CategoryPostListView, PostDetailView, PostListView, TagPostListView

app_name = "publishing"

urlpatterns = [
    path("", PostListView.as_view(), name="list"),
    path("category/<slug:slug>/", CategoryPostListView.as_view(), name="category_posts"),
    path("tag/<slug:slug>/", TagPostListView.as_view(), name="tag_posts"),
    path("<slug:slug>/", PostDetailView.as_view(), name="detail"),
]
