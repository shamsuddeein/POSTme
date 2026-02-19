"""Core shared models including site-wide settings and audit logging."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.db import models


class SiteSettings(models.Model):
    """Singleton-style site settings editable from the custom dashboard."""

    class Theme(models.TextChoices):
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"

    site_name = models.CharField(max_length=120, default="POSTme")
    logo = models.ImageField(upload_to="branding/", blank=True, null=True)
    primary_color = models.CharField(max_length=7, default="#0d6efd")
    default_theme = models.CharField(max_length=10, choices=Theme.choices, default=Theme.LIGHT)
    footer_text = models.CharField(max_length=255, default="Built with POSTme")
    hero_text = models.CharField(max_length=255, default="Publish beautiful long-form content from Markdown and files.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Site settings"

    def save(self, *args, **kwargs):
        """Always keep a single settings row and invalidate cache on write."""
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(settings.SITE_SETTINGS_CACHE_KEY)

    @classmethod
    def get_solo(cls) -> "SiteSettings":
        """Return cached singleton settings instance."""
        cache_key = settings.SITE_SETTINGS_CACHE_KEY
        cached = cache.get(cache_key)
        if cached:
            return cached
        obj, _ = cls.objects.get_or_create(pk=1)
        cache.set(cache_key, obj, 300)
        return obj


class AuditLog(models.Model):
    """Track dashboard moderation/content actions for accountability."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=120)
    target_model = models.CharField(max_length=80)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def action_label(self) -> str:
        """Human-readable action name for dashboard activity feeds."""
        return " ".join(chunk.capitalize() for chunk in self.action.split("_"))

    def __str__(self) -> str:
        return f"{self.action} on {self.target_model}:{self.target_id}"
