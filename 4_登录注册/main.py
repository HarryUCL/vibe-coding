import hashlib
import secrets
import sqlite3
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"
TEMPLATES_DIR = BASE_DIR / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app = FastAPI(title="登录注册聊天")
app.add_middleware(
    SessionMiddleware,
    secret_key="please-change-me-in-production",
    same_site="lax",
)


# ---------- 数据库 ----------

def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username      TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                salt          TEXT NOT NULL,
                created_at    TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


init_db()


# ---------- 密码处理 ----------

def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """返回 (哈希, 盐)。"""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    )
    return digest.hex(), salt


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    digest, _ = hash_password(password, salt)
    return secrets.compare_digest(digest, expected_hash)


# ---------- 认证辅助 ----------

def current_username(request: Request) -> str | None:
    return request.session.get("username")


def require_login(request: Request) -> str:
    username = current_username(request)
    if not username:
        raise HTTPException(status_code=401, detail="请先登录")
    return username


# ---------- 聊天机器人 ----------

def bot_reply(message: str) -> str:
    if "你好" in message:
        return "你好，我在"
    return "我在呢"


# ---------- 页面路由 ----------

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    if current_username(request):
        return RedirectResponse(url="/chat", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request, error: str | None = None):
    return templates.TemplateResponse(
        request, "register.html", {"error": error}
    )


@app.post("/register")
def register(
    request: Request,
    username: str = Form(...),
    secret: str = Form(...),
):
    username = username.strip()
    if not username:
        return templates.TemplateResponse(
            request, "register.html", {"error": "用户名不能为空"}, status_code=400
        )
    if not secret:
        return templates.TemplateResponse(
            request, "register.html", {"error": "秘钥不能为空"}, status_code=400
        )

    password_hash, salt = hash_password(secret)
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)",
                (username, password_hash, salt),
            )
    except sqlite3.IntegrityError:
        return templates.TemplateResponse(
            request,
            "register.html",
            {"error": "该用户名已被注册"},
            status_code=400,
        )

    # 注册成功后自动登录并进入聊天
    request.session["username"] = username
    return RedirectResponse(url="/chat", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str | None = None):
    if current_username(request):
        return RedirectResponse(url="/chat", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"error": error})


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    username = username.strip()
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

    if row is None or not verify_password(password, row["salt"], row["password_hash"]):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "用户名或密码错误"},
            status_code=400,
        )

    request.session["username"] = username
    return RedirectResponse(url="/chat", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request):
    username = require_login(request)
    return templates.TemplateResponse(
        request,
        "chat.html",
        {"username": username, "greeting": f"早，{username}"},
    )


# ---------- 聊天 API ----------

@app.post("/api/chat")
async def api_chat(request: Request):
    require_login(request)
    payload = await request.json()
    message = (payload.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="消息不能为空")
    return JSONResponse({"reply": bot_reply(message)})


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
