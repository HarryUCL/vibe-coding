from django.db import models


class Conversation(models.Model):
    """一次完整的对话会话"""
    title = models.CharField('标题', max_length=100, default='新对话', blank=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        verbose_name = '对话会话'
        verbose_name_plural = '对话会话'

    def __str__(self):
        return f'{self.title} (#{self.id})'


class Message(models.Model):
    """会话中的一条消息"""
    ROLE_CHOICES = [
        ('user', '用户'),
        ('assistant', 'AI助手'),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
        verbose_name='所属会话',
    )
    role = models.CharField('角色', max_length=10, choices=ROLE_CHOICES)
    content = models.TextField('内容')
    created_at = models.DateTimeField('发送时间', auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = '消息'
        verbose_name_plural = '消息'

    def __str__(self):
        return f'[{self.role}] {self.content[:30]}'
