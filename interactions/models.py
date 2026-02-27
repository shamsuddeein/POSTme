"""Models for likes and comments."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Like(models.Model):
    """Tracks user likes per post with uniqueness enforced at DB level."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="likes")
    post = models.ForeignKey("publishing.Post", on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], name="unique_like_per_user_post")
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user} liked {self.post}"


class Bookmark(models.Model):
    """Stores saved posts so readers can return later."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    post = models.ForeignKey("publishing.Post", on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], name="unique_bookmark_per_user_post")
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user} bookmarked {self.post}"


class CommentQuerySet(models.QuerySet):
    """Reusable queryset helpers for moderation-aware comment retrieval."""

    def approved_for_post(self, post):
        return self.filter(post=post, status=Comment.Status.APPROVED)


class Comment(models.Model):
    """Threaded post comments with one-level replies and moderation states."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        HIDDEN = "hidden", "Hidden"
        DELETED = "deleted", "Deleted"

    post = models.ForeignKey("publishing.Post", on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="replies",
    )
    body = models.TextField(max_length=1500)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    is_flagged = models.BooleanField(default=False)
    flag_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CommentQuerySet.as_manager()

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment by {self.user} on {self.post}"

    def clean(self):
        if self.parent and self.parent.parent:
            raise ValidationError("Replies are limited to one level deep.")
        if self.parent and self.parent.post_id != self.post_id:
            raise ValidationError("Reply must target a comment on the same post.")

    def can_edit(self, user) -> bool:
        """Authors can edit their own comments before moderation hide/delete."""
        if not user.is_authenticated:
            return False
        return user == self.user and self.status not in {self.Status.HIDDEN, self.Status.DELETED}

    def can_moderate(self, user) -> bool:
        """Owner and moderator roles can moderate all comments."""
        if not user.is_authenticated:
            return False
        return user.role in {"owner", "moderator"}
