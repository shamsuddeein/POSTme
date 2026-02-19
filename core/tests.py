from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from publishing.models import Category, Post

User = get_user_model()


class HomeVisibilityTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="author",
            email="author@example.com",
            password="pass1234",
            role="editor",
        )

    def test_home_category_count_uses_currently_visible_posts_only(self):
        category = Category.objects.create(name="Technology", slug="technology")

        visible_post = Post.objects.create(
            author=self.author,
            title="Visible",
            slug="visible",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(hours=1),
        )
        visible_post.categories.add(category)

        future_post = Post.objects.create(
            author=self.author,
            title="Future",
            slug="future",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() + timedelta(days=1),
        )
        future_post.categories.add(category)

        draft_post = Post.objects.create(
            author=self.author,
            title="Draft",
            slug="draft",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )
        draft_post.categories.add(category)

        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)

        categories = list(response.context["categories"])
        technology = next(c for c in categories if c.slug == "technology")
        self.assertEqual(technology.post_count, 1)

    def test_home_latest_posts_excludes_future_and_draft(self):
        visible_post = Post.objects.create(
            author=self.author,
            title="Visible Latest",
            slug="visible-latest",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(minutes=5),
        )
        Post.objects.create(
            author=self.author,
            title="Future Latest",
            slug="future-latest",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() + timedelta(minutes=30),
        )
        Post.objects.create(
            author=self.author,
            title="Draft Latest",
            slug="draft-latest",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )

        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        latest_posts = list(response.context["latest_posts"])
        self.assertEqual([post.slug for post in latest_posts], [visible_post.slug])
