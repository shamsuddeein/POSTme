"""Views for likes and comments."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import AuditLog
from publishing.models import Post

from .forms import CommentForm, contains_profanity, count_links
from .models import Bookmark, Comment, Like


def _is_ajax(request: HttpRequest) -> bool:
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


@login_required
@require_POST
def toggle_like(request: HttpRequest, slug: str) -> HttpResponse:
    """Toggle like state for a post and return JSON for progressive enhancement."""
    post = get_object_or_404(Post.objects.published(), slug=slug)
    like, created = Like.objects.get_or_create(user=request.user, post=post)

    if created:
        liked = True
    else:
        like.delete()
        liked = False

    total_likes = post.likes.count()

    if _is_ajax(request):
        return JsonResponse({"liked": liked, "total_likes": total_likes})

    messages.success(request, "Post liked." if liked else "Like removed.")
    return redirect("publishing:detail", slug=post.slug)


@login_required
@require_POST
def toggle_bookmark(request: HttpRequest, slug: str) -> HttpResponse:
    """Toggle bookmark state for a post so users can continue reading later."""
    post = get_object_or_404(Post.objects.published(), slug=slug)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, post=post)

    if created:
        bookmarked = True
    else:
        bookmark.delete()
        bookmarked = False

    if _is_ajax(request):
        return JsonResponse({"bookmarked": bookmarked})

    messages.success(request, "Saved to bookmarks." if bookmarked else "Removed from bookmarks.")
    return redirect("publishing:detail", slug=post.slug)


@login_required
@require_POST
def add_comment(request: HttpRequest, slug: str) -> HttpResponse:
    """Create a new comment or reply with anti-spam controls."""
    post = get_object_or_404(Post.objects.published(), slug=slug)

    minute_key = timezone.now().strftime("%Y%m%d%H%M")
    cache_key = f"comment-rate:{request.user.pk}:{minute_key}"
    current_count = cache.get(cache_key, 0)
    if current_count >= settings.COMMENT_RATE_LIMIT_PER_MINUTE:
        if _is_ajax(request):
            return JsonResponse({"error": "Rate limit exceeded. Try again shortly."}, status=429)
        messages.error(request, "Rate limit exceeded. Please wait before posting again.")
        return redirect("publishing:detail", slug=slug)

    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.user = request.user
        comment.post = post

        parent_id = form.cleaned_data.get("parent_id")
        if parent_id:
            comment.parent = get_object_or_404(Comment, pk=parent_id, post=post, parent__isnull=True)

        reasons: list[str] = []
        link_count = count_links(comment.body)
        if link_count > settings.MAX_COMMENT_LINKS:
            reasons.append("too_many_links")
        if contains_profanity(comment.body):
            reasons.append("profanity")

        trusted_roles = {"owner", "editor", "moderator"}
        auto_approve = request.user.role in trusted_roles and not reasons

        comment.status = Comment.Status.APPROVED if auto_approve else Comment.Status.PENDING
        if reasons:
            comment.is_flagged = True
            comment.flag_reason = ",".join(reasons)

        comment.full_clean()
        comment.save()
        cache.set(cache_key, current_count + 1, timeout=60)

        if comment.status == Comment.Status.APPROVED:
            messages.success(request, "Comment posted.")
        else:
            messages.info(request, "Comment submitted for moderation.")
    else:
        messages.error(request, "Could not post comment. Please review your input.")

    return redirect("publishing:detail", slug=slug)


@login_required
@require_POST
def edit_comment(request: HttpRequest, comment_id: int) -> HttpResponse:
    """Allow authors to edit their own comments; moderators can edit any comment."""
    comment = get_object_or_404(Comment.objects.select_related("post", "user"), pk=comment_id)
    can_edit = comment.can_edit(request.user) or comment.can_moderate(request.user)
    if not can_edit:
        raise PermissionDenied("You cannot edit this comment.")

    form = CommentForm(request.POST, instance=comment)
    if form.is_valid():
        updated = form.save(commit=False)
        if request.user.role == "reader":
            updated.status = Comment.Status.PENDING
        updated.save()
        messages.success(request, "Comment updated.")
    else:
        messages.error(request, "Could not update the comment.")

    return redirect("publishing:detail", slug=comment.post.slug)


@login_required
@require_POST
def delete_comment(request: HttpRequest, comment_id: int) -> HttpResponse:
    """Soft-delete a comment while keeping thread integrity intact."""
    comment = get_object_or_404(Comment.objects.select_related("post", "user"), pk=comment_id)
    is_owner = request.user == comment.user
    is_moderator = request.user.role in {"owner", "moderator"}
    if not (is_owner or is_moderator):
        raise PermissionDenied("You cannot delete this comment.")

    comment.body = "[deleted]"
    comment.status = Comment.Status.DELETED
    comment.save(update_fields=["body", "status", "updated_at"])

    AuditLog.objects.create(
        actor=request.user,
        action="comment_deleted",
        target_model="Comment",
        target_id=comment.pk,
        metadata={"post_id": comment.post_id},
    )

    messages.success(request, "Comment deleted.")
    return redirect("publishing:detail", slug=comment.post.slug)
