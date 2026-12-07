from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .forms import MAX_PROFILES
from .models import (
    Brand, CompatibilityCheck, KeyboardLayout, KeyboardProfile, KeyDefinition,
    KeycapProfile, KeycapSet, KeycapSetContent, LayoutKeyRequirement, Material,
    StemType,
)

User = get_user_model()


class BaseCase(TestCase):
    """Shared fixtures: two members, one admin and a tiny catalog."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", "alice@x.com", "pass12345!", display_name="Alice")
        cls.bob = User.objects.create_user("bob", "bob@x.com", "pass12345!", display_name="Bob")
        cls.admin = User.objects.create_user(
            "boss", "boss@x.com", "pass12345!", display_name="Boss", role="admin")

        cls.mx = StemType.objects.create(name="MX cross")
        cls.choc = StemType.objects.create(name="Choc v1")
        cls.layout = KeyboardLayout.objects.create(
            name="ANSI 60%", layout_standard="ANSI", board_size="60%", spacebar_size_u=Decimal("6.25"))
        cls.key_1u = KeyDefinition.objects.create(legend_code="KEY_1U", display_name="1u", key_size_u=Decimal("1"))
        cls.key_space = KeyDefinition.objects.create(
            legend_code="SPACE", display_name="Spacebar", key_size_u=Decimal("6.25"))
        LayoutKeyRequirement.objects.create(layout=cls.layout, key_def=cls.key_1u, required_qty=60)
        LayoutKeyRequirement.objects.create(layout=cls.layout, key_def=cls.key_space, required_qty=1)

        cls.brand = Brand.objects.create(name="TestBrand")
        cls.material = Material.objects.create(name="PBT")
        cls.cherry = KeycapProfile.objects.create(name="Cherry", height_class="standard")
        cls.set_full = cls._make_set("Full Kit", cls.mx, {cls.key_1u: 100, cls.key_space: 1})
        cls.set_short = cls._make_set("Short Kit", cls.mx, {cls.key_1u: 40, cls.key_space: 1})
        cls.set_choc = cls._make_set("Choc Kit", cls.choc, {cls.key_1u: 100, cls.key_space: 1})
        cls.set_pending = cls._make_set("Pending Kit", cls.mx, {cls.key_1u: 100, cls.key_space: 1},
                                        status="pending")

        cls.alice_board = cls._make_board(cls.alice, "Alice 60")
        cls.bob_board = cls._make_board(cls.bob, "Bob 60")

    @classmethod
    def _make_set(cls, name, stem, contents, status="approved"):
        keycap_set = KeycapSet.objects.create(
            name=name, brand=cls.brand, keycap_profile=cls.cherry, material=cls.material,
            stem_type=stem, verification_status=status)
        for key, qty in contents.items():
            KeycapSetContent.objects.create(keycap_set=keycap_set, key_def=key, quantity=qty)
        return keycap_set

    @classmethod
    def _make_board(cls, user, name):
        return KeyboardProfile.objects.create(
            user=user, layout=cls.layout, stem_type=cls.mx, profile_name=name,
            mounting_style="tray", socket_type="hot-swap", form_factor="standard")

    def board_payload(self, **overrides):
        data = {
            "profile_name": "New board", "layout": self.layout.pk, "stem_type": self.mx.pk,
            "mounting_style": "gasket", "socket_type": "soldered", "form_factor": "standard",
        }
        data.update(overrides)
        return data

    def login(self, user):
        self.client.force_login(user)


class CoreFeatureValidInputTests(BaseCase):
    def test_valid_board_is_saved_and_redirects(self):
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload())
        self.assertRedirects(response, reverse("profile_list"))
        self.assertTrue(KeyboardProfile.objects.filter(user=self.alice, profile_name="New board").exists())

    def test_check_compatible_when_stem_height_and_keys_match(self):
        self.login(self.alice)
        response = self.client.post(reverse("check_create"), {
            "profile": self.alice_board.pk, "keycap_set": self.set_full.pk})
        check = CompatibilityCheck.objects.get()
        self.assertRedirects(response, reverse("check_detail", args=[check.pk]))
        self.assertEqual(check.result, "compatible")

    def test_check_partial_lists_missing_keys(self):
        self.login(self.alice)
        self.client.post(reverse("check_create"), {
            "profile": self.alice_board.pk, "keycap_set": self.set_short.pk})
        check = CompatibilityCheck.objects.get()
        self.assertEqual(check.result, "partial")
        missing = check.missing_keys.get()
        self.assertEqual((missing.required_qty, missing.available_qty, missing.short_by), (60, 40, 20))

    def test_check_incompatible_on_stem_mismatch(self):
        self.login(self.alice)
        self.client.post(reverse("check_create"), {
            "profile": self.alice_board.pk, "keycap_set": self.set_choc.pk})
        check = CompatibilityCheck.objects.get()
        self.assertEqual(check.result, "incompatible")
        self.assertEqual(check.findings.get().reason_code, "STEM_MISMATCH")


class CoreFeatureInvalidInputTests(BaseCase):
    def test_board_name_too_short_is_rejected(self):
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload(profile_name="x"))
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "profile_name", "Board name must be at least 2 characters.")
        self.assertFalse(KeyboardProfile.objects.filter(profile_name="x").exists())

    def test_whitespace_only_board_name_is_rejected(self):
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload(profile_name="    "))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(KeyboardProfile.objects.filter(user=self.alice).count(), 1)

    def test_duplicate_board_name_is_rejected_case_insensitively(self):
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload(profile_name="alice 60"))
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "profile_name", "You already have a board with this name.")

    def test_same_name_allowed_for_different_users(self):
        self.login(self.bob)
        response = self.client.post(reverse("profile_create"), self.board_payload(profile_name="Alice 60"))
        self.assertRedirects(response, reverse("profile_list"))

    def test_board_limit_is_enforced(self):
        for i in range(MAX_PROFILES - 1):
            self._make_board(self.alice, f"Extra {i}")
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload(profile_name="One too many"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(KeyboardProfile.objects.filter(user=self.alice).count(), MAX_PROFILES)

    def test_invalid_choice_values_are_rejected(self):
        self.login(self.alice)
        response = self.client.post(reverse("profile_create"), self.board_payload(
            mounting_style="duct-tape", layout=99999))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(KeyboardProfile.objects.filter(profile_name="New board").exists())

    def test_check_with_missing_fields_creates_nothing(self):
        self.login(self.alice)
        response = self.client.post(reverse("check_create"), {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompatibilityCheck.objects.count(), 0)

    def test_pending_keycap_set_cannot_be_checked(self):
        self.login(self.alice)
        response = self.client.post(reverse("check_create"), {
            "profile": self.alice_board.pk, "keycap_set": self.set_pending.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompatibilityCheck.objects.count(), 0)


class LoginRequiredTests(BaseCase):
    def test_every_feature_url_redirects_anonymous_users_to_login(self):
        check = CompatibilityCheck.objects.create(
            profile=self.alice_board, keycap_set=self.set_full, result="compatible")
        urls = [
            reverse("profile_list"), reverse("profile_create"),
            reverse("profile_edit", args=[self.alice_board.pk]),
            reverse("profile_delete", args=[self.alice_board.pk]),
            reverse("check_list"), reverse("check_create"),
            reverse("check_detail", args=[check.pk]), reverse("check_delete", args=[check.pk]),
            reverse("member_dashboard"), reverse("admin_dashboard"), reverse("profile"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response["Location"].startswith(reverse("login")))

    def test_anonymous_post_cannot_create_or_delete(self):
        self.client.post(reverse("profile_create"), self.board_payload())
        self.client.post(reverse("profile_delete", args=[self.alice_board.pk]))
        self.assertFalse(KeyboardProfile.objects.filter(profile_name="New board").exists())
        self.assertTrue(KeyboardProfile.objects.filter(pk=self.alice_board.pk).exists())


class BlockedAccessToOtherUsersRecordsTests(BaseCase):
    def setUp(self):
        self.bob_check = CompatibilityCheck.objects.create(
            profile=self.bob_board, keycap_set=self.set_full, result="compatible")
        self.login(self.alice)

    def test_cannot_edit_another_users_board(self):
        url = reverse("profile_edit", args=[self.bob_board.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, self.board_payload(profile_name="Hacked")).status_code, 404)
        self.bob_board.refresh_from_db()
        self.assertEqual(self.bob_board.profile_name, "Bob 60")

    def test_cannot_delete_another_users_board(self):
        response = self.client.post(reverse("profile_delete", args=[self.bob_board.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(KeyboardProfile.objects.filter(pk=self.bob_board.pk).exists())

    def test_cannot_view_or_delete_another_users_check(self):
        self.assertEqual(self.client.get(reverse("check_detail", args=[self.bob_check.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("check_delete", args=[self.bob_check.pk])).status_code, 404)
        self.assertTrue(CompatibilityCheck.objects.filter(pk=self.bob_check.pk).exists())

    def test_cannot_run_a_check_against_another_users_board(self):
        response = self.client.post(reverse("check_create"), {
            "profile": self.bob_board.pk, "keycap_set": self.set_full.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompatibilityCheck.objects.filter(profile=self.bob_board).count(), 1)  # only the fixture

    def test_history_only_lists_own_checks(self):
        response = self.client.get(reverse("check_list"))
        self.assertNotIn(self.bob_check, response.context["checks"])


class RoleAndMethodTests(BaseCase):
    def test_admin_gets_403_on_member_pages(self):
        self.login(self.admin)
        for name in ("profile_list", "profile_create", "check_list", "check_create", "member_dashboard"):
            with self.subTest(view=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_member_gets_403_on_admin_dashboard(self):
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

    def test_delete_requires_post_and_confirmation_page_does_not_delete(self):
        self.login(self.alice)
        response = self.client.get(reverse("profile_delete", args=[self.alice_board.pk]))
        self.assertEqual(response.status_code, 200)  # confirmation page only
        self.assertTrue(KeyboardProfile.objects.filter(pk=self.alice_board.pk).exists())
        self.client.post(reverse("profile_delete", args=[self.alice_board.pk]))
        self.assertFalse(KeyboardProfile.objects.filter(pk=self.alice_board.pk).exists())

    def test_post_without_csrf_token_is_rejected(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        response = strict.post(reverse("profile_create"), self.board_payload())
        self.assertEqual(response.status_code, 403)

    def test_unknown_ids_return_custom_404_not_a_crash(self):
        self.login(self.alice)
        for name in ("profile_edit", "profile_delete", "check_detail", "check_delete"):
            with self.subTest(view=name):
                response = self.client.get(reverse(name, args=[999999]))
                self.assertEqual(response.status_code, 404)
                self.assertTemplateUsed(response, "404.html")

    def test_unknown_url_uses_custom_404_page(self):
        response = self.client.get("/no/such/page/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")


class DataIntegrityTests(BaseCase):
    def test_deleting_a_board_removes_its_checks(self):
        CompatibilityCheck.objects.create(profile=self.alice_board, keycap_set=self.set_full, result="compatible")
        self.login(self.alice)
        self.client.post(reverse("profile_delete", args=[self.alice_board.pk]))
        self.assertEqual(CompatibilityCheck.objects.count(), 0)

    def test_database_blocks_case_variant_duplicate_board_names(self):
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            KeyboardProfile.objects.create(
                user=self.alice, layout=self.layout, stem_type=self.mx, profile_name="ALICE 60",
                mounting_style="tray", socket_type="hot-swap", form_factor="standard")

    def test_keycap_set_in_use_cannot_be_deleted(self):
        from django.db.models import ProtectedError
        CompatibilityCheck.objects.create(profile=self.alice_board, keycap_set=self.set_full, result="compatible")
        with self.assertRaises(ProtectedError):
            self.set_full.delete()
