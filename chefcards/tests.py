"""PD3 automated tests for the core feature: Allergen Profile & Chef Card Builder.

Run with:  python manage.py test
Tests use a temporary in-memory SQLite database (see platesafe/settings.py),
so they never touch the Supabase data.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import resolve_url
from django.test import TestCase
from django.urls import reverse

from allergens.models import Allergen, AllergenProfile, ProfileAllergen, Severity
from chefcards.models import ChefCard, ChefCardRule, PreparationRule

User = get_user_model()


def make_user(username, **extra):
    user = User.objects.create_user(
        username=username, email=f"{username}@platesafe.test", password="PlateSafe2026!", **extra
    )
    profile, _ = AllergenProfile.objects.get_or_create(user=user)
    return user, profile


class ChefCardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.diner, cls.profile = make_user("diner_a")
        cls.other, cls.other_profile = make_user("diner_b")
        cls.empty, cls.empty_profile = make_user("diner_empty")
        cls.kitchen, _ = make_user("kitchen_k", is_staff=True)

        cls.peanut = Allergen.objects.create(allergen_name="Peanuts", allergen_type=Allergen.Type.MAJOR)
        ProfileAllergen.objects.create(profile=cls.profile, allergen=cls.peanut, severity=Severity.ANAPHYLACTIC)
        ProfileAllergen.objects.create(profile=cls.other_profile, allergen=cls.peanut, severity=Severity.MILD)

        cls.rule = PreparationRule.objects.create(
            rule_code="CLEAN_UTENSILS",
            rule_text="Use clean utensils.",
            rule_type=PreparationRule.RuleType.HANDLING,
            auto_min_severity=Severity.SEVERE,
        )
        cls.other_card = ChefCard.objects.create(profile=cls.other_profile, card_title="Other diner card")
        cls.other_card_rule = ChefCardRule.objects.create(card=cls.other_card, rule=cls.rule, is_auto_added=True)

    def setUp(self):
        self.card = ChefCard.objects.create(profile=self.profile, card_title="My dinner card")
        self.card_rule = ChefCardRule.objects.create(card=self.card, rule=self.rule, is_auto_added=True)

    def note_data(self, card_rule_pk, note):
        return {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(card_rule_pk),
            "form-0-custom_note": note,
        }

    # ---------- Login required ----------

    def test_card_list_requires_login(self):
        response = self.client.get(reverse("chefcards:list"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(resolve_url(settings.LOGIN_URL)))

    def test_create_post_requires_login(self):
        before = ChefCard.objects.count()
        response = self.client.post(reverse("chefcards:create"), {"card_title": "Sneaky card"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ChefCard.objects.count(), before)

    def test_allergen_profile_requires_login(self):
        response = self.client.get(reverse("allergens:profile"))
        self.assertEqual(response.status_code, 302)

    # ---------- Valid input ----------

    def test_valid_card_is_created_as_draft(self):
        self.client.force_login(self.diner)
        response = self.client.post(
            reverse("chefcards:create"),
            {"card_title": "Lunch card", "special_instructions": "Please no peanut oil."},
        )
        self.assertEqual(response.status_code, 302)
        card = ChefCard.objects.get(profile=self.profile, card_title="Lunch card")
        self.assertEqual(card.card_status, ChefCard.Status.DRAFT)

    def test_required_rule_is_added_automatically(self):
        """BR-14: Anaphylactic allergen -> the SEVERE rule is attached and locked."""
        self.client.force_login(self.diner)
        self.client.post(reverse("chefcards:create"), {"card_title": "Auto rule card", "special_instructions": ""})
        card = ChefCard.objects.get(profile=self.profile, card_title="Auto rule card")
        self.assertTrue(card.card_rules.filter(rule=self.rule, is_auto_added=True).exists())

    def test_valid_rule_note_is_saved(self):
        self.client.force_login(self.diner)
        response = self.client.post(
            reverse("chefcards:rule_notes", args=[self.card.pk]),
            self.note_data(self.card_rule.pk, "Use a fresh pan, please."),
        )
        self.assertEqual(response.status_code, 302)
        self.card_rule.refresh_from_db()
        self.assertEqual(self.card_rule.custom_note, "Use a fresh pan, please.")

    # ---------- Invalid input ----------

    def test_short_title_is_rejected(self):
        self.client.force_login(self.diner)
        before = ChefCard.objects.count()
        response = self.client.post(reverse("chefcards:create"), {"card_title": "ab", "special_instructions": ""})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ChefCard.objects.count(), before)

    def test_blank_title_is_rejected(self):
        self.client.force_login(self.diner)
        before = ChefCard.objects.count()
        response = self.client.post(reverse("chefcards:create"), {"card_title": "   ", "special_instructions": ""})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ChefCard.objects.count(), before)

    def test_card_needs_at_least_one_allergen(self):
        """BR-13: a diner with an empty allergen profile can't create a card."""
        self.client.force_login(self.empty)
        self.client.post(reverse("chefcards:create"), {"card_title": "Empty card", "special_instructions": ""})
        self.assertFalse(ChefCard.objects.filter(profile=self.empty_profile).exists())

    def test_rule_note_with_html_is_rejected(self):
        self.client.force_login(self.diner)
        response = self.client.post(
            reverse("chefcards:rule_notes", args=[self.card.pk]),
            self.note_data(self.card_rule.pk, "<script>alert(1)</script>"),
        )
        self.assertEqual(response.status_code, 200)
        self.card_rule.refresh_from_db()
        self.assertEqual(self.card_rule.custom_note, "")

    def test_activate_only_accepts_post(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:activate", args=[self.card.pk]))
        self.assertEqual(response.status_code, 405)

    # ---------- Business rules / data integrity ----------

    def test_activating_a_card_archives_the_previous_one(self):
        """BR-15: only one active card per diner."""
        self.client.force_login(self.diner)
        second = ChefCard.objects.create(profile=self.profile, card_title="Second card")
        self.client.post(reverse("chefcards:activate", args=[self.card.pk]))
        self.client.post(reverse("chefcards:activate", args=[second.pk]))
        self.card.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(self.card.card_status, ChefCard.Status.ARCHIVED)
        self.assertEqual(second.card_status, ChefCard.Status.ACTIVE)

    def test_database_allows_only_one_active_card(self):
        ChefCard.objects.create(profile=self.profile, card_title="Active one", card_status=ChefCard.Status.ACTIVE)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ChefCard.objects.create(
                    profile=self.profile, card_title="Active two", card_status=ChefCard.Status.ACTIVE
                )

    def test_database_blocks_duplicate_allergen_in_profile(self):
        """BR-07"""
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProfileAllergen.objects.create(profile=self.profile, allergen=self.peanut, severity=Severity.MILD)

    # ---------- Another user's records ----------

    def test_cannot_view_another_users_card(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:detail", args=[self.other_card.pk]))
        self.assertEqual(response.status_code, 404)

    def test_cannot_edit_another_users_card(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:edit", args=[self.other_card.pk]))
        self.assertEqual(response.status_code, 404)

    def test_cannot_delete_another_users_card(self):
        self.client.force_login(self.diner)
        response = self.client.post(reverse("chefcards:delete", args=[self.other_card.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(ChefCard.objects.filter(pk=self.other_card.pk).exists())

    def test_cannot_edit_notes_on_another_users_card(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:rule_notes", args=[self.other_card.pk]))
        self.assertEqual(response.status_code, 404)

    def test_tampered_rule_id_cannot_change_another_users_note(self):
        self.client.force_login(self.diner)
        self.client.post(
            reverse("chefcards:rule_notes", args=[self.card.pk]),
            self.note_data(self.other_card_rule.pk, "Hacked note"),
        )
        self.other_card_rule.refresh_from_db()
        self.assertEqual(self.other_card_rule.custom_note, "")

    # ---------- Roles ----------

    def test_diner_cannot_open_kitchen_page(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:all_cards"))
        self.assertNotEqual(response.status_code, 200)

    def test_kitchen_can_open_all_cards(self):
        self.client.force_login(self.kitchen)
        response = self.client.get(reverse("chefcards:all_cards"))
        self.assertEqual(response.status_code, 200)

    # ---------- Error handling ----------

    def test_unknown_id_shows_custom_404(self):
        self.client.force_login(self.diner)
        response = self.client.get(reverse("chefcards:detail", args=[999999]))
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")

    def test_delete_asks_for_confirmation_then_deletes_on_post(self):
        self.client.force_login(self.diner)
        url = reverse("chefcards:delete", args=[self.card.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(ChefCard.objects.filter(pk=self.card.pk).exists())
        self.client.post(url)
        self.assertFalse(ChefCard.objects.filter(pk=self.card.pk).exists())