"""测试配置：sqlite + Celery 同步执行 + mock 模型，跑得动且不依赖外部服务。

用法：python manage.py test --settings=config.settings_test
"""
import tempfile

from .settings import *  # noqa: F401,F403

DEBUG = False

DATABASES = {
    "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REDIS_URL = ""
SHORT_TERM_REDIS_URL = ""

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_TASK_STORE_EAGER_RESULT = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"

LLM_PROVIDER = "mock"
LLM_API_KEY = ""

MEDIA_ROOT = tempfile.mkdtemp(prefix="aipartner-test-")

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LOGGING["root"]["level"] = "ERROR"  # noqa: F405
