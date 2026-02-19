"""Core forms shared across dashboard pages."""

from __future__ import annotations

from django import forms

from .models import SiteSettings


class SiteSettingsForm(forms.ModelForm):
    """Update form for theme and homepage branding settings."""

    class Meta:
        model = SiteSettings
        fields = (
            "site_name",
            "logo",
            "primary_color",
            "default_theme",
            "footer_text",
            "hero_text",
        )
        widgets = {
            "site_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "POSTme"}),
            "logo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "primary_color": forms.TextInput(attrs={"type": "color", "class": "form-control form-control-color"}),
            "default_theme": forms.Select(attrs={"class": "form-select"}),
            "footer_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Built with POSTme"}),
            "hero_text": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
        }
