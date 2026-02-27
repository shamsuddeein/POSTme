from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from publishing.models import Post

from .models import Bookmark, Comment, Like

User = get_user_model()


class InteractionTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="author",
            email="author@example.com",
            password="pass1234",
            role="editor",
        )
        self.reader = User.objects.create_user(
            username="reader",
            email="reader@example.com",
            password="pass1234",
            role="reader",
        )
        self.post = Post.objects.create(
            author=self.author,
            title="Hello",
            slug="hello",
            summary="Summary",
            body_markdown="Body text",
            status=Post.Status.PUBLISHED,
        )

    def test_like_unlike_toggle(self):
        self.client.login(username="reader", password="pass1234")
        like_url = reverse("interactions:toggle_like", kwargs={"slug": self.post.slug})

        response = self.client.post(like_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Like.objects.count(), 1)

        response = self.client.post(like_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Like.objects.count(), 0)

    def test_bookmark_unbookmark_toggle(self):
        self.client.login(username="reader", password="pass1234")
        bookmark_url = reverse("interactions:toggle_bookmark", kwargs={"slug": self.post.slug})

        response = self.client.post(bookmark_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Bookmark.objects.count(), 1)

        response = self.client.post(bookmark_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_comment_create_edit_delete(self):
        self.client.login(username="reader", password="pass1234")
        add_url = reverse("interactions:add_comment", kwargs={"slug": self.post.slug})
        response = self.client.post(add_url, {"body": "Nice article"})
        self.assertEqual(response.status_code, 302)

        comment = Comment.objects.get()
        self.assertEqual(comment.status, Comment.Status.PENDING)

        edit_url = reverse("interactions:edit_comment", kwargs={"comment_id": comment.pk})
        response = self.client.post(edit_url, {"body": "Updated text"})
        self.assertEqual(response.status_code, 302)
        comment.refresh_from_db()
        self.assertEqual(comment.body, "Updated text")

        delete_url = reverse("interactions:delete_comment", kwargs={"comment_id": comment.pk})
        response = self.client.post(delete_url)
        self.assertEqual(response.status_code, 302)
        comment.refresh_from_db()
        self.assertEqual(comment.status, Comment.Status.DELETED)

    def test_reply_depth_validation(self):
        first = Comment.objects.create(post=self.post, user=self.reader, body="L1", status=Comment.Status.APPROVED)
        second = Comment.objects.create(post=self.post, user=self.reader, body="L2", parent=first, status=Comment.Status.APPROVED)
        third = Comment(post=self.post, user=self.reader, body="L3", parent=second, status=Comment.Status.APPROVED)
        with self.assertRaises(ValidationError):
            third.full_clean()
