"""
Secure first-administrator provisioning.

Credentials come from INITIAL_ADMIN_EMAIL / INITIAL_ADMIN_PASSWORD environment variables
(e.g. a one-off Render shell) or an interactive prompt. Nothing is hard-coded, and the
command refuses to run once any administrator exists.
"""

import getpass
import os

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = "Create the first administrator account (only if none exists)."

    def handle(self, *args, **opts):
        if User.objects.filter(role=Role.ADMIN).exists():
            raise CommandError("An administrator already exists. Manage further admins in the app.")

        email = os.environ.get("INITIAL_ADMIN_EMAIL") or input("Admin email: ").strip()
        password = os.environ.get("INITIAL_ADMIN_PASSWORD")
        if not password:
            password = getpass.getpass("Admin password: ")
            if password != getpass.getpass("Repeat password: "):
                raise CommandError("Passwords do not match.")

        try:
            password_validation.validate_password(password, User(email=email))
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

        User.objects.create_superuser(email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Administrator {email} created. "
                                             "Remove INITIAL_ADMIN_PASSWORD from the environment now."))
