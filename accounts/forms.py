"""Forms for registration and profile updates."""

from __future__ import annotations

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class SignUpForm(UserCreationForm):
    """Create a standard reader account from the public site."""

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ("username", "email", "password1", "password2"):
            self.fields[field_name].widget.attrs.update({"class": "form-control"})


class ProfileUpdateForm(forms.ModelForm):
    """Allow users to update basic profile fields."""

    class Meta:
        model = User
        fields = ("email", "bio", "avatar")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update({"class": "form-control"})
        self.fields["bio"].widget.attrs.update({"class": "form-control", "rows": 4})
        self.fields["avatar"].widget.attrs.update({"class": "form-control"})
