"""Deployment defaults must keep demo API access controlled."""
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.core.management import call_command
from django.core.management.base import CommandError
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from rest_framework.test import APIClient
import json
import os
import subprocess
import sys
from unittest.mock import Mock, patch
from django.test import SimpleTestCase


class RegistrationDeploymentTests(TestCase):
    @override_settings(ALLOW_REGISTRATION=False)
    def test_disabled_registration_does_not_create_accounts(self):
        client = APIClient()
        response = client.post('/api/user/register/', {
            'username': 'uninvited', 'password': 'test-only-credential',
        }, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username='uninvited').exists())

    @override_settings(ALLOW_REGISTRATION=True, DEBUG=False)
    def test_explicitly_enabled_registration_uses_secure_cookie(self):
        response = APIClient().post('/api/user/register/', {
            'username': 'test-registration', 'password': 'test-only-credential',
        }, format='json')
        self.assertEqual(response.json()['result'], 'success')
        self.assertTrue(response.cookies['refresh_token']['secure'])


class AdministratorBootstrapTests(TestCase):
    def test_demo_user_is_not_an_administrator(self):
        with TemporaryDirectory() as folder:
            credentials = Path(folder) / 'demo.txt'
            call_command('bootstrap_admin', username='yxm', regular_user=True,
                         credentials_file=str(credentials), stdout=StringIO())
            user = User.objects.get(username='yxm')
            password = credentials.read_text(encoding='utf-8').splitlines()[1].split(': ', 1)[1]
            self.assertFalse(user.is_staff or user.is_superuser)
            self.assertTrue(user.check_password(password))
            self.assertTrue(hasattr(user, 'userprofile'))
            call_command('bootstrap_admin', username='yxm', regular_user=True,
                         credentials_file=str(credentials), stdout=StringIO())
            user.refresh_from_db()
            self.assertTrue(user.check_password(password))

    def test_admin_has_frontend_profile_and_password_is_not_logged(self):
        with TemporaryDirectory() as folder:
            credentials = Path(folder) / 'admin.txt'
            output = StringIO()
            call_command('bootstrap_admin', credentials_file=str(credentials), stdout=output)
            user = User.objects.get(username='admin')
            password = credentials.read_text(encoding='utf-8').splitlines()[1].split(': ', 1)[1]
            self.assertTrue(user.is_staff and user.is_superuser)
            self.assertTrue(user.check_password(password))
            self.assertTrue(hasattr(user, 'userprofile'))
            self.assertNotIn(password, output.getvalue())
            call_command('bootstrap_admin', credentials_file=str(credentials), stdout=StringIO())
            user.refresh_from_db()
            self.assertTrue(user.check_password(password))

    def test_existing_normal_user_is_not_silently_promoted(self):
        User.objects.create_user('admin')
        with self.assertRaises(CommandError):
            call_command('bootstrap_admin', stdout=StringIO())
        self.assertFalse(User.objects.get(username='admin').is_staff)

    def test_existing_credentials_are_not_overwritten(self):
        with TemporaryDirectory() as folder:
            credentials = Path(folder) / 'admin.txt'
            credentials.touch()
            with self.assertRaises(CommandError):
                call_command('bootstrap_admin', credentials_file=str(credentials), stdout=StringIO())
            self.assertFalse(User.objects.exists())


class ContainerStorageTests(SimpleTestCase):
    def test_database_and_upload_paths_can_point_to_persistent_storage(self):
        with TemporaryDirectory() as folder:
            database = str(Path(folder) / 'database' / 'db.sqlite3')
            media = str(Path(folder) / 'uploads')
            env = dict(os.environ, DJANGO_DATABASE_PATH=database, DJANGO_MEDIA_ROOT=media)
            result = subprocess.run([
                sys.executable, '-c',
                'import json; from django.conf import settings; '
                'print(json.dumps([str(settings.DATABASES["default"]["NAME"]), '
                'str(settings.MEDIA_ROOT)]))',
            ], cwd=Path(__file__).resolve().parents[1], env=env,
                check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout.strip()), [database, media])

    @patch.dict(os.environ, {'KNOWLEDGE_STORAGE_PATH': '/persistent/knowledge'})
    def test_knowledge_search_opens_the_configured_persistent_store(self):
        from web.views.friend.message.chat.graph import ChatGraph

        with patch('web.views.friend.message.chat.graph.lancedb.connect') as connect, \
                patch('web.views.friend.message.chat.graph.CustomEmbeddings'), \
                patch('langchain_community.vectorstores.LanceDB') as vector_store:
            vector_store.return_value.similarity_search.return_value = [
                Mock(page_content='persistent knowledge'),
            ]
            knowledge_tool = ChatGraph.static_tools()[1]
            result = knowledge_tool.invoke({'query': 'test query'})
            connect.assert_called_once_with('/persistent/knowledge')
            vector_store.return_value.similarity_search.assert_called_once_with('test query', k=3)
            self.assertIn('persistent knowledge', result)
