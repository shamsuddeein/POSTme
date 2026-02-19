"""Dashboard-specific helper forms."""

from __future__ import annotations

from django import forms


class ModerationActionForm(forms.Form):
    """Simple action form for moderation queue controls."""

    action = forms.ChoiceField(
        choices=(
            ("approve", "Approve"),
            ("hide", "Hide"),
            ("delete", "Delete"),
        )
    )
