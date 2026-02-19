"""Custom dashboard views for content, moderation, and settings."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import DeleteView, ListView, TemplateView, UpdateView

from core.forms import SiteSettingsForm
from core.models import AuditLog, SiteSettings
from core.permissions import AuthorAccessMixin, DashboardAccessMixin, EditorAccessMixin, OwnerOnlyMixin, role_required
from interactions.models import Comment, Like
from publishing.forms import CategoryForm, PostAttachmentForm, PostForm, TagForm
from publishing.models import Category, Post, PostAttachment, Tag


class DashboardOverviewView(DashboardAccessMixin, TemplateView):
    """Top-level dashboard metrics and activity overview."""

    template_name = "dashboard/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.role == "reader":
            own_posts = Post.objects.filter(author=user)
            context["total_posts"] = own_posts.count()
            context["published_posts"] = own_posts.filter(status=Post.Status.PUBLISHED).count()
            context["total_likes"] = Like.objects.filter(post__author=user).count()
            context["comments_pending"] = Comment.objects.filter(
                Q(status=Comment.Status.PENDING) | Q(is_flagged=True),
                post__author=user,
            ).count()
            context["top_posts"] = (
                own_posts.annotate(total_likes=Count("likes"))
                .select_related("author")
                .order_by("-total_likes", "-view_count")[:5]
            )
            context["recent_audit_logs"] = AuditLog.objects.filter(actor=user).select_related("actor")[:8]
            return context

        context["total_posts"] = Post.objects.count()
        context["published_posts"] = Post.objects.filter(status=Post.Status.PUBLISHED).count()
        context["total_likes"] = Like.objects.count()
        context["comments_pending"] = Comment.objects.filter(
            Q(status=Comment.Status.PENDING) | Q(is_flagged=True)
        ).count()
        context["top_posts"] = (
            Post.objects.annotate(total_likes=Count("likes"))
            .select_related("author")
            .order_by("-total_likes", "-view_count")[:5]
        )
        context["recent_audit_logs"] = AuditLog.objects.select_related("actor")[:8]
        return context


class DashboardPostListView(AuthorAccessMixin, ListView):
    """Manage posts from a dedicated dashboard list."""

    model = Post
    template_name = "dashboard/post_list.html"
    context_object_name = "posts"
    paginate_by = 12

    def get_queryset(self):
        queryset = (
            Post.objects.select_related("author")
            .prefetch_related("categories", "tags", "attachments")
            .order_by("-updated_at")
        )
        if self.request.user.role == "reader":
            return queryset.filter(author=self.request.user)
        return queryset


class DashboardPostCreateView(AuthorAccessMixin, TemplateView):
    """Create a new post with optional immediate attachment upload."""

    template_name = "dashboard/post_form.html"

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        return self.render_to_response({
            "form": PostForm(),
            "attachment_form": PostAttachmentForm(),
            "is_create": True,
        })

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = PostForm(request.POST, request.FILES)
        attachment_form = PostAttachmentForm(request.POST, request.FILES)
        if form.is_valid():
            if not attachment_form.is_valid():
                messages.error(request, "Could not save post. Please fix the highlighted errors.")
                return self.render_to_response({
                    "form": form,
                    "attachment_form": attachment_form,
                    "is_create": True,
                })

            is_document_mode = form.cleaned_data.get("content_mode") == Post.ContentMode.DOCUMENT
            attachment_file = attachment_form.cleaned_data.get("file")
            if is_document_mode and not attachment_file:
                attachment_form.add_error(
                    "file",
                    "Upload a PDF or DOCX when posting method is document-based.",
                )
                messages.error(request, "Could not save post. Please fix the highlighted errors.")
                return self.render_to_response({
                    "form": form,
                    "attachment_form": attachment_form,
                    "is_create": True,
                })

            try:
                with transaction.atomic():
                    post = form.save(commit=False)
                    post.author = request.user
                    post.save()
                    form.save_m2m()

                    if attachment_file:
                        attachment = attachment_form.save(commit=False)
                        attachment.post = post
                        attachment.save()

                    if is_document_mode and not post.sync_body_from_latest_attachment():
                        attachment_form.add_error(
                            "file",
                            "Could not extract readable text from this file. Use a text-based PDF or DOCX.",
                        )
                        raise ValueError("document_extraction_failed")
            except ValueError:
                messages.error(request, "Could not save post. Please fix the highlighted errors.")
                return self.render_to_response({
                    "form": form,
                    "attachment_form": attachment_form,
                    "is_create": True,
                })

            AuditLog.objects.create(
                actor=request.user,
                action="post_created",
                target_model="Post",
                target_id=post.pk,
                metadata={"slug": post.slug},
            )
            messages.success(request, "Post created successfully.")
            return self._get_success_redirect(post)

        messages.error(request, "Could not save post. Please fix the highlighted errors.")
        return self.render_to_response({
            "form": form,
            "attachment_form": attachment_form,
            "is_create": True,
        })

    def _get_success_redirect(self, post: Post) -> HttpResponse:
        """Redirect to a destination that matches the save intent.

        Published posts go to the live article page; drafts/archived content
        return to dashboard content list.
        """
        if post.status == Post.Status.PUBLISHED:
            return redirect("publishing:detail", slug=post.slug)
        return redirect("dashboard:post_list")


class DashboardPostUpdateView(AuthorAccessMixin, UpdateView):
    """Edit post content and upload additional attachments."""

    model = Post
    form_class = PostForm
    template_name = "dashboard/post_form.html"
    pk_url_kwarg = "pk"

    def get_queryset(self):
        queryset = Post.objects.select_related("author").prefetch_related("categories", "tags", "attachments")
        if self.request.user.role == "reader":
            return queryset.filter(author=self.request.user)
        return queryset

    def get_success_url(self):
        if self.object.status == Post.Status.PUBLISHED:
            return reverse_lazy("publishing:detail", kwargs={"slug": self.object.slug})
        return reverse_lazy("dashboard:post_list")

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        self.attachment_form = PostAttachmentForm(request.POST, request.FILES)
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("attachment_form", kwargs.get("attachment_form") or getattr(self, "attachment_form", PostAttachmentForm()))
        context["is_create"] = False
        context["attachments"] = self.object.attachments.all()
        return context

    def form_valid(self, form):
        attachment_form = getattr(self, "attachment_form", PostAttachmentForm(self.request.POST, self.request.FILES))
        if not attachment_form.is_valid():
            messages.error(self.request, "Could not update post. Please fix the highlighted errors.")
            return self.render_to_response(self.get_context_data(form=form, attachment_form=attachment_form))

        is_document_mode = form.cleaned_data.get("content_mode") == Post.ContentMode.DOCUMENT
        attachment_file = attachment_form.cleaned_data.get("file")

        if is_document_mode and not attachment_file and not self.object.attachments.exists():
            attachment_form.add_error(
                "file",
                "Upload a PDF or DOCX when posting method is document-based.",
            )
            messages.error(self.request, "Could not update post. Please fix the highlighted errors.")
            return self.render_to_response(self.get_context_data(form=form, attachment_form=attachment_form))

        try:
            with transaction.atomic():
                response = super().form_valid(form)
                if attachment_file:
                    attachment = attachment_form.save(commit=False)
                    attachment.post = self.object
                    attachment.save()

                if is_document_mode and not self.object.sync_body_from_latest_attachment():
                    attachment_form.add_error(
                        "file",
                        "Could not extract readable text from attached file. Use a text-based PDF or DOCX.",
                    )
                    raise ValueError("document_extraction_failed")
        except ValueError:
            messages.error(self.request, "Could not update post. Please fix the highlighted errors.")
            return self.render_to_response(self.get_context_data(form=form, attachment_form=attachment_form))

        AuditLog.objects.create(
            actor=self.request.user,
            action="post_updated",
            target_model="Post",
            target_id=self.object.pk,
            metadata={"slug": self.object.slug},
        )
        messages.success(self.request, "Post updated.")
        return response


class DashboardPostDeleteView(AuthorAccessMixin, DeleteView):
    """Delete posts from the custom dashboard."""

    model = Post
    pk_url_kwarg = "pk"
    template_name = "dashboard/post_confirm_delete.html"
    success_url = reverse_lazy("dashboard:post_list")

    def get_queryset(self):
        queryset = Post.objects.select_related("author")
        if self.request.user.role == "reader":
            return queryset.filter(author=self.request.user)
        return queryset

    def delete(self, request, *args, **kwargs):
        post = self.get_object()
        AuditLog.objects.create(
            actor=request.user,
            action="post_deleted",
            target_model="Post",
            target_id=post.pk,
            metadata={"slug": post.slug},
        )
        messages.success(request, "Post deleted.")
        return super().delete(request, *args, **kwargs)


class DashboardTaxonomyView(EditorAccessMixin, TemplateView):
    """Create and list categories/tags in one focused dashboard page."""

    template_name = "dashboard/taxonomy.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category_form"] = kwargs.get("category_form") or CategoryForm()
        context["tag_form"] = kwargs.get("tag_form") or TagForm()
        context["categories"] = Category.objects.all()
        context["tags"] = Tag.objects.all()
        return context

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form_type = request.POST.get("form_type")
        if form_type == "category":
            category_form = CategoryForm(request.POST)
            tag_form = TagForm()
            if category_form.is_valid():
                category = category_form.save()
                AuditLog.objects.create(
                    actor=request.user,
                    action="category_created",
                    target_model="Category",
                    target_id=category.pk,
                )
                messages.success(request, "Category saved.")
                return redirect("dashboard:taxonomy")
            return self.render_to_response(self.get_context_data(category_form=category_form, tag_form=tag_form))

        tag_form = TagForm(request.POST)
        category_form = CategoryForm()
        if tag_form.is_valid():
            tag = tag_form.save()
            AuditLog.objects.create(
                actor=request.user,
                action="tag_created",
                target_model="Tag",
                target_id=tag.pk,
            )
            messages.success(request, "Tag saved.")
            return redirect("dashboard:taxonomy")

        return self.render_to_response(self.get_context_data(category_form=category_form, tag_form=tag_form))


class ModerationQueueView(DashboardAccessMixin, ListView):
    """Queue of pending/flagged comments for moderators."""

    model = Comment
    template_name = "dashboard/moderation_queue.html"
    context_object_name = "comments"
    paginate_by = 20

    def dispatch(self, request, *args, **kwargs):
        if request.user.role not in {"owner", "moderator"}:
            raise PermissionDenied("Only moderators and owner can access moderation queue.")
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Comment.objects.filter(Q(status=Comment.Status.PENDING) | Q(is_flagged=True))
            .select_related("user", "post", "parent")
            .order_by("-created_at")
        )


@role_required("owner", "moderator")
@require_POST
def moderation_action(request: HttpRequest, comment_id: int) -> HttpResponse:
    """Apply a moderation action to a queued comment."""
    comment = get_object_or_404(Comment.objects.select_related("user", "post"), pk=comment_id)
    action = request.POST.get("action", "").lower()

    if action == "approve":
        comment.status = Comment.Status.APPROVED
        comment.is_flagged = False
        comment.flag_reason = ""
    elif action == "hide":
        comment.status = Comment.Status.HIDDEN
    elif action == "delete":
        comment.status = Comment.Status.DELETED
        comment.body = "[deleted by moderator]"
    else:
        messages.error(request, "Invalid moderation action.")
        return redirect("dashboard:moderation")

    comment.save()
    AuditLog.objects.create(
        actor=request.user,
        action=f"comment_{action}",
        target_model="Comment",
        target_id=comment.pk,
        metadata={"post_id": comment.post_id},
    )
    messages.success(request, f"Comment {action}d.")
    return redirect("dashboard:moderation")


@role_required("owner", "moderator")
@require_POST
def ban_user(request: HttpRequest, user_id: int) -> HttpResponse:
    """Deactivate a user account from moderation queue actions."""
    user_model = get_user_model()
    target_user = get_object_or_404(user_model, pk=user_id)

    if target_user.role == "owner":
        messages.error(request, "Owner account cannot be banned.")
        return redirect("dashboard:moderation")

    target_user.is_active = False
    target_user.save(update_fields=["is_active"])
    AuditLog.objects.create(
        actor=request.user,
        action="user_banned",
        target_model="User",
        target_id=target_user.pk,
    )
    messages.success(request, f"User {target_user.username} banned.")
    return redirect("dashboard:moderation")


class SiteSettingsUpdateView(OwnerOnlyMixin, UpdateView):
    """Owner customization page for branding and homepage copy."""

    model = SiteSettings
    form_class = SiteSettingsForm
    template_name = "dashboard/site_settings.html"
    success_url = reverse_lazy("dashboard:site_settings")

    def get_object(self, queryset=None):
        return SiteSettings.get_solo()

    def form_valid(self, form):
        response = super().form_valid(form)
        AuditLog.objects.create(
            actor=self.request.user,
            action="site_settings_updated",
            target_model="SiteSettings",
            target_id=self.object.pk,
        )
        messages.success(self.request, "Site settings updated.")
        return response


@role_required("owner", "editor")
@require_POST
def delete_attachment(request: HttpRequest, attachment_id: int) -> HttpResponse:
    """Delete a post attachment from the editor form."""
    attachment = get_object_or_404(PostAttachment.objects.select_related("post"), pk=attachment_id)
    post_id = attachment.post_id
    attachment.delete()
    messages.success(request, "Attachment removed.")
    return redirect("dashboard:post_edit", pk=post_id)
