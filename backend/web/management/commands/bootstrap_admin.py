"""Create initial deployment accounts without exposing passwords."""
import os
from pathlib import Path
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from web.models.user import UserProfile


class Command(BaseCommand):
    help = 'Create an admin or ordinary demo user with an owner-only credential file.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='admin')
        parser.add_argument('--regular-user', action='store_true', help='Create an ordinary user, not an administrator')
        parser.add_argument('--credentials-file')

    def handle(self, *args, **options):
        username = options['username'].strip()
        is_admin = not options['regular_user']
        if not username:
            raise CommandError('Administrator username cannot be empty.')
        users = get_user_model()
        existing = users.objects.filter(username=username).first()
        if existing:
            if is_admin and not (existing.is_staff and existing.is_superuser):
                raise CommandError('Username is already in use; choose a different admin username.')
            if not is_admin and (existing.is_staff or existing.is_superuser):
                raise CommandError('Username belongs to an administrator; choose a different demo username.')
            UserProfile.objects.get_or_create(user=existing)
            self.stdout.write('Account already exists; password and permissions were not changed.')
            return

        credential_file = options['credentials_file'] or (
            Path.home() / '.config/aifriends' /
            ('admin-credentials.txt' if is_admin else 'demo-credentials.txt'))
        destination = Path(credential_file).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        password = secrets.token_urlsafe(24)
        # Never overwrite a credential file that might belong to an existing admin.
        try:
            descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise CommandError('Credential file already exists; inspect it before retrying.') from exc
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
                handle.write(f'Username: {username}\nPassword: {password}\n')
                handle.write(f'Role: {"administrator" if is_admin else "ordinary user"}\n')
                handle.write('Sign in: https://app8156.acapp.acwing.com.cn/login/\n')
                handle.write('Django admin: https://app8156.acapp.acwing.com.cn/admin/\n')
                handle.write('Keep this file private. Do not send it in chat or commit it to Git.\n')
            with transaction.atomic():
                create = users.objects.create_superuser if is_admin else users.objects.create_user
                user = create(username=username, email='', password=password)
                UserProfile.objects.create(user=user)
        except Exception:
            # This invocation created the file exclusively, so cleanup cannot
            # remove a pre-existing administrator's credential file.
            destination.unlink(missing_ok=True)
            raise
        self.stdout.write(f'Account {username} created. Password is only in {destination}.')
