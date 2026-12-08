-- =============================================================================
-- AI 伴侣 · 宿主机 MySQL 初始化（**在 Windows 上执行**，不是 VM 里）
--
-- 用途：VM 里的 Django 通过局域网连宿主机的 MySQL 时，需要在宿主机上
--       建库、建账号（账号 host 必须放行 VM 网段）。
--
-- 执行方式（管理员 PowerShell / cmd）：
--   mysql -u root -p < "…\源代码\backend\deploy\mysql-host.sql"
-- 或先登录再 source：
--   mysql -u root -p
--   mysql> source C:/path/to/mysql-host.sql
--
-- 执行前必须改两处（下面带 EDIT 标记）：
--   1. 网段：192.168.%.%  → 你 VM 的实际网段
--      VM 用 NAT 时，VM 的 IP 形如 192.168.x.y，源地址就在同一网段；
--      不确定就先用 '%'（任意来源）跑通，确认后再收紧。
--   2. 密码：CHANGE_ME_DB_PASSWORD → 与 VM 的
--      /etc/ai-partner/ai-partner.env 里 DB_PASSWORD 完全一致
--
-- 本文件不建表：表由 VM 上的 python manage.py migrate 创建，
-- 保证模型与库结构永不脱节（deploy/schema.sql 只是等价参考）。
-- =============================================================================

-- 库：utf8mb4 才能存 emoji（女友回复里几乎必然出现）
-- MySQL 5.7 把排序规则换成 utf8mb4_unicode_ci
CREATE DATABASE IF NOT EXISTS `ai_partner`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

-- EDIT 1/2：网段。只给业务库权限，不用 root 跑应用。
CREATE USER IF NOT EXISTS 'ai_partner'@'192.168.%.%'
  IDENTIFIED BY 'CHANGE_ME_DB_PASSWORD';            -- EDIT 2/2：密码

-- 重跑时同步密码（幂等）。若宿主机是 MySQL 8 且 VM 侧报
-- "cryptography package is required"，先确认 VM 装了这个包（requirements.txt 已含）；
-- 仍不通再改用原生插件：
--   ALTER USER 'ai_partner'@'192.168.%.%'
--     IDENTIFIED WITH mysql_native_password BY 'CHANGE_ME_DB_PASSWORD';
ALTER USER 'ai_partner'@'192.168.%.%'
  IDENTIFIED BY 'CHANGE_ME_DB_PASSWORD';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON `ai_partner`.* TO 'ai_partner'@'192.168.%.%';

FLUSH PRIVILEGES;

-- ---------- 自检 ----------
-- 应看到一条 GRANT ... ON `ai_partner`.* TO `ai_partner`@`192.168.%.%`
SHOW GRANTS FOR 'ai_partner'@'192.168.%.%';
-- 应看到 Character set = utf8mb4
SHOW CREATE DATABASE `ai_partner`;
