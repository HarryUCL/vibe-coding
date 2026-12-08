"""统一的成功响应构造，保证前端解析格式一致。"""
from rest_framework import status
from rest_framework.response import Response


def ok(data: dict | None = None, status_code: int = status.HTTP_200_OK) -> Response:
    return Response(data or {}, status=status_code)


def created(data: dict | None = None) -> Response:
    return Response(data or {}, status=status.HTTP_201_CREATED)


def no_content() -> Response:
    return Response(status=status.HTTP_204_NO_CONTENT)
