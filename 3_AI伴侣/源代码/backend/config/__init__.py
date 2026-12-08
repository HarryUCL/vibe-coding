try:  # MySQL 驱动：PyMySQL 纯 Python 实现，避免 Windows 下编译 mysqlclient
    import pymysql

    pymysql.install_as_MySQLdb()
except ImportError:  # 使用 sqlite 时不安装 PyMySQL 也能启动
    pass

from .celery import app as celery_app  # noqa: E402  Django 启动即加载 Celery

__all__ = ("celery_app",)
