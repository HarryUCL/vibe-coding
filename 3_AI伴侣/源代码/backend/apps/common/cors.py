"""最小 CORS 中间件。

只为「前后端分端口开发」放开（默认仅 localhost / 127.0.0.1，且需 DEBUG 或显式配置）。
生产用同源部署（Nginx 一个入口同时托管前端与反代 /api）时不需要这个中间件。
"""
from __future__ import annotations

from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


class CorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.allowed = {origin.rstrip("/") for origin in settings.CORS_ALLOWED_ORIGINS}
        self.allow_localhost = settings.CORS_ALLOW_LOCALHOST

    def _is_allowed(self, origin: str) -> bool:
        if origin.rstrip("/") in self.allowed:
            return True
        if not self.allow_localhost:
            return False
        parts = urlsplit(origin)
        return parts.scheme in {"http", "https"} and (parts.hostname or "") in _LOCAL_HOSTS

    def __call__(self, request):
        origin = request.headers.get("Origin")
        if not origin or not self._is_allowed(origin):
            return self.get_response(request)

        # 预检请求不必进业务逻辑
        if request.method == "OPTIONS" and request.headers.get("Access-Control-Request-Method"):
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Allow-Credentials"] = "true"
        response["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, X-CSRFToken"
        response["Access-Control-Max-Age"] = "600"
        response["Vary"] = "Origin"
        return response
