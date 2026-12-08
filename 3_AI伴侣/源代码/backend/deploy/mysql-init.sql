-- =============================================================================
-- AI 伴侣 · MySQL 初始化（一次性执行）
-- 执行：sudo mysql < deploy/mysql-init.sql
--
-- 表结构不在这里建：交给 Django 迁移（python manage.py migrate），
-- 保证模型与库结构永不脱节。deploy/schema.sql 只是等价参考，便于 DBA 审阅。
-- =============================================================================

-- 库：utf8mb4 才能存 emoji（女友回复里几乎必然出现）
CREATE DATABASE IF NOT EXISTS `ai_partner`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;   -- MySQL 5.7 用 utf8mb4_unicode_ci

-- 业务账号：只给这一个库的权限，不用 root 跑应用
CREATE USER IF NOT EXISTS 'ai_partner'@'127.0.0.1' IDENTIFIED BY 'CHANGE_ME_DB_PASSWORD';
CREATE USER IF NOT EXISTS 'ai_partner'@'localhost' IDENTIFIED BY 'CHANGE_ME_DB_PASSWORD';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON `ai_partner`.* TO 'ai_partner'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON `ai_partner`.* TO 'ai_partner'@'localhost';

FLUSH PRIVILEGES;

-- 校验：应能看到 utf8mb4_0900_ai_ci
-- SHOW CREATE DATABASE `ai_partner`;
