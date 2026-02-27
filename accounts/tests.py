from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountAuthTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="pass1234",
            role="owner",
            bio="Building with Django every day.",
        )

    def test_login_with_email(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "owner@example.com", "password": "pass1234"},
            follow=True,
        )
        self.assertTrue(response.context["user"].is_authenticated)

    def test_owner_redirects_to_dashboard_after_login(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "owner", "password": "pass1234"},
        )
        self.assertRedirects(response, reverse("dashboard:overview"), fetch_redirect_response=False)

    def test_profile_page_shows_email_and_bio(self):
        self.client.login(username="owner", password="pass1234")
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "owner@example.com")
        self.assertContains(response, "Building with Django every day.")

    def test_authenticated_user_is_redirected_from_login_page(self):
        self.client.login(username="owner", password="pass1234")
        response = self.client.get(reverse("accounts:login"))
        self.assertRedirects(response, reverse("dashboard:overview"), fetch_redirect_response=False)

    def test_authenticated_user_is_redirected_from_signup_page(self):
        self.client.login(username="owner", password="pass1234")
        response = self.client.get(reverse("accounts:signup"))
        self.assertRedirects(response, reverse("dashboard:overview"), fetch_redirect_response=False)
