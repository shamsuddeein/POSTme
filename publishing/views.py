"""Public publishing views for posts and taxonomy pages."""

from __future__ import annotations

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import DetailView, ListView

from interactions.forms import CommentForm
from interactions.models import Comment

from .models import Category, Post, Tag
from .utils import (
    build_reader_page_labels,
    build_table_of_contents,
    render_markdown_to_safe_html,
    split_markdown_for_reader,
)

VIEWED_POSTS_SESSION_KEY = "viewed_post_ids"


class PostListView(ListView):
    """Public post feed used by /posts/."""

    model = Post
    template_name = "publishing/post_list.html"
    context_object_name = "posts"
    paginate_by = settings.PAGINATION_PAGE_SIZE

    def get_queryset(self):
        return (
            Post.objects.published()
            .select_related("author")
            .prefetch_related("categories", "tags")
            .order_by("-published_at")
        )


class PostDetailView(DetailView):
    """Render article page with attachments, TOC, likes, and comments."""

    model = Post
    template_name = "publishing/post_detail.html"
    context_object_name = "post"

    def get_queryset(self):
        qs = Post.objects.select_related("author").prefetch_related(
            "categories",
            "tags",
            "attachments",
        )
        user = self.request.user
        if user.is_authenticated and user.role in {"owner", "editor", "moderator"}:
            return qs
        return qs.published()

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.content_mode == Post.ContentMode.DOCUMENT:
            obj.sync_body_from_latest_attachment()
            obj.refresh_from_db(fields=["body_html", "body_markdown"])
        self._increment_view_count_once_per_session(obj)
        return obj

    def _increment_view_count_once_per_session(self, post: Post) -> None:
        """Increment views once per user session to reduce write amplification."""
        if post.status != Post.Status.PUBLISHED:
            return
        if post.published_at and post.published_at > timezone.now():
            return

        viewed_post_ids = self.request.session.get(VIEWED_POSTS_SESSION_KEY, [])
        if post.pk in viewed_post_ids:
            return

        Post.objects.filter(pk=post.pk).update(view_count=F("view_count") + 1)
        post.refresh_from_db(fields=["view_count"])

        # Keep the session payload bounded for very long browsing sessions.
        if len(viewed_post_ids) >= 1000:
            viewed_post_ids = viewed_post_ids[-999:]
        viewed_post_ids.append(post.pk)
        self.request.session[VIEWED_POSTS_SESSION_KEY] = viewed_post_ids
        self.request.session.modified = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        post: Post = self.object

        comments = (
            Comment.objects.approved_for_post(post)
            .select_related("user", "parent")
            .prefetch_related("replies__user")
        )
        post_body_html = post.body_html
        toc_source_html = post.body_html
        context["doc_page_obj"] = None
        context["doc_page_links"] = []
        context["doc_page_select_options"] = []
        context["show_doc_page_map"] = False
        context["doc_progress_percent"] = 100
        context["doc_total_pages"] = 1

        if post.content_mode == Post.ContentMode.DOCUMENT and post.body_markdown:
            markdown_pages = split_markdown_for_reader(post.body_markdown)
            if markdown_pages:
                paginator = Paginator(markdown_pages, 1)
                doc_page_obj = paginator.get_page(self.request.GET.get("doc_page", 1))
                page_markdown = doc_page_obj.object_list[0] if doc_page_obj.object_list else ""

                post_body_html = render_markdown_to_safe_html(page_markdown)
                toc_source_html = post_body_html
                context["doc_page_obj"] = doc_page_obj
                context["doc_total_pages"] = paginator.num_pages
                context["doc_progress_percent"] = round((doc_page_obj.number / paginator.num_pages) * 100)

                labels = build_reader_page_labels(markdown_pages)
                context["doc_page_select_options"] = [
                    {
                        "number": number,
                        "label": labels[number - 1],
                        "is_active": number == doc_page_obj.number,
                    }
                    for number in range(1, paginator.num_pages + 1)
                ]
                context["doc_page_links"] = _build_compact_doc_page_links(
                    total_pages=paginator.num_pages,
                    current_page=doc_page_obj.number,
                    labels=labels,
                )
                context["show_doc_page_map"] = paginator.num_pages > 1

        context["post_body_html"] = post_body_html
        context["top_level_comments"] = comments.filter(parent__isnull=True)
        context["toc_items"] = build_table_of_contents(toc_source_html)
        context["comment_form"] = CommentForm()
        context["related_posts"] = (
            Post.objects.published()
            .filter(categories__in=post.categories.all())
            .exclude(pk=post.pk)
            .distinct()
            .select_related("author")[:4]
        )
        context["like_count"] = post.likes.count()
        context["user_liked"] = False
        context["user_bookmarked"] = False
        if self.request.user.is_authenticated:
            context["user_liked"] = post.likes.filter(user=self.request.user).exists()
            context["user_bookmarked"] = post.bookmarks.filter(user=self.request.user).exists()
        return context


def _build_compact_doc_page_links(
    *,
    total_pages: int,
    current_page: int,
    labels: list[str],
) -> list[dict[str, object]]:
    """Build a compact sidebar navigator for long document posts."""
    if total_pages <= 1:
        return []

    pages_to_show = {1, total_pages}
    window_start = max(1, current_page - 2)
    window_end = min(total_pages, current_page + 2)
    pages_to_show.update(range(window_start, window_end + 1))

    items: list[dict[str, object]] = []
    previous = None
    for page_number in sorted(pages_to_show):
        if previous is not None and page_number - previous > 1:
            items.append({"is_gap": True, "label": "..."})
        items.append(
            {
                "is_gap": False,
                "number": page_number,
                "label": labels[page_number - 1],
                "is_active": page_number == current_page,
            }
        )
        previous = page_number
    return items


class CategoryPostListView(ListView):
    """Show published posts that belong to a category."""

    model = Post
    template_name = "publishing/category_posts.html"
    context_object_name = "posts"
    paginate_by = settings.PAGINATION_PAGE_SIZE

    def dispatch(self, request, *args, **kwargs):
        self.category = get_object_or_404(Category, slug=kwargs["slug"])
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Post.objects.published()
            .filter(categories=self.category)
            .select_related("author")
            .prefetch_related("categories", "tags")
            .order_by("-published_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        return context


class TagPostListView(ListView):
    """Show published posts tagged with a specific label."""

    model = Post
    template_name = "publishing/tag_posts.html"
    context_object_name = "posts"
    paginate_by = settings.PAGINATION_PAGE_SIZE

    def dispatch(self, request, *args, **kwargs):
        self.tag = get_object_or_404(Tag, slug=kwargs["slug"])
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Post.objects.published()
            .filter(tags=self.tag)
            .select_related("author")
            .prefetch_related("categories", "tags")
            .order_by("-published_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["tag"] = self.tag
        return context
