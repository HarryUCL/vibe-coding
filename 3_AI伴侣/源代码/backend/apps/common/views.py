from django.db import connection
from django.http import JsonResponse
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from .error_copy import comfort_for_user
from .responses import ok


class HealthView(APIView):
    """探活：给 Nginx / 运维用，顺带验证 DB 连通性。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        db_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:  # pragma: no cover
            db_ok = False
        return ok({"status": "ok" if db_ok else "degraded", "db": db_ok})


class ApiIndexView(APIView):
    """根路径索引页：纯后端项目没有主页，这里列出全部端点，便于联调与验收。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        base = request.build_absolute_uri("/").rstrip("/")
        return ok(
            {
                "service": "AI 伴侣 后端 API",
                "stage": "第一阶段 · 后端 API + 前端页面",
                "web": f"{base}/",
                "docs": f"{base}/api/health/",
                "endpoints": [
                    {"method": "GET", "path": "/api/health/", "desc": "探活（含 DB 连通性）"},
                    {"method": "POST", "path": "/api/auth/register/", "desc": "注册（成功即登录）"},
                    {"method": "POST", "path": "/api/auth/login/", "desc": "登录（Session）"},
                    {"method": "POST", "path": "/api/auth/logout/", "desc": "登出"},
                    {"method": "GET", "path": "/api/auth/me/", "desc": "当前用户 + 是否已建女友"},
                    {"method": "GET", "path": "/api/partner/", "desc": "我的女友"},
                    {"method": "POST", "path": "/api/partner/", "desc": "创建女友（名字/性格/头像）"},
                    {"method": "POST", "path": "/api/partner/avatar/", "desc": "重传头像"},
                    {"method": "GET", "path": "/api/chat/sessions/", "desc": "会话列表"},
                    {"method": "POST", "path": "/api/chat/sessions/", "desc": "新建会话"},
                    {
                        "method": "GET",
                        "path": "/api/chat/sessions/{id}/messages/?after_id=",
                        "desc": "会话消息（增量拉取）",
                    },
                    {"method": "POST", "path": "/api/chat/messages/", "desc": "发消息（202 + task_id）"},
                    {
                        "method": "GET",
                        "path": "/api/chat/messages/task/{task_id}/",
                        "desc": "任务状态轮询",
                    },
                    {"method": "GET", "path": "/api/memories/", "desc": "长期记忆列表"},
                    {"method": "DELETE", "path": "/api/memories/{id}/", "desc": "删除一条记忆"},
                ],
                "flow": [
                    "POST /api/auth/register/",
                    "POST /api/partner/",
                    "POST /api/chat/messages/  → 拿 task_id",
                    "GET  /api/chat/messages/task/{task_id}/  轮询到 done",
                ],
                "note": "前端页面源码在 frontend/（原生 TS + HTML + CSS，无框架），npm run build 后由本服务托管。",
            }
        )


def _comfort_or_fallback(request, situation: str) -> str:
    """拿不到用户/数据库时也要能返回安抚文案，绝不再抛异常。"""
    try:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return comfort_for_user(user, situation)
    except Exception:  # pragma: no cover
        pass
    from .error_copy import comfort

    return comfort(None, situation)


def json_404(request, exception=None):
    return JsonResponse(
        {"code": "NOT_FOUND", "message": _comfort_or_fallback(request, "not_found"), "detail": None},
        status=404,
    )


def json_500(request):
    return JsonResponse(
        {"code": "SERVER_ERROR", "message": _comfort_or_fallback(request, "generic"), "detail": None},
        status=500,
    )
