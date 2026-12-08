# 登录注册聊天网站

用 FastAPI 构建的简单聊天网站，包含登录注册功能。

## 功能

- **注册**：只需输入用户名和秘钥（秘钥即密码）
- **登录**：验证用户名和密码是否正确
- **聊天**：
  - 登录成功后进入聊天框，对面主动发送「早，用户名」
  - 发送「你好」时，对面回复「你好，我在」

## 运行

```bash
pip install -r requirements.txt
python main.py
```

然后打开浏览器访问 http://127.0.0.1:8000

## 目录结构

```
├── main.py           # FastAPI 主程序
├── requirements.txt  # 依赖
├── users.db          # SQLite 数据库（首次运行自动创建）
└── templates/
    ├── base.html     # 基础模板
    ├── login.html    # 登录页
    ├── register.html # 注册页
    └── chat.html     # 聊天页
```

## 说明

- 用户数据存储在本地 SQLite 数据库（`users.db`）中
- 密码使用 PBKDF2 + 随机盐进行哈希存储，不保存明文
- 登录状态通过服务端 Session 维持

> 注意：`main.py` 中的 `SessionMiddleware` 使用了一个示例密钥，生产环境请替换为随机安全密钥。
