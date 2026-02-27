"""Publishing models for articles, taxonomy, and file attachments."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.text import slugify

from .utils import (
    cap_document_text,
    extract_docx_text,
    extract_pdf_text,
    plain_text_to_markdown,
    render_markdown_to_safe_html,
)

HOME_FEATURED_POST_IDS_CACHE_KEY = "home_featured_post_ids"


def attachment_upload_path(instance, filename: str) -> str:
    """Generate short, collision-resistant attachment paths.

    Raw user filenames can easily exceed Django's default FileField max path
    length. This keeps names bounded while preserving extension.
    """
    suffix = Path(filename).suffix.lower()
    stem = slugify(Path(filename).stem) or "attachment"
    safe_stem = stem[:70]
    unique_suffix = uuid4().hex[:10]
    return f"attachments/{timezone.now():%Y/%m}/{safe_stem}-{unique_suffix}{suffix}"


def build_randomized_slug(source: str, fallback: str, max_length: int) -> str:
    """Build a short, collision-resistant slug without query loops.

    A random suffix avoids race-condition windows caused by
    check-then-save slug loops under concurrent writes.
    """
    token = uuid4().hex[:6]
    base = slugify(source) or fallback

    # Reserve space for "-{token}".
    headroom = max(1, max_length - (len(token) + 1))
    trimmed = base[:headroom].strip("-") or fallback[:headroom] or "item"
    return f"{trimmed}-{token}"


class Category(models.Model):
    """Post grouping taxonomy for topical browsing."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            max_length = self._meta.get_field("slug").max_length
            self.slug = build_randomized_slug(self.name, "category", max_length)
        super().save(*args, **kwargs)


class Tag(models.Model):
    """Flexible labels for fine-grained article discovery."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            max_length = self._meta.get_field("slug").max_length
            self.slug = build_randomized_slug(self.name, "tag", max_length)
        super().save(*args, **kwargs)


class PostQuerySet(models.QuerySet):
    """Common queryset shortcuts for frequently requested post states."""

    def published(self):
        return self.filter(status=Post.Status.PUBLISHED, published_at__lte=timezone.now())


class Post(models.Model):
    """Main article model rendered from markdown with optional file attachments."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    class ContentMode(models.TextChoices):
        MARKDOWN = "markdown", "Write manually (Markdown)"
        DOCUMENT = "document", "Upload document (PDF/DOCX to article)"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts")
    title = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True)
    summary = models.TextField(max_length=350)
    cover_image = models.ImageField(upload_to="covers/", blank=True, null=True)
    body_markdown = models.TextField(blank=True)
    # Cached HTML avoids repeated markdown conversion on every request.
    body_html = models.TextField(blank=True)
    content_mode = models.CharField(
        max_length=20,
        choices=ContentMode.choices,
        default=ContentMode.MARKDOWN,
    )
    categories = models.ManyToManyField(Category, related_name="posts", blank=True)
    tags = models.ManyToManyField(Tag, related_name="posts", blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    is_featured = models.BooleanField(default=False)
    published_at = models.DateTimeField(blank=True, null=True)
    view_count = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "published_at"]),
            models.Index(fields=["slug"]),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def reading_time_minutes(self) -> int:
        """Estimate reading time from markdown body length."""
        words = len(self.body_markdown.split())
        return max(1, round(words / 200))

    def save(self, *args, **kwargs):
        """Keep slug and sanitized HTML in sync before persisting."""
        if not self.slug:
            max_length = self._meta.get_field("slug").max_length
            self.slug = build_randomized_slug(self.title, "post", max_length)

        self.body_html = render_markdown_to_safe_html(self.body_markdown)

        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()

        super().save(*args, **kwargs)

    def sync_body_from_latest_attachment(self) -> bool:
        """Populate article body from the newest attachment text extraction.

        Returns True when content was generated, False when no readable
        extraction is available yet.
        """
        if self.content_mode != self.ContentMode.DOCUMENT:
            return False

        source = self.attachments.exclude(extracted_text="").order_by("-uploaded_at").first()
        if source is None:
            return False

        generated_markdown = plain_text_to_markdown(source.extracted_text)
        if not generated_markdown.strip():
            return False

        current_markdown = (self.body_markdown or "").strip()
        if current_markdown == generated_markdown.strip():
            return True

        self.body_markdown = generated_markdown
        self.body_html = render_markdown_to_safe_html(generated_markdown)
        self.save(update_fields=["body_markdown", "body_html", "updated_at"])
        return True


class PostAttachment(models.Model):
    """Supplementary files shown on article pages (PDF/DOCX)."""

    class AttachmentType(models.TextChoices):
        PDF = "pdf", "PDF"
        DOCX = "docx", "DOCX"
        OTHER = "other", "Other"

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(
        upload_to=attachment_upload_path,
        max_length=255,
        validators=[FileExtensionValidator(allowed_extensions=["pdf", "docx"])],
    )
    attachment_type = models.CharField(max_length=10, choices=AttachmentType.choices, default=AttachmentType.OTHER)
    extracted_text = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self) -> str:
        return f"{self.post.title} attachment"

    def _detect_type(self) -> str:
        suffix = Path(self.file.name).suffix.lower()
        if suffix == ".pdf":
            return self.AttachmentType.PDF
        if suffix == ".docx":
            return self.AttachmentType.DOCX
        return self.AttachmentType.OTHER

    def save(self, *args, **kwargs):
        """Infer attachment type and attempt safe document text extraction."""
        self.attachment_type = self._detect_type()
        if self.attachment_type in {self.AttachmentType.DOCX, self.AttachmentType.PDF} and self.file:
            try:
                self.file.seek(0)
                content = self.file.read()
                if self.attachment_type == self.AttachmentType.DOCX:
                    extracted = extract_docx_text(content)
                else:
                    extracted = extract_pdf_text(content)
                self.extracted_text = cap_document_text(extracted)
                self.file.seek(0)
            except OSError:
                self.extracted_text = ""
        elif self.attachment_type == self.AttachmentType.OTHER:
            self.extracted_text = ""
        super().save(*args, **kwargs)


@receiver(post_save, sender=Post)
@receiver(post_delete, sender=Post)
def clear_home_featured_cache(*args, **kwargs):
    """Keep homepage featured cards in sync with post updates/deletions."""
    cache.delete(HOME_FEATURED_POST_IDS_CACHE_KEY)
