import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

# One test account per role. Passwords are TEST passwords only and can be
# overridden with TEST_MEMBER_PASSWORD / TEST_ADMIN_PASSWORD on the host.
ACCOUNTS = [
    ("Miguel", "miguel@example.com", "Miguel (Member)", "member", "TEST_MEMBER_PASSWORD", "miguel123123"),
    ("miko", "miko@example.com", "Miko (Admin)", "admin", "TEST_ADMIN_PASSWORD", "miko123123"),
]


class Command(BaseCommand):
    help = "Create or refresh one test account per role (safe to run on every deploy)."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        for username, email, display_name, role, env_name, default_pw in ACCOUNTS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "display_name": display_name, "role": role},
            )
            user.role = role
            user.set_password(os.getenv(env_name, default_pw))
            user.save()
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account: {username}")
