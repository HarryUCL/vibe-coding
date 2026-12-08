"""短期记忆：Redis 存当前会话最近 N 轮（PRD F-06），Redis 不可用时回落 MySQL。

设计要点：
- Redis 只做"热窗口"缓存，消息全量仍落 MySQL，缓存丢了不影响正确性
- 1 轮 = 用户 1 条 + AI 1 条，窗口按 messages 条数控制（默认 10 轮 = 20 条）
"""
from __future__ import annotations

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

_KEY = "chat:st:{session_id}:msgs"
_TTL = 3 * 24 * 3600
_client_cache = None
_redis_unavailable = False


def _client():
    global _client_cache, _redis_unavailable
    if _redis_unavailable or not settings.SHORT_TERM_REDIS_URL:
        return None
    if _client_cache is not None:
        return _client_cache
    try:
        import redis

        client = redis.Redis.from_url(
            settings.SHORT_TERM_REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=1.0,
        )
        client.ping()
        _client_cache = client
    except Exception as exc:  # 连接失败：整个进程降级到 DB，不反复重试拖慢接口
        _redis_unavailable = True
        logger.warning("Redis 不可用，短期记忆降级为 DB 回溯: %s", exc)
        return None
    return _client_cache


def _window_size() -> int:
    return settings.SHORT_TERM_ROUNDS * 2


def _key(session_id: int) -> str:
    return _KEY.format(session_id=session_id)


def append(session_id: int, role: str, content: str) -> None:
    client = _client()
    if client is None:
        return
    try:
        key = _key(session_id)
        client.rpush(key, json.dumps({"role": role, "content": content}, ensure_ascii=False))
        client.ltrim(key, -_window_size(), -1)
        client.expire(key, _TTL)
    except Exception as exc:  # 缓存写失败不影响主流程
        logger.warning("写短期记忆失败 session=%s: %s", session_id, exc)


def load(session_id: int) -> list[dict]:
    limit = _window_size()
    client = _client()
    if client is not None:
        try:
            raw = client.lrange(_key(session_id), -limit, -1)
            if raw:
                return [json.loads(item) for item in raw]
        except Exception as exc:
            logger.warning("读短期记忆失败 session=%s: %s", session_id, exc)
    return _load_from_db(session_id, limit)


def _load_from_db(session_id: int, limit: int) -> list[dict]:
    from apps.chat.models import Message

    rows = list(
        Message.objects.filter(session_id=session_id).order_by("-id")[:limit]
    )
    rows.reverse()
    return [{"role": m.role, "content": m.content} for m in rows]


def warm_up(session_id: int) -> None:
    """Redis 冷启动时用 DB 回填热窗口。"""
    client = _client()
    if client is None:
        return
    history = _load_from_db(session_id, _window_size())
    if not history:
        return
    try:
        key = _key(session_id)
        client.delete(key)
        client.rpush(
            key, *[json.dumps(h, ensure_ascii=False) for h in history]
        )
        client.expire(key, _TTL)
    except Exception as exc:  # pragma: no cover
        logger.warning("回填短期记忆失败 session=%s: %s", session_id, exc)


def clear(session_id: int) -> None:
    client = _client()
    if client is None:
        return
    try:
        client.delete(_key(session_id))
    except Exception:  # pragma: no cover
        pass
