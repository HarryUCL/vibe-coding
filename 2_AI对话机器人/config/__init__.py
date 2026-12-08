import pymysql

# 让 Django 使用 PyMySQL 作为 MySQL 驱动（纯 Python 实现，无需额外 C 依赖）
pymysql.install_as_MySQLdb()
