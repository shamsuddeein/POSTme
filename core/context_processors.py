"""Template context processors for shared site-wide data."""

from __future__ import annotations

from .models import SiteSettings


def site_settings(request):
    """Expose site settings globally for branding/theme rendering."""
    return {"site_settings": SiteSettings.get_solo()}
