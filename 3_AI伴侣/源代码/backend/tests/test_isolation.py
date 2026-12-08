"""数据隔离验收（PRD F-08）：用户 A 看不到用户 B 的任何数据。"""
from apps.chat.models import Session
from apps.common.error_copy import comfort
from apps.memories.models import Memory
from apps.partners.models import Partner

from .base import BaseTransactionAPITestCase


class IsolationTest(BaseTransactionAPITestCase):
    def setUp(self):
        super().setUp()
        # 用户 A
        self.register(username="alice")
        self.create_partner(name="小雅", personality="gentle")
        a_send = self.send_message("我是 A，我喜欢猫")
        self.a_session_id = a_send.data["session_id"]
        self.send_message("A 的第二句：我叫阿离", session_id=self.a_session_id)
        self.a_partner_id = Partner.objects.get(user__username="alice").id

        # 用户 B
        self.client.post("/api/auth/logout/")
        self.register(username="bob")
        self.create_partner(name="小甜", personality="shy")
        b_send = self.send_message("我是 B，我喜欢狗")
        self.b_session_id = b_send.data["session_id"]
        self.send_message("B 的第二句：我叫大熊", session_id=self.b_session_id)
        self.b_memory_id = Memory.objects.filter(user__username="bob").first().id

        # 回到 A 视角
        self.client.post("/api/auth/logout/")
        self.login(username="alice")

    def test_partner_is_isolated(self):
        resp = self.client.get("/api/partner/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["partner"]["name"], "小雅")
        self.assertNotEqual(resp.data["partner"]["id"], Partner.objects.get(user__username="bob").id)

    def test_cannot_read_other_users_session(self):
        resp = self.client.get(f"/api/chat/sessions/{self.b_session_id}/messages/")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["message"], comfort("gentle", "session_invalid"))

    def test_cannot_write_into_other_users_session(self):
        resp = self.send_message("偷偷插一句", session_id=self.b_session_id)
        self.assertEqual(resp.status_code, 404)

    def test_session_list_only_contains_own(self):
        resp = self.client.get("/api/chat/sessions/")
        ids = {item["id"] for item in resp.data["sessions"]}
        self.assertEqual(ids, {self.a_session_id})
        self.assertNotIn(self.b_session_id, ids)
        self.assertEqual(Session.objects.filter(user__username="bob").count(), 1)

    def test_memories_are_isolated(self):
        resp = self.client.get("/api/memories/")
        facts = [item["fact"] for item in resp.data["memories"]]
        self.assertTrue(any("猫" in fact for fact in facts), facts)
        self.assertFalse(any("狗" in fact for fact in facts), facts)

    def test_cannot_delete_other_users_memory(self):
        resp = self.client.delete(f"/api/memories/{self.b_memory_id}/")
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Memory.objects.filter(pk=self.b_memory_id).exists())

    def test_anonymous_cannot_access_business_api(self):
        self.client.post("/api/auth/logout/")
        for url in ("/api/partner/", "/api/chat/sessions/", "/api/memories/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.post("/api/chat/messages/", {"content": "hi"}).status_code, 401)
