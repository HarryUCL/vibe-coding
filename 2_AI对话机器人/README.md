# AI 对话机器人

一个基于 **Django + MySQL + DeepSeek-Flash 大模型** 的智能对话机器人，前端使用原生 HTML/CSS/JS + axios，界面美观，支持对话历史持久化与断点续聊。

## ✨ 功能特性

- 💬 对接 DeepSeek-Flash（DeepSeek-V4.1-Flash）大模型，回复智能流畅
- 🗄️ 对话记录自动保存到 MySQL，关闭后再打开可继续上次对话
- 🎨 现代化精美界面：渐变主题、玻璃拟态、消息气泡、打字动画
- 📱 响应式设计，支持手机端
- 📝 AI 回复支持 Markdown 渲染（代码块、列表、表格、引用等）
- 🏷️ 自动根据首条消息生成会话标题
- ➕ 新建对话、删除对话、刷新列表

## 🛠️ 技术栈

| 层 | 技术 |
|----|------|
| 前端 | HTML5 / CSS3 / JavaScript / axios |
| 后端 | Django 6.1 |
| 数据库 | MySQL 8.4 |
| 大模型 | DeepSeek-Flash（`deepseek-flash`） |

## 📁 项目结构

```
AI对话机器人/
├── manage.py
├── requirements.txt
├── config/                  # Django 项目配置
│   ├── settings.py          # 数据库、DeepSeek、CORS 等配置
│   └── urls.py
├── chat/                    # 应用
│   ├── models.py            # Conversation / Message 数据模型
│   ├── services.py          # DeepSeek API 对接
│   ├── views.py             # API 视图
│   └── urls.py
├── templates/
│   └── index.html           # 聊天页面
└── static/
    ├── css/style.css        # 样式
    └── js/
        ├── axios.min.js     # axios 库（已本地化）
        └── app.js           # 前端交互逻辑
```

## 🚀 快速开始

### 1. 环境准备

- Python 3.10+
- MySQL 8.x（已启动）

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置数据库

确保 MySQL 中已创建 `ai_chatbot` 数据库（首次会自动创建，也可手动执行）：

```sql
CREATE DATABASE IF NOT EXISTS ai_chatbot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

数据库连接信息在 `config/settings.py` 中修改：

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': 'ai_chatbot',
        'USER': 'root',
        'PASSWORD': '123456',
        'HOST': '127.0.0.1',
        'PORT': '3306',
    }
}
```

### 4. 执行数据库迁移

```bash
python manage.py migrate
```

### 5. 启动服务

```bash
python manage.py runserver
```

然后在浏览器打开：**http://127.0.0.1:8000**

> 💡 在 PyCharm 中可直接右键运行 `manage.py`，或配置 Django Server 运行配置。

## 🔑 DeepSeek 配置

API 配置位于 `config/settings.py`：

```python
DEEPSEEK_API_KEY = 'sk-xxxx'
DEEPSEEK_BASE_URL = 'https://api.deepseek.com'
DEEPSEEK_MODEL = 'deepseek-flash'
DEEPSEEK_SYSTEM_PROMPT = '你是一个乐于助人、知识渊博且友好的AI助手...'
```

## 📡 API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/conversations/` | 获取会话列表 |
| POST | `/api/conversations/` | 新建会话 |
| GET | `/api/conversations/<id>/` | 获取会话详情（含消息） |
| PATCH | `/api/conversations/<id>/` | 重命名会话 |
| DELETE | `/api/conversations/<id>/` | 删除会话 |
| POST | `/api/chat/` | 发送消息并获取 AI 回复 |

**发送消息示例：**

```bash
curl -X POST http://127.0.0.1:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d '{"message": "你好", "conversation_id": 1}'
```

## 📄 数据模型

- **Conversation（会话）**：`title`、`created_at`、`updated_at`
- **Message（消息）**：`conversation`（外键）、`role`（user/assistant）、`content`、`created_at`

## ⚠️ 注意事项

- 开发环境 `DEBUG=True`、`ALLOWED_HOSTS=['*']`、`CORS_ALLOW_ALL_ORIGINS=True`，生产部署请务必收紧。
- API Key 目前硬编码在 `settings.py` 中，生产环境建议改用环境变量管理。
