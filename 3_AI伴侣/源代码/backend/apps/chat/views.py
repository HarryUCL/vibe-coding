"""对话接口。

发消息链路：校验 → 存 Message → 写短期记忆 → 投递 Celery → 202 立即返回 task_id。
前端用 task 状态接口轮询（pending / generating / done / failed）。
"""
from __future__ import annotations

from celery.result import AsyncResult
from django.db import transaction
from django.db.models import Count
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.error_copy import comfort
from apps.common.exceptions import ComfortError
from apps.common.responses import ok
from apps.partners.models import Partner
from services import short_term

from .models import Message, Session
from .serializers import MessageSerializer, SessionSerializer
from tasks.chat import dispatch_reply, get_task_meta

MAX_CONTENT_LEN = 1000


def _require_partner(user) -> Partner:
    partner = Partner.objects.filter(user=user).first()
    if partner is None:
        raise ComfortError("PARTNER_NOT_FOUND", "no_partner", status_code=400)
    return partner


class SessionListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = (
            Session.objects.filter(user=request.user)
            .annotate(message_count=Count("messages"))
            .order_by("-last_active_at")[:50]
        )
        return ok({"sessions": SessionSerializer(sessions, many=True).data})

    def post(self, request):
        session = Session.objects.create(user=request.user)
        return ok({"session": SessionSerializer(session).data}, status_code=status.HTTP_201_CREATED)


class MessageListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id: int):
        session = Session.objects.filter(pk=session_id, user=request.user).first()
        if session is None:  # 越权与不存在同样返回 404，避免探测他人数据
            raise ComfortError("SESSION_NOT_FOUND", "session_invalid", status_code=404)

        qs = Message.objects.filter(session=session, user=request.user)
        after_id = request.query_params.get("after_id")
        if after_id:
            try:
                qs = qs.filter(id__gt=int(after_id))
            except (TypeError, ValueError):
                raise ComfortError("BAD_AFTER_ID", "content_invalid")
        try:
            limit = min(max(int(request.query_params.get("limit", 50)), 1), 200)
        except (TypeError, ValueError):
            limit = 50

        # 增量拉取（after_id）按时间正序取新消息；首次加载取「最近」limit 条，
        # 否则聊天记录一超过 50 条，用户就看不到最新对话了。
        if after_id:
            rows = list(qs.order_by("id")[:limit])
        else:
            rows = list(qs.order_by("-id")[:limit])
            rows.reverse()

        return ok(
            {
                "session_id": session.id,
                "messages": MessageSerializer(rows, many=True).data,
            }
        )


class SendMessageView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        partner = _require_partner(request.user)

        content = str(request.data.get("content", "")).strip()
        if not content:
            raise ComfortError("CONTENT_EMPTY", "content_invalid")
        if len(content) > MAX_CONTENT_LEN:
            raise ComfortError("CONTENT_TOO_LONG", "content_invalid")

        session = None
        session_id = request.data.get("session_id")
        if session_id not in (None, ""):
            session = Session.objects.filter(pk=session_id, user=request.user).first()
            if session is None:
                raise ComfortError("SESSION_NOT_FOUND", "session_invalid", status_code=404)

        with transaction.atomic():
            if session is None:
                session = Session.objects.create(user=request.user)
            message = Message.objects.create(
                user=request.user,
                session=session,
                role=Message.Role.USER,
                content=content,
            )
            short_term.append(session.id, Message.Role.USER, content)
            task_id = dispatch_reply(message)  # 事务提交后才真正入队

        return ok(
            {
                "task_id": task_id,
                "status": "pending",
                "session_id": session.id,
                "user_message": MessageSerializer(message).data,
                "partner_name": partner.name,
                "status_url": f"/api/chat/messages/task/{task_id}/",
            },
            status_code=status.HTTP_202_ACCEPTED,
        )


class TaskStatusView(APIView):
    """轮询 AI 回复结果；失败时返回女友口吻安抚文案（PRD 9.3）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, task_id: str):
        meta = get_task_meta(task_id)
        if not meta or meta.get("user_id") != request.user.id:
            raise ComfortError("TASK_NOT_FOUND", "not_found", status_code=404)

        partner = Partner.objects.filter(user=request.user).first()
        personality = partner.personality if partner else None

        result = AsyncResult(task_id)
        state = result.state

        if state in {"PENDING", "RECEIVED"}:
            return ok({"task_id": task_id, "status": "pending"})
        if state in {"STARTED", "RETRY"}:
            return ok({"task_id": task_id, "status": "generating"})

        if state == "SUCCESS":
            payload = result.result or {}
            if payload.get("status") == "failed":
                return ok(
                    {
                        "task_id": task_id,
                        "status": "failed",
                        "error_copy": payload.get("error_copy")
                        or comfort(personality, "ai_error"),
                    }
                )
            message = Message.objects.filter(
                pk=payload.get("message_id"), user=request.user
            ).first()
            return ok(
                {
                    "task_id": task_id,
                    "status": "done",
                    "session_id": payload.get("session_id"),
                    "message": MessageSerializer(message).data if message else None,
                }
            )

        # FAILURE / REVOKED 等：不暴露技术细节，只给安抚文案
        return ok(
            {
                "task_id": task_id,
                "status": "failed",
                "error_copy": comfort(personality, "ai_error"),
            }
        )
