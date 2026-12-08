from django.conf import settings
from django.db import models


class Session(models.Model):
    """一次对话会话；同一用户可有多会话，共享同一份长期记忆。"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions",
        verbose_name="所属用户",
    )
    started_at = models.DateTimeField("开始时间", auto_now_add=True)
    last_active_at = models.DateTimeField("最后活跃时间", auto_now=True)

    class Meta:
        db_table = "chat_session"
        ordering = ["-last_active_at"]
        indexes = [models.Index(fields=["user", "last_active_at"], name="idx_session_user")]
        verbose_name = "会话"
        verbose_name_plural = "会话"

    def __str__(self) -> str:
        return f"session#{self.pk}(user={self.user_id})"


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "用户"
        ASSISTANT = "assistant", "女友"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="所属用户",
    )
    session = models.ForeignKey(
        Session,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="所属会话",
    )
    role = models.CharField("角色", max_length=10, choices=Role.choices)
    content = models.TextField("内容")
    created_at = models.DateTimeField("发送时间", auto_now_add=True)

    class Meta:
        db_table = "chat_message"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["session", "id"], name="idx_msg_session"),
            models.Index(fields=["user", "created_at"], name="idx_msg_user"),
        ]
        verbose_name = "消息"
        verbose_name_plural = "消息"

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:20]}"
