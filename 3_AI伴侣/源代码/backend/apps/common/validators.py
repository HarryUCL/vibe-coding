"""头像校验：格式（jpg/png，按文件魔数而非扩展名）+ 大小（≤2MB）。"""
from __future__ import annotations

from django.conf import settings

from .exceptions import ComfortError

_MAGIC = {
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
}
_EXT = {"jpeg": "jpg", "png": "png"}


def detect_image_format(data: bytes) -> str | None:
    """按魔数识别真实格式，防止改扩展名绕过校验。"""
    for fmt, signatures in _MAGIC.items():
        if any(data.startswith(sig) for sig in signatures):
            return fmt
    return None


def validate_avatar(upload) -> tuple[str, bytes]:
    """校验头像文件，返回 (扩展名, 文件字节)。失败抛女友口吻业务异常。"""
    if upload is None:
        raise ComfortError("AVATAR_REQUIRED", "upload_failed")

    data = upload.read()
    upload.seek(0)

    if not data:
        raise ComfortError("AVATAR_EMPTY", "upload_failed")

    if len(data) > settings.AVATAR_MAX_BYTES:
        raise ComfortError("AVATAR_TOO_LARGE", "upload_too_large")

    fmt = detect_image_format(data)
    if fmt is None or fmt not in settings.AVATAR_ALLOWED_FORMATS:
        raise ComfortError("AVATAR_BAD_FORMAT", "upload_bad_format")

    return _EXT[fmt], data
