"""User account models and role helpers."""

from __future__ import annotations

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user with explicit role support for server-side permission checks."""

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        EDITOR = "editor", "Editor"
        MODERATOR = "moderator", "Moderator"
        READER = "reader", "Reader"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.READER)
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)

    REQUIRED_FIELDS = ["email"]

    @property
    def is_owner(self) -> bool:
        return self.role == self.Role.OWNER

    @property
    def is_editor(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.EDITOR}

    @property
    def is_moderator(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.MODERATOR}

    def can_access_dashboard(self) -> bool:
        """All authenticated roles can access dashboard entry points."""
        return self.role in {self.Role.OWNER, self.Role.EDITOR, self.Role.MODERATOR, self.Role.READER}
