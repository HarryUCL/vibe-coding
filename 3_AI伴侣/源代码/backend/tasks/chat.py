"""Celery 任务：AI 回复生成 + 长期记忆抽取。

关键约束（PRD 5.2）：Django 视图绝不直接调 LLM，全部丢给 Celery，
接口只负责「存消息 + 投递任务 + 立刻返回 task_id」。
"""
from __future__ import annotations

import logging
import uuid

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

TASK_META_KEY = "chat:task:{task_id}"
TASK_META_TTL = 2 * 3600
MAX_REPLY_CHARS = 2000


def dispatch_reply(message) -> str:
    """投递 AI 回复任务，返回 task_id（预生成，便于立即返回给前端）。"""
    task_id = uuid.uuid4().hex
    cache.set(
        TASK_META_KEY.format(task_id=task_id),
        {
            "user_id": message.user_id,
            "message_id": message.id,
            "session_id": message.session_id,
            "created_at": timezone.now().isoformat(),
        },
        timeout=TASK_META_TTL,
    )
    # 事务提交后再投递，避免 worker 读到未提交的消息
    transaction.on_commit(
        lambda: generate_ai_reply.apply_async((message.id,), task_id=task_id)
    )
    return task_id


def get_task_meta(task_id: str) -> dict | None:
    return cache.get(TASK_META_KEY.format(task_id=task_id))


@shared_task(
    bind=True,
    name="chat.generate_ai_reply",
    max_retries=2,
    default_retry_delay=3,
    acks_late=True,
)
def generate_ai_reply(self, message_id: int):
    from apps.chat.models import Message, Session
    from apps.common.error_copy import comfort
    from apps.partners.models import Partner
    from services import memory, prompt as prompt_service, short_term
    from services.llm import get_llm, invoke_text

    message = (
        Message.objects.filter(pk=message_id)
        .select_related("user", "session")
        .first()
    )
    if message is None:
        logger.warning("任务对应的消息不存在: %s", message_id)
        return {"status": "failed", "error": "message_missing"}

    partner = Partner.objects.filter(user_id=message.user_id).first()
    if partner is None:
        return {
            "status": "failed",
            "message_id": message.id,
            "error": "partner_missing",
            "error_copy": comfort(None, "no_partner"),
        }

    try:
        history = short_term.load(message.session_id)
        if not history or history[-1].get("content") != message.content or history[-1].get("role") != "user":
            history.append({"role": "user", "content": message.content})

        facts = memory.retrieve(message.user_id, message.content)
        messages = prompt_service.build_chat_messages(partner, history, facts)
        reply = invoke_text(get_llm(), messages)
        if not reply:
            raise ValueError("模型返回空内容")
        reply = reply[:MAX_REPLY_CHARS]
    except Exception as exc:
        logger.warning(
            "AI 回复失败 message_id=%s attempt=%s err=%s",
            message_id,
            self.request.retries + 1,
            exc,
        )
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=3 * (self.request.retries + 1))
        logger.exception("AI 回复最终失败 message_id=%s", message_id)
        return {
            "status": "failed",
            "message_id": message.id,
            "session_id": message.session_id,
            "error": str(exc)[:200],
            "error_copy": comfort(partner.personality, "ai_error"),
        }

    reply_message = Message.objects.create(
        user_id=message.user_id,
        session_id=message.session_id,
        role=Message.Role.ASSISTANT,
        content=reply,
    )
    short_term.append(message.session_id, "assistant", reply)
    Session.objects.filter(pk=message.session_id).update(last_active_at=timezone.now())

    _maybe_schedule_memory_extraction(message.user_id)

    return {
        "status": "done",
        "message_id": reply_message.id,
        "user_message_id": message.id,
        "session_id": message.session_id,
        "reply": reply,
    }


def _maybe_schedule_memory_extraction(user_id: int) -> None:
    from apps.chat.models import Message

    every = settings.MEMORY_EXTRACT_EVERY
    if every <= 0:
        return
    total = Message.objects.filter(user_id=user_id, role=Message.Role.ASSISTANT).count()
    if total % every == 0:
        extract_user_memories.delay(user_id)


@shared_task(name="chat.extract_user_memories", max_retries=1, default_retry_delay=5)
def extract_user_memories(user_id: int):
    from services import memory

    try:
        facts = memory.extract_and_store(user_id)
    except Exception as exc:  # 抽取失败不能影响对话主流程
        logger.warning("长期记忆抽取失败 user=%s: %s", user_id, exc)
        return {"status": "failed", "error": str(exc)[:200]}
    if facts:
        logger.info("长期记忆新增 user=%s facts=%s", user_id, facts)
    return {"status": "done", "facts": facts}
