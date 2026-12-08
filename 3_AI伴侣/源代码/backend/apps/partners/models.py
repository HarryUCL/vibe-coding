from django.conf import settings
from django.db import models

from apps.common.personalities import Personality


class Partner(models.Model):
    """女友档案。user 为 OneToOne，从数据库层保证「一人一女友」（PRD X-03）。"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="partner",
        verbose_name="所属用户",
    )
    name = models.CharField("名字", max_length=20)
    personality = models.CharField("性格", max_length=20, choices=Personality.choices)
    avatar_url = models.CharField("头像地址", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "partners_partner"
        verbose_name = "女友"
        verbose_name_plural = "女友"

    def __str__(self) -> str:
        return f"{self.name}({self.get_personality_display()})"
