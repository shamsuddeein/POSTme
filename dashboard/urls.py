"""URL routes for the custom dashboard."""

from __future__ import annotations

from django.urls import path

from .views import (
    DashboardOverviewView,
    DashboardPostCreateView,
    DashboardPostDeleteView,
    DashboardPostListView,
    DashboardPostUpdateView,
    DashboardTaxonomyView,
    ModerationQueueView,
    SiteSettingsUpdateView,
    ban_user,
    delete_attachment,
    moderation_action,
)

app_name = "dashboard"

urlpatterns = [
    path("", DashboardOverviewView.as_view(), name="overview"),
    path("posts/", DashboardPostListView.as_view(), name="post_list"),
    path("posts/new/", DashboardPostCreateView.as_view(), name="post_create"),
    path("posts/<int:pk>/edit/", DashboardPostUpdateView.as_view(), name="post_edit"),
    path("posts/<int:pk>/delete/", DashboardPostDeleteView.as_view(), name="post_delete"),
    path("posts/attachments/<int:attachment_id>/delete/", delete_attachment, name="attachment_delete"),
    path("taxonomy/", DashboardTaxonomyView.as_view(), name="taxonomy"),
    path("moderation/", ModerationQueueView.as_view(), name="moderation"),
    path("moderation/comment/<int:comment_id>/", moderation_action, name="moderation_action"),
    path("moderation/ban-user/<int:user_id>/", ban_user, name="ban_user"),
    path("site-settings/", SiteSettingsUpdateView.as_view(), name="site_settings"),
]
