"""头像落盘：存后端本地磁盘（PRD F-04「存储于后端，不存第三方」）。

文件名使用 uuid，杜绝原始文件名带来的路径穿越 / 重名覆盖。
"""
from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)


def save_avatar(user_id: int, ext: str, data: bytes) -> str:
    rel_dir = f"avatars/{user_id}"
    abs_dir = Path(settings.MEDIA_ROOT) / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.{ext}"
    (abs_dir / filename).write_bytes(data)
    return f"{settings.MEDIA_URL}{rel_dir}/{filename}"


def delete_avatar(avatar_url: str) -> None:
    """删除旧头像文件，失败只记日志（不阻断主流程）。"""
    if not avatar_url or not avatar_url.startswith(settings.MEDIA_URL):
        return
    rel = avatar_url[len(settings.MEDIA_URL) :]
    path = Path(settings.MEDIA_ROOT) / rel
    try:
        if path.is_file() and Path(settings.MEDIA_ROOT) in path.resolve().parents:
            os.remove(path)
    except OSError:  # pragma: no cover
        logger.warning("删除旧头像失败: %s", path)
