from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone

from interactions.models import Bookmark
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

    def test_home_featured_posts_drop_deleted_entry_immediately(self):
        featured = Post.objects.create(
            author=self.author,
            title="Featured One",
            slug="featured-one",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            is_featured=True,
            published_at=timezone.now() - timedelta(minutes=15),
        )
        Post.objects.create(
            author=self.author,
            title="Featured Two",
            slug="featured-two",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            is_featured=True,
            published_at=timezone.now() - timedelta(minutes=10),
        )

        first_response = self.client.get(reverse("core:home"))
        self.assertEqual(first_response.status_code, 200)
        first_featured = [post.slug for post in first_response.context["featured_posts"]]
        self.assertIn(featured.slug, first_featured)

        featured.delete()

        second_response = self.client.get(reverse("core:home"))
        self.assertEqual(second_response.status_code, 200)
        second_featured = [post.slug for post in second_response.context["featured_posts"]]
        self.assertNotIn(featured.slug, second_featured)

    def test_home_continue_reading_shows_bookmarked_posts_for_authenticated_user(self):
        featured = Post.objects.create(
            author=self.author,
            title="Saved for later",
            slug="saved-for-later",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(minutes=20),
        )
        Bookmark.objects.create(user=self.author, post=featured)

        self.client.login(username="author", password="pass1234")
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)

        continue_slugs = [post.slug for post in response.context["continue_reading_posts"]]
        self.assertEqual(continue_slugs, [featured.slug])


class StaticPageTests(TestCase):
    def test_public_static_pages_are_available(self):
        page_names = ["about", "rules", "terms", "privacy", "cookies", "contact"]
        for name in page_names:
            with self.subTest(name=name):
                response = self.client.get(reverse(f"core:{name}"))
                self.assertEqual(response.status_code, 200)

    def test_footer_contains_policy_and_contact_links(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, reverse("core:about"))
        self.assertContains(response, reverse("core:rules"))
        self.assertContains(response, reverse("core:terms"))
        self.assertContains(response, reverse("core:privacy"))
        self.assertContains(response, reverse("core:cookies"))
        self.assertContains(response, reverse("core:contact"))

    @override_settings(DEBUG=False)
    def test_missing_page_uses_custom_404_template(self):
        response = self.client.get("/missing-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "This page is not available", status_code=404)
