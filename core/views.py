"""Public-facing core pages."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.generic import ListView, TemplateView

from interactions.models import Bookmark
from publishing.models import Category, Post


class HomeView(ListView):
    """Homepage with hero search, featured posts, and latest feed."""

    model = Post
    template_name = "core/home.html"
    context_object_name = "latest_posts"
    paginate_by = settings.PAGINATION_PAGE_SIZE

    def get_queryset(self):
        return (
            Post.objects.published()
            .select_related("author")
            .prefetch_related("categories", "tags")
            .order_by("-published_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        featured_cache_key = "home_featured_post_ids"

        def fetch_featured_ids() -> list[int]:
            return list(
                Post.objects.published()
                .filter(is_featured=True)
                .order_by("-published_at")
                .values_list("id", flat=True)[:4]
            )

        featured_post_ids = cache.get(featured_cache_key)
        if featured_post_ids is None:
            featured_post_ids = fetch_featured_ids()
            cache.set(featured_cache_key, featured_post_ids, 120)

        featured_posts = list(
            Post.objects.published()
            .filter(id__in=featured_post_ids)
            .select_related("author")
        )

        # If cache references stale/missing posts (e.g., deleted or unpublished),
        # refresh immediately so homepage cards never point to missing detail pages.
        if len(featured_posts) != len(featured_post_ids):
            featured_post_ids = fetch_featured_ids()
            cache.set(featured_cache_key, featured_post_ids, 120)
            featured_posts = list(
                Post.objects.published()
                .filter(id__in=featured_post_ids)
                .select_related("author")
            )

        id_order = {post_id: index for index, post_id in enumerate(featured_post_ids)}
        featured_posts.sort(key=lambda post: id_order.get(post.id, 999))

        context["featured_posts"] = featured_posts
        context["categories"] = Category.objects.annotate(
            post_count=Count(
                "posts",
                filter=Q(
                    posts__status=Post.Status.PUBLISHED,
                    posts__published_at__lte=timezone.now(),
                ),
                distinct=True,
            )
        ).order_by("name")
        context["q"] = self.request.GET.get("q", "")
        if self.request.user.is_authenticated:
            context["continue_reading_posts"] = [
                bookmark.post
                for bookmark in Bookmark.objects.filter(
                    user=self.request.user,
                    post__status=Post.Status.PUBLISHED,
                    post__published_at__lte=timezone.now(),
                )
                .select_related("post", "post__author")
                .order_by("-created_at")[:4]
            ]
        else:
            context["continue_reading_posts"] = []
        return context


class SearchView(ListView):
    """Simple search endpoint across post title, summary, and markdown body."""

    model = Post
    template_name = "core/search_results.html"
    context_object_name = "results"
    paginate_by = settings.PAGINATION_PAGE_SIZE

    def get_queryset(self):
        query = self.request.GET.get("q", "").strip()
        if not query:
            return Post.objects.none()
        return (
            Post.objects.published()
            .filter(
                Q(title__icontains=query)
                | Q(summary__icontains=query)
                | Q(body_markdown__icontains=query)
            )
            .select_related("author")
            .prefetch_related("categories", "tags")
            .order_by("-published_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "").strip()
        return context


class AboutView(TemplateView):
    """Public about page."""

    template_name = "core/about.html"


class RulesView(TemplateView):
    """Website rules and community standards page."""

    template_name = "core/rules.html"


class TermsView(TemplateView):
    """Terms of service page."""

    template_name = "core/terms.html"


class PrivacyView(TemplateView):
    """Privacy policy page."""

    template_name = "core/privacy.html"


class CookiesView(TemplateView):
    """Cookie policy page."""

    template_name = "core/cookies.html"


class ContactView(TemplateView):
    """Contact and support page."""

    template_name = "core/contact.html"


def custom_404(request: HttpRequest, exception) -> HttpResponse:
    """Friendly 404 page with context-aware guidance for missing posts."""
    path = request.path or ""
    context = {
        "request_path": path,
        "is_post_path": path.startswith("/posts/"),
    }
    return render(request, "404.html", context=context, status=404)
