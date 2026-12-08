from django.conf import settings
from django.db import models


class Memory(models.Model):
    """长期记忆：跨会话共享的关键事实，同一用户内去重。"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memories",
        verbose_name="所属用户",
    )
    fact = models.CharField("事实", max_length=500)
    created_at = models.DateTimeField("记录时间", auto_now_add=True)

    class Meta:
        db_table = "memories_memory"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "fact"], name="uk_memory_user_fact"),
        ]
        indexes = [models.Index(fields=["user", "created_at"], name="idx_memory_user")]
        verbose_name = "长期记忆"
        verbose_name_plural = "长期记忆"

    def __str__(self) -> str:
        return self.fact
