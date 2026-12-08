from apps.accounts.models import User
from apps.common.error_copy import comfort

from .base import BaseAPITestCase


class AuthTest(BaseAPITestCase):
    def test_register_success_and_password_hashed(self):
        resp = self.register()
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["user"]["username"], "alice")
        self.assertFalse(resp.data["user"]["has_partner"])

        user = User.objects.get(username="alice")
        self.assertNotEqual(user.password, "Passw0rd!")
        self.assertTrue(user.password.startswith("md5$") or user.password.startswith("pbkdf2"))
        self.assertNotIn("password", resp.data["user"])

    def test_register_auto_login(self):
        self.register()
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["user"]["username"], "alice")

    def test_register_duplicate_username_rejected(self):
        self.register()
        self.client.post("/api/auth/logout/")
        resp = self.register()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "USERNAME_TAKEN")
        # 冲突场景有专门的女友口吻文案，而不是通用的"没听清"
        self.assertEqual(resp.data["message"], comfort("gentle", "username_taken"))

    def test_register_short_password_rejected(self):
        resp = self.register(password="123")
        self.assertEqual(resp.status_code, 400)

    def test_login_success(self):
        self.register()
        self.client.post("/api/auth/logout/")
        resp = self.login()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["user"]["username"], "alice")

    def test_login_wrong_password_returns_comfort_copy(self):
        self.register()
        self.client.post("/api/auth/logout/")
        resp = self.login(password="wrong-pass")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.data["code"], "AUTH_FAILED")
        self.assertEqual(resp.data["message"], comfort("gentle", "auth_failed"))

    def test_me_requires_login(self):
        resp = self.client.get("/api/auth/me/")
        self.assertEqual(resp.status_code, 401)

    def test_session_probe_is_anonymous_friendly(self):
        """前端启动探测登录态：未登录要 200 + authenticated=false（不能 401，否则控制台报错）。"""
        anon = self.client.get("/api/auth/session/")
        self.assertEqual(anon.status_code, 200)
        self.assertFalse(anon.data["authenticated"])
        self.assertIsNone(anon.data["user"])

        self.register()
        signed = self.client.get("/api/auth/session/")
        self.assertEqual(signed.status_code, 200)
        self.assertTrue(signed.data["authenticated"])
        self.assertEqual(signed.data["user"]["username"], "alice")

    def test_logout_invalidates_session(self):
        self.register()
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
