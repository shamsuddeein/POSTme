"""URL routes for like and comment actions."""

from __future__ import annotations

from django.urls import path

from .views import add_comment, delete_comment, edit_comment, toggle_bookmark, toggle_like

app_name = "interactions"

urlpatterns = [
    path("<slug:slug>/like/", toggle_like, name="toggle_like"),
    path("<slug:slug>/bookmark/", toggle_bookmark, name="toggle_bookmark"),
    path("<slug:slug>/comments/add/", add_comment, name="add_comment"),
    path("comments/<int:comment_id>/edit/", edit_comment, name="edit_comment"),
    path("comments/<int:comment_id>/delete/", delete_comment, name="delete_comment"),
]
