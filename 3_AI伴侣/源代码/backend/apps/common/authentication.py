"""Session 认证。

PRD 要求登录态基于 Session。默认关闭 CSRF 强校验，便于原生前端 + curl 联调；
生产环境请在 .env 中设置 API_ENFORCE_CSRF=true，前端请求头携带 X-CSRFToken。
"""
from django.conf import settings
from rest_framework.authentication import SessionAuthentication as DRFSessionAuthentication


class SessionAuthentication(DRFSessionAuthentication):
    def enforce_csrf(self, request) -> None:
        if not settings.API_ENFORCE_CSRF:
            return
        return super().enforce_csrf(request)

    def authenticate_header(self, request) -> str:
        """让未登录请求返回 401（而不是 DRF 默认的 403），前端好统一拦截。"""
        return "Session"
