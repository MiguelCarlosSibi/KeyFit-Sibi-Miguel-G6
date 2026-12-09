from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class StandardFeatureTests(TestCase):
    """Registration, login/logout, role-based dashboard and profile still work."""

    def setUp(self):
        self.member = User.objects.create_user("member1", "m@x.com", "pass12345!", display_name="Member")
        self.admin = User.objects.create_user("admin1", "a@x.com", "pass12345!", display_name="Admin", role="admin")

    def test_registration_creates_a_member_with_hashed_password(self):
        response = self.client.post(reverse("register"), {
            "username": "newuser", "display_name": "New", "email": "new@x.com",
            "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99"})
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="newuser")
        self.assertEqual(user.role, "member")
        self.assertNotEqual(user.password, "Str0ng-pass-99")

    def test_registration_rejects_duplicate_email_and_weak_password(self):
        response = self.client.post(reverse("register"), {
            "username": "other", "display_name": "O", "email": "M@X.com",
            "password1": "12345678", "password2": "12345678"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="other").exists())

    def test_login_and_role_based_redirects(self):
        self.assertTrue(self.client.login(username="member1", password="pass12345!"))
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("member_dashboard"))
        self.client.logout()
        self.client.login(username="admin1", password="pass12345!")
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("admin_dashboard"))

    def test_wrong_password_does_not_log_in(self):
        response = self.client.post(reverse("login"), {"username": "member1", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profile_requires_login_and_updates_own_details(self):
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)
        self.client.force_login(self.member)
        response = self.client.post(reverse("profile"), {"display_name": "Renamed", "email": "m@x.com"})
        self.assertRedirects(response, reverse("profile"))
        self.member.refresh_from_db()
        self.assertEqual(self.member.display_name, "Renamed")

    def test_profile_rejects_email_used_by_someone_else(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse("profile"), {"display_name": "M", "email": "a@x.com"})
        self.assertEqual(response.status_code, 200)
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "m@x.com")


class TestAccountCommandTests(TestCase):
    def test_command_creates_one_account_per_role_and_is_repeatable(self):
        from django.core.management import call_command
        call_command("create_test_accounts")
        call_command("create_test_accounts")  # running twice must not fail or duplicate
        self.assertEqual(User.objects.filter(role="member").count(), 1)
        self.assertEqual(User.objects.filter(role="admin").count(), 1)
        self.assertTrue(self.client.login(username="Miguel", password="miguel123123"))
        self.client.logout()
        self.assertTrue(self.client.login(username="miko", password="miko123123"))
