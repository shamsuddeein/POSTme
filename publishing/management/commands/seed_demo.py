"""Seed the database with demo publishing data for local development."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils.text import slugify

from core.models import SiteSettings
from publishing.models import Category, Post, Tag

User = get_user_model()


class Command(BaseCommand):
    help = "Create demo categories, tags, users, and posts."

    def add_arguments(self, parser):
        parser.add_argument("--owner-username", default="owner", help="Owner username")
        parser.add_argument("--owner-email", default="owner@example.com", help="Owner email")
        parser.add_argument("--owner-password", default="ownerpass123", help="Owner password")

    def handle(self, *args, **options):
        owner, owner_created = User.objects.get_or_create(
            username=options["owner_username"],
            defaults={
                "email": options["owner_email"],
                "role": "owner",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if owner_created:
            owner.set_password(options["owner_password"])
            owner.save(update_fields=["password"])
            self.stdout.write(self.style.SUCCESS(f"Created owner user: {owner.username}"))
        else:
            self.stdout.write(f"Owner user already exists: {owner.username}")

        demo_users = [
            ("editor", "editor@example.com", "editor"),
            ("moderator", "moderator@example.com", "moderator"),
            ("reader", "reader@example.com", "reader"),
        ]
        for username, email, role in demo_users:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "role": role},
            )
            if created:
                user.set_password("pass1234")
                user.save(update_fields=["password"])

        categories = ["Technology", "Design", "Business", "Tutorials"]
        tags = ["django", "pdf", "docs", "web", "markdown"]

        category_objects = []
        for name in categories:
            category, _ = Category.objects.get_or_create(name=name, defaults={"slug": slugify(name)})
            category_objects.append(category)

        tag_objects = []
        for name in tags:
            tag, _ = Tag.objects.get_or_create(name=name, defaults={"slug": slugify(name)})
            tag_objects.append(tag)

        demo_posts = [
            {
                "title": "Welcome to POSTme",
                "slug": "welcome-to-postme",
                "summary": "Launch your first article with Markdown and file attachments.",
                "body_markdown": "# Welcome\n\nThis is your first demo post with **Markdown** support.",
                "status": Post.Status.PUBLISHED,
                "is_featured": True,
            },
            {
                "title": "How to Publish a PDF as an Article",
                "slug": "publish-pdf-as-article",
                "summary": "Combine narrative content with embedded PDF previews.",
                "body_markdown": "## Upload\n\nAttach your PDF and keep writing in markdown.",
                "status": Post.Status.PUBLISHED,
                "is_featured": True,
            },
            {
                "title": "Moderation Workflow Guide",
                "slug": "moderation-workflow-guide",
                "summary": "Use pending queues and quick moderation actions.",
                "body_markdown": "### Queue\n\nModerators can approve, hide, or delete comments.",
                "status": Post.Status.PUBLISHED,
                "is_featured": False,
            },
            {
                "title": "Draft: Upcoming Product Notes",
                "slug": "draft-upcoming-product-notes",
                "summary": "Example draft post for editorial collaboration.",
                "body_markdown": "This content is not published yet.",
                "status": Post.Status.DRAFT,
                "is_featured": False,
            },
        ]

        for index, post_data in enumerate(demo_posts):
            post, _ = Post.objects.get_or_create(
                slug=post_data["slug"],
                defaults={
                    **post_data,
                    "author": owner,
                },
            )
            post.categories.set([category_objects[index % len(category_objects)]])
            post.tags.set(tag_objects[:3])

        settings_obj = SiteSettings.get_solo()
        settings_obj.site_name = "POSTme"
        settings_obj.hero_text = "Publish polished articles with Markdown, PDF, and DOCX support."
        settings_obj.footer_text = "POSTme demo environment"
        settings_obj.save()

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully."))
