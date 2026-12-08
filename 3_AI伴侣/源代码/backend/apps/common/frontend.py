"""前端构建产物托管。

生产环境应由 Nginx 直接托管 `frontend/dist`（见 deploy/nginx.conf），
这里的实现用于开发期和单机演示：`python manage.py runserver` 后访问 `/` 即是前端页面。
"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse

INDEX_FILE = "index.html"

_BUILD_HINT = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>前端还没构建</title>
<style>
  body{margin:0;min-height:100vh;display:grid;place-items:center;background:#fff7f3;
       font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#3a2a28}
  .box{max-width:520px;padding:36px 32px;background:#fff;border-radius:20px;
       box-shadow:0 20px 50px -20px rgba(84,54,48,.3)}
  h1{margin:0 0 10px;font-size:20px}
  p{margin:0 0 14px;line-height:1.7;color:#7c6763;font-size:14px}
  code{display:block;padding:12px 14px;background:#fff7f3;border:1px solid #f2ddd6;
       border-radius:10px;font-size:13px;color:#d95845;margin-bottom:8px}
</style></head>
<body><div class="box">
  <h1>前端还没构建</h1>
  <p>后端服务已就绪，只差把 TypeScript 编译一遍：</p>
  <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code>
  <p>构建完成后刷新本页即可。接口索引在 <a href="/api/">/api/</a>。</p>
</div></body></html>
"""


def _dist_root() -> Path:
    return Path(settings.FRONTEND_DIST_DIR).resolve()


def serve_index(request):
    """根路径返回前端 SPA 入口。未构建时给出可执行的提示，而不是 404。"""
    index = _dist_root() / INDEX_FILE
    if not index.is_file():
        return HttpResponse(_BUILD_HINT, status=503, content_type="text/html; charset=utf-8")

    response = FileResponse(open(index, "rb"), content_type="text/html; charset=utf-8")
    # HTML 不缓存：改版后用户刷新就能拿到新资源引用
    response["Cache-Control"] = "no-store"
    return response


def serve_asset(request, resource: str = "", prefix: str = ""):
    """js / css 等静态资源，带路径穿越防护。

    prefix 用来补回 dist 内的目录层级（URL `/js/app.js` 对应 `dist/js/app.js`）。
    """
    root = _dist_root()
    relative = f"{prefix}/{resource}" if prefix else resource
    target = (root / relative).resolve()

    try:
        target.relative_to(root)  # 越界（../）直接拒绝
    except ValueError:
        raise Http404("invalid asset path")

    if not target.is_file():
        raise Http404("asset not found")

    content_type, _ = mimetypes.guess_type(str(target))
    response = FileResponse(open(target, "rb"), content_type=content_type or "application/octet-stream")
    response["Cache-Control"] = "no-store" if settings.DEBUG else "public, max-age=3600"
    return response
