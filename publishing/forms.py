"""Forms for managing posts and taxonomy."""

from __future__ import annotations

from zoneinfo import ZoneInfo
from zoneinfo import ZoneInfoNotFoundError

from django import forms
from django.conf import settings
from django.utils import timezone

from .models import Category, Post, PostAttachment, Tag


class PostForm(forms.ModelForm):
    """Dashboard post editor with scheduling support."""

    client_timezone = forms.CharField(required=False, widget=forms.HiddenInput())

    schedule_publish_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        help_text="Optional future time for scheduled publishing.",
    )

    class Meta:
        model = Post
        fields = (
            "title",
            "slug",
            "summary",
            "cover_image",
            "content_mode",
            "body_markdown",
            "categories",
            "tags",
            "status",
            "is_featured",
        )
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "slug": forms.TextInput(attrs={"class": "form-control"}),
            "summary": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "content_mode": forms.Select(attrs={"class": "form-select"}),
            "body_markdown": forms.Textarea(
                attrs={
                    "class": "form-control markdown-editor",
                    "rows": 16,
                    "placeholder": "Write Markdown content here...",
                }
            ),
            "categories": forms.SelectMultiple(attrs={"class": "form-select"}),
            "tags": forms.SelectMultiple(attrs={"class": "form-select"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categories"].queryset = Category.objects.all().order_by("name")
        self.fields["tags"].queryset = Tag.objects.all().order_by("name")

    def clean_schedule_publish_at(self):
        value = self.cleaned_data.get("schedule_publish_at")
        timezone_name = (self.cleaned_data.get("client_timezone") or "").strip()
        if value and timezone_name:
            try:
                client_tz = ZoneInfo(timezone_name)
                # Reinterpret the submitted clock time in browser timezone.
                if timezone.is_aware(value):
                    submitted_wall_time = timezone.make_naive(value, timezone.get_current_timezone())
                else:
                    submitted_wall_time = value
                value = submitted_wall_time.replace(tzinfo=client_tz)
            except ZoneInfoNotFoundError:
                if timezone.is_naive(value):
                    value = timezone.make_aware(value)
        elif value and timezone.is_naive(value):
            value = timezone.make_aware(value)
        return value

    def clean(self):
        cleaned_data = super().clean()
        content_mode = cleaned_data.get("content_mode")
        body_markdown = (cleaned_data.get("body_markdown") or "").strip()

        if content_mode == Post.ContentMode.MARKDOWN and not body_markdown:
            self.add_error("body_markdown", "Body content is required for Markdown posting.")

        return cleaned_data

    def save(self, commit=True):
        post: Post = super().save(commit=False)
        schedule_at = self.cleaned_data.get("schedule_publish_at")
        if post.status == Post.Status.PUBLISHED:
            post.published_at = schedule_at or post.published_at or timezone.now()
        if commit:
            post.save()
            self.save_m2m()
        return post


class PostAttachmentForm(forms.ModelForm):
    """Simple attachment upload form."""

    class Meta:
        model = PostAttachment
        fields = ("file",)
        widgets = {
            "file": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["file"].required = False

    def clean_file(self):
        """Reject oversized uploads early to keep requests responsive."""
        uploaded_file = self.cleaned_data.get("file")
        if not uploaded_file:
            return uploaded_file

        max_bytes = int(getattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 20 * 1024 * 1024))
        if uploaded_file.size > max_bytes:
            max_mb = max_bytes / (1024 * 1024)
            raise forms.ValidationError(f"File too large. Maximum allowed size is {max_mb:g} MB.")
        return uploaded_file


class CategoryForm(forms.ModelForm):
    """Manage category taxonomy."""

    class Meta:
        model = Category
        fields = ("name", "slug", "description")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "slug": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class TagForm(forms.ModelForm):
    """Manage tags taxonomy."""

    class Meta:
        model = Tag
        fields = ("name", "slug")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "slug": forms.TextInput(attrs={"class": "form-control"}),
        }
