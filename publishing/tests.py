from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from io import BytesIO
import zipfile
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from .forms import PostAttachmentForm, PostForm
from .models import Category, Post, PostAttachment, Tag
from .utils import plain_text_to_markdown, render_markdown_to_safe_html, split_markdown_for_reader
from .views import _build_compact_doc_page_links

User = get_user_model()


class PostFormTimezoneTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="author2",
            email="author2@example.com",
            password="pass1234",
            role="editor",
        )

    def test_schedule_publish_uses_client_timezone(self):
        form = PostForm(
            data={
                "title": "Timezone test",
                "slug": "timezone-test",
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "Body",
                "status": Post.Status.PUBLISHED,
                "schedule_publish_at": "2026-02-19T19:40",
                "client_timezone": "Africa/Lagos",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)

        post = form.save(commit=False)
        post.author = self.author
        post.save()

        expected_utc = datetime(2026, 2, 19, 19, 40, tzinfo=ZoneInfo("Africa/Lagos")).astimezone(dt_timezone.utc)
        self.assertEqual(post.published_at, expected_utc)

    def test_markdown_mode_requires_body(self):
        form = PostForm(
            data={
                "title": "Body required",
                "slug": "body-required",
                "summary": "Summary",
                "content_mode": "markdown",
                "body_markdown": "",
                "status": Post.Status.DRAFT,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("body_markdown", form.errors)

    def test_document_mode_can_generate_article_from_docx(self):
        post = Post.objects.create(
            author=self.author,
            title="Docx source",
            slug="docx-source",
            summary="Summary",
            content_mode=Post.ContentMode.DOCUMENT,
            body_markdown="",
            status=Post.Status.DRAFT,
        )

        docx_bytes = self._build_minimal_docx_bytes("Hello from docx\\nSecond paragraph")
        uploaded = SimpleUploadedFile(
            "sample.docx",
            docx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        attachment = PostAttachment.objects.create(post=post, file=uploaded)

        self.assertTrue(attachment.extracted_text)
        self.assertTrue(post.sync_body_from_latest_attachment())
        post.refresh_from_db()
        self.assertIn("Hello from docx", post.body_markdown)
        self.assertIn("<p>", post.body_html)

    def test_plain_text_to_markdown_structures_headings_and_paragraphs(self):
        raw = (
            "Contents\n"
            "Chapter 1: Initial Set Up 6\n"
            "Introduction 1\n"
            "\n"
            "Chapter 1: Initial Set Up\n"
            "This chapter covers how to configure your machine\n"
            "for Django development and success.\n"
        )
        markdown = plain_text_to_markdown(raw)
        self.assertIn("## Chapter 1: Initial Set Up", markdown)
        self.assertIn(
            "This chapter covers how to configure your machine for Django development and success.",
            markdown,
        )
        self.assertNotIn("Contents", markdown)

    def test_plain_text_to_markdown_detects_code_blocks(self):
        raw = (
            "Contents\n"
            "Chapter 1: Initial Set Up 6\n"
            "\n"
            "Chapter 1: Initial Set Up\n"
            "Code\n"
            "from django.test import SimpleTestCase\n"
            "print('Hello, World!')\n"
            "\n"
            "This chapter explains local setup.\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("```python", markdown)
        self.assertIn("from django.test import SimpleTestCase", markdown)
        self.assertIn("This chapter explains local setup.", markdown)

    def test_plain_text_to_markdown_trims_toc_like_heading_lead(self):
        raw = (
            "Contents\n"
            "Chapter 1: Initial Set Up 6\n"
            "\n"
            "Chapter 1: Initial Set Up\n"
            "The Command Line\n"
            "Install Python 3\n"
            "Text Editor\n"
            "\n"
            "Introduction\n"
            "Welcome to Django for Professionals. This chapter explains setup and workflow.\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("## Introduction", markdown)
        self.assertIn("Welcome to Django for Professionals.", markdown)
        self.assertNotIn("## The Command Line", markdown)

    def test_plain_text_to_markdown_does_not_mark_prose_with_print_as_code(self):
        raw = (
            "Contents\n"
            "Chapter 1: Initial Set Up 6\n"
            "\n"
            "Chapter 1: Initial Set Up\n"
            "Introduction\n"
            "For example, in the function below, the previous content is unchanged and the print() statement has been added.\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("print() statement has been added.", markdown)
        self.assertNotIn("```", markdown)

    def test_plain_text_to_markdown_normalizes_unicode_bullets_to_html_list(self):
        raw = (
            "Chapter 1: Initial Set Up\n"
            "Introduction\n"
            "• user authentication\n"
            "• testing\n"
        )
        markdown = plain_text_to_markdown(raw)
        self.assertIn("- user authentication", markdown)
        self.assertIn("- testing", markdown)

        html = render_markdown_to_safe_html(markdown)
        self.assertIn("<ul>", html)
        self.assertIn("<li>", html)
        self.assertIn("user authentication", html)

    def test_plain_text_to_markdown_drops_orphan_list_markers(self):
        raw = (
            "Chapter 2: Computer Hardware\n"
            "Basic Functions of a Computer System\n"
            "-\n"
            "1.\n"
            "2.\n"
            "Input - Accepting data\n"
            "-\n"
            "Storage - Saving data and results\n"
        )
        markdown = plain_text_to_markdown(raw)

        self.assertNotIn("\n-\n", markdown)
        self.assertNotIn("\n1.\n", markdown)
        self.assertNotIn("\n2.\n", markdown)
        self.assertIn("Input - Accepting data", markdown)
        self.assertIn("Storage - Saving data and results", markdown)

    def test_plain_text_to_markdown_detects_longer_title_case_headings(self):
        raw = (
            "Chapter 2: Computer Hardware\n"
            "Basic Functions of a Computer System\n"
            "Input and output are key operations in every machine.\n"
        )
        markdown = plain_text_to_markdown(raw)
        self.assertIn("## Basic Functions of a Computer System", markdown)

    def test_plain_text_to_markdown_pairs_split_unicode_bullets_with_following_lines(self):
        raw = (
            "Chapter 3: Architecture\n"
            "Main Components\n"
            "•\n"
            "Input Devices\n"
            "•\n"
            "Output Devices\n"
            "Page 7 of 19\n"
            "COMPUTER ARCHITECTURE (NCC 315 & AIT 311)\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("- Input Devices", markdown)
        self.assertIn("- Output Devices", markdown)
        self.assertNotIn("## Input Devices", markdown)
        self.assertNotIn("## Output Devices", markdown)
        self.assertNotIn("Page 7 of 19", markdown)
        self.assertNotIn("COMPUTER ARCHITECTURE (NCC 315 & AIT 311)", markdown)

    def test_plain_text_to_markdown_expands_multiple_split_bullet_markers(self):
        raw = (
            "Chapter 3: Architecture\n"
            "Main Components\n"
            "•\n"
            "•\n"
            "•\n"
            "\n"
            "CPU\n"
            "Low cost of implementation\n"
            "Flexible for general-purpose computing\n"
            "Limitations\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("- CPU", markdown)
        self.assertIn("- Low cost of implementation", markdown)
        self.assertIn("- Flexible for general-purpose computing", markdown)
        self.assertNotIn("## CPU", markdown)

    def test_plain_text_to_markdown_converts_summary_levels_grid_to_table(self):
        raw = (
            "Chapter 4: Levels\n"
            "Summary of Levels\n"
            "Level\n"
            "Application\n"
            "Programming\n"
            "ISA\n"
            "Description\n"
            "End-user programs\n"
            "High-level languages\n"
            "Machine instructions\n"
        )

        markdown = plain_text_to_markdown(raw)
        self.assertIn("| Level | Description |", markdown)
        self.assertIn("| Application | End-user programs |", markdown)
        self.assertIn("| Programming | High-level languages |", markdown)
        self.assertIn("| ISA | Machine instructions |", markdown)
        self.assertNotIn("## Application", markdown)

    @staticmethod
    def _build_minimal_docx_bytes(text: str) -> bytes:
        """Build a tiny valid DOCX payload for parser regression tests."""
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        )
        rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'
        )
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{''.join(f'<w:p><w:r><w:t>{line}</w:t></w:r></w:p>' for line in text.splitlines())}</w:body>"
            "</w:document>"
        )

        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", content_types)
            archive.writestr("_rels/.rels", rels)
            archive.writestr("word/document.xml", doc_xml)
        return buffer.getvalue()


class DocumentReaderPaginationTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="reader_author",
            email="reader@author.com",
            password="pass1234",
            role="editor",
        )
        self.post = Post.objects.create(
            author=self.author,
            title="Long document post",
            slug="long-document-post",
            summary="Reader pagination test",
            content_mode=Post.ContentMode.DOCUMENT,
            body_markdown=self._build_long_markdown(),
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(minutes=1),
        )

    def test_split_markdown_for_reader_creates_multiple_pages(self):
        pages = split_markdown_for_reader(self.post.body_markdown, target_words=320, min_words=120)
        self.assertGreaterEqual(len(pages), 2)
        self.assertIn("## Section 1", pages[0])
        self.assertIn("## Section 2", pages[1])

    def test_post_detail_uses_requested_document_page(self):
        response = self.client.get(
            reverse("publishing:detail", kwargs={"slug": self.post.slug}),
            {"doc_page": 2},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["doc_page_obj"])
        self.assertEqual(response.context["doc_page_obj"].number, 2)
        self.assertIn("Section 2", response.context["post_body_html"])
        self.assertNotIn("Section 1", response.context["post_body_html"])

    def test_compact_doc_page_links_insert_gaps_for_long_docs(self):
        labels = [f"Chapter {index}" for index in range(1, 21)]
        links = _build_compact_doc_page_links(total_pages=20, current_page=10, labels=labels)

        self.assertEqual(links[0]["number"], 1)
        self.assertEqual(links[-1]["number"], 20)
        self.assertTrue(any(item.get("is_gap") for item in links))
        shown_numbers = [item["number"] for item in links if not item.get("is_gap")]
        self.assertIn(10, shown_numbers)

    @staticmethod
    def _build_long_markdown() -> str:
        sections = []
        for idx in range(1, 4):
            repeated = " ".join(["content"] * 350)
            sections.append(f"## Section {idx}\n\n{repeated}")
        return "\n\n".join(sections)


class DocumentExtractionLimitSettingsTests(TestCase):
    @override_settings(DOCUMENT_TEXT_MAX_CHARS=0)
    def test_document_text_cap_unlimited(self):
        from .utils import cap_document_text

        sample = "x" * 2000
        self.assertEqual(cap_document_text(sample), sample)

    @override_settings(DOCUMENT_TEXT_MAX_CHARS=100)
    def test_document_text_cap_applies_when_configured(self):
        from .utils import cap_document_text

        sample = "x" * 2000
        self.assertEqual(len(cap_document_text(sample)), 100)


class PostDetailViewCountTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="view_author",
            email="view_author@example.com",
            password="pass1234",
            role="editor",
        )
        self.post = Post.objects.create(
            author=self.author,
            title="View count sample",
            slug="view-count-sample",
            summary="Summary",
            body_markdown="Body text",
            status=Post.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(minutes=1),
        )

    def test_same_session_only_counts_single_view(self):
        url = reverse("publishing:detail", kwargs={"slug": self.post.slug})
        self.client.get(url)
        self.client.get(url)
        self.post.refresh_from_db()
        self.assertEqual(self.post.view_count, 1)

    def test_new_session_counts_additional_view(self):
        url = reverse("publishing:detail", kwargs={"slug": self.post.slug})
        self.client.get(url)

        fresh_client = self.client_class()
        fresh_client.get(url)

        self.post.refresh_from_db()
        self.assertEqual(self.post.view_count, 2)


class UploadLimitValidationTests(TestCase):
    @override_settings(DOCUMENT_UPLOAD_MAX_BYTES=10)
    def test_attachment_form_rejects_oversized_upload(self):
        uploaded = SimpleUploadedFile("big.pdf", b"x" * 11, content_type="application/pdf")
        form = PostAttachmentForm(data={}, files={"file": uploaded})
        self.assertFalse(form.is_valid())
        self.assertIn("Maximum allowed size", form.errors["file"][0])


class RandomizedSlugGenerationTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="slug_author",
            email="slug_author@example.com",
            password="pass1234",
            role="editor",
        )

    def test_post_auto_slug_uses_random_suffix(self):
        one = Post.objects.create(
            author=self.author,
            title="My Post Title",
            slug="",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )
        two = Post.objects.create(
            author=self.author,
            title="My Post Title",
            slug="",
            summary="Summary",
            body_markdown="Body",
            status=Post.Status.DRAFT,
        )

        self.assertRegex(one.slug, r"^my-post-title-[0-9a-f]{6}$")
        self.assertRegex(two.slug, r"^my-post-title-[0-9a-f]{6}$")
        self.assertNotEqual(one.slug, two.slug)

    def test_category_and_tag_auto_slugs_resolve_slugified_collisions(self):
        category_one = Category.objects.create(name="C", slug="")
        category_two = Category.objects.create(name="C!", slug="")
        tag_one = Tag.objects.create(name="D", slug="")
        tag_two = Tag.objects.create(name="D!", slug="")

        self.assertRegex(category_one.slug, r"^c-[0-9a-f]{6}$")
        self.assertRegex(category_two.slug, r"^c-[0-9a-f]{6}$")
        self.assertNotEqual(category_one.slug, category_two.slug)
        self.assertRegex(tag_one.slug, r"^d-[0-9a-f]{6}$")
        self.assertRegex(tag_two.slug, r"^d-[0-9a-f]{6}$")
        self.assertNotEqual(tag_one.slug, tag_two.slug)
