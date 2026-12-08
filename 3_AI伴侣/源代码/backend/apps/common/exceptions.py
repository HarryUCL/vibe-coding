"""统一异常处理：任何错误响应都必须带「女友口吻」的 message。

响应体结构：
    {"code": "MACHINE_CODE", "message": "<女友口吻安抚文案>", "detail": <仅 DEBUG 返回>}
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, NotAuthenticated, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .error_copy import comfort_for_user

logger = logging.getLogger(__name__)


class ComfortError(APIException):
    """业务异常：携带机器码 + 安抚场景，由全局 handler 转成女友口吻文案。"""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "请求未通过校验"

    def __init__(self, code: str, situation: str = "generic", status_code: int | None = None):
        self.code = code
        self.situation = situation
        if status_code is not None:
            self.status_code = status_code
        super().__init__(detail=self.default_detail)


def _situation_for(exc: Exception, response: Response) -> str:
    if isinstance(exc, (NotAuthenticated, PermissionDenied)):
        return "auth_failed" if isinstance(exc, NotAuthenticated) else "generic"
    if isinstance(exc, Http404):
        return "not_found"
    if isinstance(exc, ValidationError):
        return "content_invalid"
    if response.status_code == status.HTTP_404_NOT_FOUND:
        return "not_found"
    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        return "auth_failed"
    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        return "rate_limited"
    return "generic"


def _code_for(exc: Exception, response: Response) -> str:
    if isinstance(exc, ComfortError):
        return exc.code
    if isinstance(exc, NotAuthenticated):
        return "UNAUTHORIZED"
    if isinstance(exc, PermissionDenied):
        return "FORBIDDEN"
    if isinstance(exc, Http404):
        return "NOT_FOUND"
    if isinstance(exc, ValidationError):
        return "VALIDATION_ERROR"
    mapping = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        429: "RATE_LIMITED",
    }
    return mapping.get(response.status_code, "ERROR")


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:  # 非 DRF 异常：交给 Django 处理（500），但日志留痕
        logger.exception("未处理异常: %s", exc)
        return None

    request = context.get("request") if isinstance(context, dict) else None
    user = getattr(request, "user", None)
    situation = getattr(exc, "situation", None) or _situation_for(exc, response)

    # 技术细节只在 DEBUG 下返回，避免把堆栈/SQL 暴露给前端
    detail = response.data if settings.DEBUG else None

    response.data = {
        "code": _code_for(exc, response),
        "message": comfort_for_user(user, situation),
        "detail": detail,
    }
    return response
