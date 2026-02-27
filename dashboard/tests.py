from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from publishing.models import Post

User = get_user_model()


class DashboardPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="pass1234",
            role="owner",
        )
        self.editor = User.objects.create_user(
            username="editor",
            email="editor@example.com",
            password="pass1234",
            role="editor",
        )
        self.reader = User.objects.create_user(
            username="reader",
            email="reader@example.com",
            password="pass1234",
            role="reader",
        )
        self.editor_post = Post.objects.create(
            author=self.editor,
            title="Editor Post",
            slug="editor-post",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )

    def test_editor_can_access_post_create(self):
        self.client.login(username="editor", password="pass1234")
        response = self.client.get(reverse("dashboard:post_create"))
        self.assertEqual(response.status_code, 200)

    def test_reader_can_access_dashboard_and_post_create(self):
        self.client.login(username="reader", password="pass1234")
        overview_response = self.client.get(reverse("dashboard:overview"))
        create_response = self.client.get(reverse("dashboard:post_create"))
        self.assertEqual(overview_response.status_code, 200)
        self.assertEqual(create_response.status_code, 200)

    def test_reader_cannot_edit_other_users_post(self):
        self.client.login(username="reader", password="pass1234")
        response = self.client.get(reverse("dashboard:post_edit", kwargs={"pk": self.editor_post.pk}))
        self.assertEqual(response.status_code, 404)

    def test_reader_cannot_delete_other_users_post(self):
        self.client.login(username="reader", password="pass1234")
        response = self.client.get(reverse("dashboard:post_delete", kwargs={"pk": self.editor_post.pk}))
        self.assertEqual(response.status_code, 404)

    def test_reader_cannot_access_taxonomy_management(self):
        self.client.login(username="reader", password="pass1234")
        response = self.client.get(reverse("dashboard:taxonomy"))
        self.assertEqual(response.status_code, 403)

    def test_dashboard_hides_public_footer_and_public_nav_links(self):
        self.client.login(username="reader", password="pass1234")
        response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Website Rules")
        self.assertNotContains(response, 'href="/about/"')
        self.assertNotContains(response, 'href="/rules/"')


class PostPublishFlowTests(TestCase):
    def setUp(self):
        self.editor = User.objects.create_user(
            username="editor",
            email="editor2@example.com",
            password="pass1234",
            role="editor",
        )
        self.draft_post = Post.objects.create(
            author=self.editor,
            title="Draft sample",
            slug="draft-sample",
            summary="Summary",
            body_markdown="# Draft",
            status=Post.Status.DRAFT,
        )

    def test_publish_post_from_dashboard(self):
        self.client.login(username="editor", password="pass1234")
        response = self.client.post(
            reverse("dashboard:post_create"),
            {
                "title": "Scheduled Post",
                "slug": "scheduled-post",
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "# Hello",
                "status": "published",
            },
        )
        self.assertEqual(response.status_code, 302)
        post = Post.objects.get(slug="scheduled-post")
        self.assertEqual(post.status, Post.Status.PUBLISHED)
        self.assertIsNotNone(post.published_at)
        self.assertRedirects(response, reverse("publishing:detail", kwargs={"slug": post.slug}))

    def test_update_post_redirects_to_content_list_when_not_published(self):
        self.client.login(username="editor", password="pass1234")
        response = self.client.post(
            reverse("dashboard:post_edit", kwargs={"pk": self.draft_post.pk}),
            {
                "title": "Draft sample updated",
                "slug": self.draft_post.slug,
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "# Draft updated",
                "status": "draft",
            },
        )
        self.assertRedirects(response, reverse("dashboard:post_list"))

    def test_update_post_redirects_to_live_article_when_published(self):
        self.client.login(username="editor", password="pass1234")
        response = self.client.post(
            reverse("dashboard:post_edit", kwargs={"pk": self.draft_post.pk}),
            {
                "title": "Draft sample updated",
                "slug": self.draft_post.slug,
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "# Published",
                "status": "published",
            },
        )
        self.assertRedirects(
            response,
            reverse("publishing:detail", kwargs={"slug": self.draft_post.slug}),
        )

    def test_duplicate_slug_shows_validation_error(self):
        Post.objects.create(
            author=self.editor,
            title="Existing",
            slug="existing-slug",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )
        self.client.login(username="editor", password="pass1234")
        response = self.client.post(
            reverse("dashboard:post_create"),
            {
                "title": "Another title",
                "slug": "existing-slug",
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "# Content",
                "status": "draft",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Slug:")
        self.assertContains(response, "already exists")

    def test_document_mode_requires_attachment(self):
        self.client.login(username="editor", password="pass1234")
        response = self.client.post(
            reverse("dashboard:post_create"),
            {
                "title": "Document Mode",
                "slug": "document-mode",
                "summary": "Summary",
                "content_mode": "document",
                "body_markdown": "",
                "status": "draft",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upload a PDF or DOCX")
