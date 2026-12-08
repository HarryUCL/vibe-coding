-- =============================================================
-- AI 女友对话机器人 —— 业务表建表 SQL（MySQL 8.0 / InnoDB / utf8mb4）
-- 与 Django 迁移完全一致（apps/*/migrations/0001_initial.py）
-- 用法：mysql -u root -p ai_partner < deploy/schema.sql
-- 说明：Django 自带表（django_session / django_migrations / auth_permission 等）
--       由 `python manage.py migrate` 创建，无需手工执行。
-- =============================================================

-- 1. 用户
CREATE TABLE `accounts_user` (
  `id`            BIGINT       NOT NULL AUTO_INCREMENT,
  `last_login`    DATETIME(6)  NULL,
  `username`      VARCHAR(30)  NOT NULL,
  `password_hash` VARCHAR(128) NOT NULL,
  `is_active`     TINYINT(1)   NOT NULL DEFAULT 1,
  `date_joined`   DATETIME(6)  NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_username` (`username`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '账号';

-- 2. 女友档案（UNIQUE(user_id) 从库层保证"一人一女友"）
CREATE TABLE `partners_partner` (
  `id`          BIGINT       NOT NULL AUTO_INCREMENT,
  `name`        VARCHAR(20)  NOT NULL,
  `personality` VARCHAR(20)  NOT NULL COMMENT 'gentle/fiery/sassy/shy',
  `avatar_url`  VARCHAR(255) NOT NULL,
  `created_at`  DATETIME(6)  NOT NULL,
  `updated_at`  DATETIME(6)  NOT NULL,
  `user_id`     BIGINT       NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_partner_user` (`user_id`),
  CONSTRAINT `fk_partner_user` FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '女友档案';

-- 3. 会话
CREATE TABLE `chat_session` (
  `id`             BIGINT      NOT NULL AUTO_INCREMENT,
  `started_at`     DATETIME(6) NOT NULL,
  `last_active_at` DATETIME(6) NOT NULL,
  `user_id`        BIGINT      NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_session_user` (`user_id`, `last_active_at`),
  CONSTRAINT `fk_session_user` FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '对话会话';

-- 4. 消息
CREATE TABLE `chat_message` (
  `id`         BIGINT      NOT NULL AUTO_INCREMENT,
  `role`       VARCHAR(10) NOT NULL COMMENT 'user/assistant',
  `content`    LONGTEXT    NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `user_id`    BIGINT      NOT NULL,
  `session_id` BIGINT      NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_msg_session` (`session_id`, `id`),
  KEY `idx_msg_user` (`user_id`, `created_at`),
  CONSTRAINT `fk_msg_user` FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_msg_session` FOREIGN KEY (`session_id`) REFERENCES `chat_session` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '聊天消息';

-- 5. 长期记忆（同一用户跨会话共享，同用户内 fact 去重）
CREATE TABLE `memories_memory` (
  `id`         BIGINT       NOT NULL AUTO_INCREMENT,
  `fact`       VARCHAR(500) NOT NULL,
  `created_at` DATETIME(6)  NOT NULL,
  `user_id`    BIGINT       NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_memory_user_fact` (`user_id`, `fact`),
  KEY `idx_memory_user` (`user_id`, `created_at`),
  CONSTRAINT `fk_memory_user` FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '长期记忆';
