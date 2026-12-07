"""Real password hashing, authenticated APIs and access/refresh revocation."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from web.models.user import UserProfile

URL='/api/user/password/change/'
OLD='Original-pass-2026!'
NEW='Changed-pass-2026!'


class ChangePasswordTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner=User.objects.create_user('pw-owner',password=OLD)
        self.other=User.objects.create_user('pw-other',password=OLD,is_staff=True)
        UserProfile.objects.create(user=self.owner);UserProfile.objects.create(user=self.other)
        self.token=RefreshToken.for_user(self.owner)
        self.client=APIClient();self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(self.token.access_token))

    def change(self,**overrides):
        return self.client.post(URL,{'old_password':OLD,'new_password':NEW,'confirm_password':NEW,**overrides},format='json')

    def test_requires_authentication(self):
        self.assertEqual(APIClient().post(URL,{},format='json').status_code,401)

    def test_current_password_must_match(self):
        response=self.change(old_password='wrong-current-password')
        self.assertEqual(response.status_code,400)
        self.owner.refresh_from_db();self.assertTrue(self.owner.check_password(OLD))
        self.assertNotIn(NEW,str(response.data))

    def test_confirmation_must_match(self):
        self.assertEqual(self.change(confirm_password='Different-pass-2026!').status_code,400)
        self.owner.refresh_from_db();self.assertTrue(self.owner.check_password(OLD))

    def test_weak_passwords_are_rejected(self):
        for password in ['short','12345678','password','pw-owner']:
            with self.subTest(password=password):
                response=self.change(new_password=password,confirm_password=password)
                self.assertEqual(response.status_code,400)
        self.owner.refresh_from_db();self.assertTrue(self.owner.check_password(OLD))

    def test_reusing_current_password_is_rejected(self):
        self.assertEqual(self.change(new_password=OLD,confirm_password=OLD).status_code,400)

    def test_missing_and_oversized_fields_are_rejected(self):
        self.assertEqual(self.client.post(URL,{},format='json').status_code,400)
        self.assertEqual(self.change(new_password='x'*129,confirm_password='x'*129).status_code,400)

    def test_success_changes_only_self_and_clears_refresh_cookie(self):
        response=self.change(user_id=self.other.pk,is_staff=True)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['result'],'success')
        self.assertEqual(response.cookies['refresh_token']['max-age'],0)
        self.owner.refresh_from_db();self.other.refresh_from_db()
        self.assertTrue(self.owner.check_password(NEW));self.assertNotEqual(self.owner.password,NEW)
        self.assertFalse(self.owner.is_staff);self.assertTrue(self.other.check_password(OLD))

    def test_old_access_and_refresh_tokens_are_rejected_after_change(self):
        old_refresh=str(self.token)
        self.assertEqual(self.change().status_code,200)
        self.assertEqual(self.client.get('/api/user/getInfo/').status_code,401)
        client=APIClient();client.cookies['refresh_token']=old_refresh
        response=client.post('/api/user/refresh/')
        self.assertEqual(response.status_code,401)
        self.assertEqual(response.cookies['refresh_token']['max-age'],0)

    def test_new_password_login_and_refresh_work(self):
        self.assertEqual(self.change().status_code,200)
        client=APIClient()
        self.assertNotEqual(client.post('/api/user/login/',{'username':self.owner.username,'password':OLD},format='json').data['result'],'success')
        response=client.post('/api/user/login/',{'username':self.owner.username,'password':NEW},format='json')
        self.assertEqual(response.data['result'],'success')
        client.credentials(HTTP_AUTHORIZATION='Bearer '+response.data['access'])
        self.assertEqual(client.get('/api/user/getInfo/').status_code,200)
        self.assertEqual(client.post('/api/user/refresh/').status_code,200)

    def test_password_spaces_are_preserved_during_change_and_login(self):
        password='  Changed-space-2026!  '
        self.assertEqual(self.change(new_password=password,confirm_password=password).status_code,200)
        client=APIClient();response=client.post('/api/user/login/',{'username':self.owner.username,'password':password},format='json')
        self.assertEqual(response.data['result'],'success')
        self.owner.refresh_from_db();self.assertTrue(self.owner.check_password(password))
        self.assertFalse(self.owner.check_password(password.strip()))

    def test_repeated_incorrect_attempts_are_throttled(self):
        for _ in range(5):self.assertEqual(self.change(old_password='wrong').status_code,400)
        self.assertEqual(self.change(old_password='wrong').status_code,429)

    def test_inactive_user_cannot_refresh(self):
        self.owner.is_active=False;self.owner.save(update_fields=['is_active'])
        client=APIClient();client.cookies['refresh_token']=str(self.token)
        self.assertEqual(client.post('/api/user/refresh/').status_code,401)

    def test_deleted_user_cannot_refresh(self):
        token=str(self.token);self.owner.delete()
        client=APIClient();client.cookies['refresh_token']=token
        self.assertEqual(client.post('/api/user/refresh/').status_code,401)

    def test_legacy_tokens_without_password_fingerprint_require_login(self):
        del self.token[api_settings.REVOKE_TOKEN_CLAIM]
        client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+str(self.token.access_token))
        self.assertEqual(client.get('/api/user/getInfo/').status_code,401)
        client.cookies['refresh_token']=str(self.token)
        self.assertEqual(client.post('/api/user/refresh/').status_code,401)

    @override_settings(DEBUG=False)
    def test_new_login_refresh_cookie_remains_secure_and_httponly(self):
        self.assertEqual(self.change().status_code,200)
        response=APIClient().post('/api/user/login/',{'username':self.owner.username,'password':NEW},format='json')
        cookie=response.cookies['refresh_token']
        self.assertTrue(cookie['secure']);self.assertTrue(cookie['httponly'])
