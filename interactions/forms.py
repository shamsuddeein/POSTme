"""Forms and validators for user interactions."""

from __future__ import annotations

import re

from django import forms
from django.conf import settings

from .models import Comment

LINK_PATTERN = re.compile(r"https?://", re.IGNORECASE)


def contains_profanity(text: str) -> bool:
    """Basic profanity hook; replace with a richer service if needed."""
    normalized = text.lower()
    return any(word in normalized for word in settings.PROFANITY_WORDS)


def count_links(text: str) -> int:
    """Count explicit HTTP/HTTPS links for anti-spam heuristics."""
    return len(LINK_PATTERN.findall(text))


class CommentForm(forms.ModelForm):
    """Validated comment form with one-level reply support."""

    parent_id = forms.IntegerField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Comment
        fields = ("body",)
        widgets = {
            "body": forms.Textarea(attrs={"class": "form-control", "rows": 4, "maxlength": 1500}),
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Comment cannot be empty.")
        return body
