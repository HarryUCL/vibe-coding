from unittest.mock import patch

from apps.chat.models import Message
from apps.common.error_copy import comfort
from apps.memories.models import Memory
from services import memory as memory_service

from .base import BaseTransactionAPITestCase


class ChatFlowTest(BaseTransactionAPITestCase):
    def setUp(self):
        super().setUp()
        self.boot_user_with_partner(personality="gentle")

    def test_send_message_is_async_and_returns_task_id(self):
        resp = self.send_message("今天加班到很晚")
        self.assertEqual(resp.status_code, 202, resp.data)
        self.assertIn("task_id", resp.data)
        self.assertEqual(resp.data["status"], "pending")
        self.assertEqual(resp.data["user_message"]["role"], "user")
        self.assertTrue(
            Message.objects.filter(role=Message.Role.USER, content="今天加班到很晚").exists()
        )

    def test_poll_returns_ai_reply(self):
        send = self.send_message("今天加班到很晚")
        poll = self.poll(send.data["task_id"])
        self.assertEqual(poll.status_code, 200)
        self.assertEqual(poll.data["status"], "done", poll.data)
        self.assertEqual(poll.data["message"]["role"], "assistant")
        self.assertTrue(poll.data["message"]["content"])
        # 回复中带上人设名字/口吻，且不是冷冰冰的系统提示
        self.assertNotIn("系统", poll.data["message"]["content"])

    def test_session_messages_contain_round_trip(self):
        send = self.send_message("我有点想你了")
        session_id = send.data["session_id"]
        resp = self.client.get(f"/api/chat/sessions/{session_id}/messages/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data["messages"]), 2)
        self.assertEqual(resp.data["messages"][0]["role"], "user")
        self.assertEqual(resp.data["messages"][1]["role"], "assistant")

    def test_multi_turn_and_after_id_incremental(self):
        first = self.send_message("在吗")
        session_id = first.data["session_id"]
        self.send_message("今天天气不错", session_id=session_id)
        resp = self.client.get(
            f"/api/chat/sessions/{session_id}/messages/?after_id={first.data['user_message']['id']}"
        )
        self.assertEqual(len(resp.data["messages"]), 3)  # 第一条 AI + 第二轮 user + AI

    def test_history_returns_latest_messages_when_over_limit(self):
        """首次加载应拿到「最近」的消息，而不是最早的 50 条（否则用户看不到最新对话）。"""
        send = self.send_message("第 0 条")
        session_id = send.data["session_id"]
        session = Message.objects.get(pk=send.data["user_message"]["id"]).session

        bulk = [
            Message(user=session.user, session=session, role=Message.Role.USER, content=f"补充 {i}")
            for i in range(1, 60)
        ]
        Message.objects.bulk_create(bulk)

        resp = self.client.get(f"/api/chat/sessions/{session_id}/messages/")
        messages = resp.data["messages"]
        self.assertEqual(len(messages), 50)
        # 升序返回，且最后一条是 id 最大（最新）的那条
        self.assertEqual(messages, sorted(messages, key=lambda item: item["id"]))
        self.assertEqual(messages[-1]["id"], Message.objects.order_by("-id").first().id)

    def test_empty_content_rejected(self):
        resp = self.send_message("   ")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "CONTENT_EMPTY")

    def test_too_long_content_rejected(self):
        resp = self.send_message("啊" * 1001)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "CONTENT_TOO_LONG")

    def test_need_partner_before_chat(self):
        self.client.post("/api/auth/logout/")
        self.register(username="bob")
        resp = self.send_message("你好")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["message"], comfort("gentle", "no_partner"))

    def test_unknown_task_returns_404(self):
        resp = self.poll("not-a-real-task")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["code"], "TASK_NOT_FOUND")

    def test_ai_failure_returns_girlfriend_tone_copy(self):
        self.client.post("/api/auth/logout/")
        self.register(username="fiery_user")
        self.create_partner(name="小火", personality="fiery")

        with patch("services.llm.get_llm", side_effect=RuntimeError("upstream timeout")):
            send = self.send_message("在干嘛呀")
        poll = self.poll(send.data["task_id"])
        self.assertEqual(poll.status_code, 200)
        self.assertEqual(poll.data["status"], "failed", poll.data)
        self.assertEqual(poll.data["error_copy"], comfort("fiery", "ai_error"))
        # 失败不落 AI 消息，避免脏数据
        self.assertFalse(Message.objects.filter(role=Message.Role.ASSISTANT).exists())

    def test_long_term_memory_extracted_and_retrieved(self):
        self.send_message("我叫小林，我喜欢猫")
        self.send_message("我生日是5月20日")
        facts = list(Memory.objects.values_list("fact", flat=True))
        self.assertTrue(any("小林" in f for f in facts), facts)
        self.assertTrue(any("猫" in f for f in facts), facts)

        injected = memory_service.retrieve(
            Memory.objects.first().user_id, "你还记得我喜欢什么吗"
        )
        self.assertTrue(any("猫" in f for f in injected), injected)

    def test_short_term_window_is_bounded(self):
        for i in range(14):
            self.send_message(f"第{i}条消息")
        session = Message.objects.first().session
        from services import short_term

        history = short_term.load(session.id)
        self.assertLessEqual(len(history), 20)  # 10 轮窗口

    def test_memories_list_and_delete(self):
        self.send_message("我叫小林")
        self.send_message("我喜欢跑步")
        listing = self.client.get("/api/memories/")
        self.assertEqual(listing.status_code, 200)
        self.assertGreaterEqual(listing.data["total"], 1)

        memory_id = listing.data["memories"][0]["id"]
        self.assertEqual(self.client.delete(f"/api/memories/{memory_id}/").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/memories/{memory_id}/").status_code, 404)
