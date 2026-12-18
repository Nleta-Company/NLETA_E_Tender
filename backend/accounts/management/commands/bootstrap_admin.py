import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User


class Command(BaseCommand):
    help = 'Create the initial admin account from the BOOTSTRAP_ADMIN_* environment variables.'

    @transaction.atomic
    def handle(self, *args, **options):
        email = os.getenv('BOOTSTRAP_ADMIN_EMAIL', '').strip().casefold()
        password = os.getenv('BOOTSTRAP_ADMIN_PASSWORD', '')
        full_name = os.getenv('BOOTSTRAP_ADMIN_FULL_NAME', 'NLETA Administrator').strip()

        if not email or not password:
            raise CommandError('Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in the repository-root .env.')
        if not full_name:
            raise CommandError('BOOTSTRAP_ADMIN_FULL_NAME cannot be empty.')

        existing_user = User.objects.select_for_update().filter(email=email).first()
        if existing_user:
            if existing_user.is_superuser and existing_user.role == User.Role.ADMIN:
                self.stdout.write(self.style.SUCCESS('The configured admin account already exists; no changes made.'))
                return
            raise CommandError('That email belongs to an existing non-admin account; no changes were made.')

        try:
            validate_password(password, user=User(email=email, full_name=full_name))
        except ValidationError as exc:
            raise CommandError('The admin password is too weak: ' + ' '.join(exc.messages)) from exc

        User.objects.create_superuser(email=email, password=password, full_name=full_name)
        self.stdout.write(self.style.SUCCESS(f'Created admin account for {email}.'))
