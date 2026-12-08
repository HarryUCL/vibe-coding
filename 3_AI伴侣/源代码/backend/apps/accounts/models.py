from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

username_validator = RegexValidator(
    regex=r"^[\w.@+-]{3,30}$",
    message="用户名需为 3-30 位字母、数字或 _ . @ + -",
)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, username: str, password: str | None = None, **extra_fields):
        if not username:
            raise ValueError("username 不能为空")
        user = self.model(username=username.strip(), **extra_fields)
        user.set_password(password)  # Django 内置 PBKDF2 加密
        user.save(using=self._db)
        return user

    def create_superuser(self, username: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_active", True)
        return self.create_user(username, password, **extra_fields)


class User(AbstractBaseUser):
    """账号实体。物理列名对齐 PRD：password → password_hash。"""

    username = models.CharField(
        "用户名", max_length=30, unique=True, validators=[username_validator]
    )
    password = models.CharField("密码哈希", db_column="password_hash", max_length=128)
    is_active = models.BooleanField("是否启用", default=True)
    date_joined = models.DateTimeField("注册时间", default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "accounts_user"
        verbose_name = "用户"
        verbose_name_plural = "用户"

    def __str__(self) -> str:
        return self.username
