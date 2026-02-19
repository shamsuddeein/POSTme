"""Reusable role-based guards for class and function views."""

from __future__ import annotations

from collections.abc import Iterable
from functools import wraps

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse


class RoleRequiredMixin(LoginRequiredMixin):
    """Restrict access to authenticated users with allowed roles."""

    allowed_roles: Iterable[str] = ()

    def dispatch(self, request: HttpRequest, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.role not in set(self.allowed_roles):
            raise PermissionDenied("You do not have permission to access this page.")
        return super().dispatch(request, *args, **kwargs)


class DashboardAccessMixin(RoleRequiredMixin):
    """Allow all platform roles into dashboard entry areas."""

    allowed_roles = ("owner", "editor", "moderator", "reader")


class OwnerOnlyMixin(RoleRequiredMixin):
    """Owner-only guard for sensitive management pages."""

    allowed_roles = ("owner",)


class EditorAccessMixin(RoleRequiredMixin):
    """Allow owner/editor for editorial management flows."""

    allowed_roles = ("owner", "editor")


class AuthorAccessMixin(RoleRequiredMixin):
    """Allow owner/editor/reader for post authoring flows."""

    allowed_roles = ("owner", "editor", "reader")


class ModeratorAccessMixin(RoleRequiredMixin):
    """Allow owner/moderator for moderation flows."""

    allowed_roles = ("owner", "moderator")


def role_required(*roles: str):
    """Function view decorator variant of role checks."""

    role_set = set(roles)

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:
            if not request.user.is_authenticated:
                raise PermissionDenied("Authentication required.")
            if request.user.role not in role_set:
                raise PermissionDenied("Insufficient permissions.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
