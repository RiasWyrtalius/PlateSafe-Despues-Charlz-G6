"""Create the demo/test accounts and sample data for the deployed site.

Safe to run more than once: existing accounts and records are reused, and the
test passwords are reset so the accounts in the README always work.
Run seed_allergens and seed_rules first (build.sh does this).
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from allergens.models import Allergen, AllergenProfile, ProfileAllergen, Severity
from chefcards.models import ChefCard, ChefCardRule, PreparationRule
from chefcards.services import activate_card, sync_auto_rules

TEST_PASSWORD = "PlateSafe#2026"   # test-only password, listed in the README

ACCOUNTS = [
    # username, first, last, email, role
    ("diner_demo", "Dina", "Reyes", "diner.demo@platesafe.test", User.Role.DINER),
    ("kitchen_demo", "Kit", "Santos", "kitchen.demo@platesafe.test", User.Role.KITCHEN),
    ("diner_maria", "Maria", "Lopez", "maria.demo@platesafe.test", User.Role.DINER),
]

# username -> (allergens with severity, dietary notes, medical flags, cards)
SAMPLE_DATA = {
    "diner_demo": {
        "allergens": [("Peanuts", Severity.ANAPHYLACTIC), ("Shellfish", Severity.SEVERE), ("Milk", Severity.MILD)],
        "notes": "No peanut oil. Small amounts of butter in baked goods are fine.",
        "flags": "Carries an epinephrine auto-injector (EpiPen).",
        "cards": [
            # title, optional rule codes, note to the chef, activate?
            ("Dinner Out Card", ["SAUCES_ON_SIDE"], "Please confirm with me if any dish contains nuts.", True),
            ("Seafood Restaurant Card", ["NO_SHARED_SAUCES", "NO_SHARED_GARNISH"], "Shellfish broth is also unsafe.", False),
        ],
    },
    "diner_maria": {
        "allergens": [("Wheat / Gluten", Severity.SEVERE), ("Soy", Severity.MODERATE)],
        "notes": "Celiac: no gluten traces.",
        "flags": "",
        "cards": [("Celiac Card", ["SAUCES_ON_SIDE"], "Use gluten-free soy sauce substitutes only.", True)],
    },
}


class Command(BaseCommand):
    help = "Create one test account per role plus sample allergen profiles and Chef Cards."

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for username, first, last, email, role in ACCOUNTS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "email": email, "role": role},
            )
            user.set_password(TEST_PASSWORD)
            user.save()
            users[username] = user
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account: {username}")

        for username, data in SAMPLE_DATA.items():
            profile, _ = AllergenProfile.objects.get_or_create(user=users[username])
            profile.dietary_notes = data["notes"]
            profile.medical_flags = data["flags"]
            profile.save()

            for name, severity in data["allergens"]:
                allergen = Allergen.objects.filter(allergen_name=name, allergen_type=Allergen.Type.MAJOR).first()
                if allergen is None:
                    self.stdout.write(self.style.WARNING(f"Allergen '{name}' missing; run seed_allergens first."))
                    continue
                ProfileAllergen.objects.get_or_create(
                    profile=profile, allergen=allergen, defaults={"severity": severity}
                )

            for title, rule_codes, note, activate in data["cards"]:
                if profile.chef_cards.filter(card_title=title).exists():
                    continue
                card = ChefCard.objects.create(profile=profile, card_title=title, special_instructions=note)
                sync_auto_rules(card)
                for rule in PreparationRule.objects.filter(rule_code__in=rule_codes, is_active=True):
                    ChefCardRule.objects.get_or_create(card=card, rule=rule)
                if activate:
                    activate_card(card)

        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Test password for all demo accounts: {TEST_PASSWORD}"))
