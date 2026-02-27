"""Account views for authentication and user profile."""

from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView

from interactions.models import Bookmark, Comment, Like

from .forms import ProfileUpdateForm, SignUpForm


class UserLoginView(LoginView):
    """Wrap Django's login view to keep URL naming consistent."""

    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        user = self.request.user
        if user.can_access_dashboard():
            return reverse_lazy("dashboard:overview")
        return reverse_lazy("core:home")


class SignUpView(CreateView):
    """Public registration for reader accounts."""

    form_class = SignUpForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            if request.user.can_access_dashboard():
                return redirect("dashboard:overview")
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)


class ProfileView(LoginRequiredMixin, TemplateView):
    """Display liked posts and authored comments for current user."""

    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["liked_posts"] = (
            Like.objects.filter(user=user)
            .select_related("post")
            .order_by("-created_at")
        )
        context["comments"] = (
            Comment.objects.filter(user=user)
            .select_related("post")
            .order_by("-created_at")
        )
        context["bookmarks"] = (
            Bookmark.objects.filter(user=user)
            .select_related("post")
            .order_by("-created_at")
        )
        return context


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Update profile data for the authenticated user."""

    form_class = ProfileUpdateForm
    template_name = "accounts/profile_edit.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self):
        return self.request.user
