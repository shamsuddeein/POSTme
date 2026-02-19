"""Public-facing core pages."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone
from django.views.generic import ListView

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
        featured_cache_key = "home_featured_posts"
        featured_posts = cache.get(featured_cache_key)
        if featured_posts is None:
            featured_posts = list(
                Post.objects.published()
                .filter(is_featured=True)
                .select_related("author")
                .order_by("-published_at")[:4]
            )
            cache.set(featured_cache_key, featured_posts, 120)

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
