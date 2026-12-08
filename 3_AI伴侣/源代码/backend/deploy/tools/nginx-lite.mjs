/**
 * nginx-lite —— 把 deploy/nginx.conf 的路由规则用 Node 复刻一遍。
 *
 * 只为一件事：在没有 Nginx 的开发机上验证「URL 布局」是否和生产一致，
 * 避免上 VM 才发现 /js/ 打到 Django、/media/ 路径对不上这类问题。
 *
 * 复刻的规则（与 nginx.conf 一一对应）：
 *   /api/      → 反代 127.0.0.1:8000（保留前缀、透传 Cookie、413 由 3m 限制拦）
 *   /media/    → backend/media/（alias）
 *   /static/   → backend/staticfiles/（alias）
 *   /js/ /css/ → dist/，**不存在则 404**（不回落 index.html）
 *   /index.html → Cache-Control: no-cache
 *   其它       → dist/ 命中则直出，否则回落 index.html（SPA 兜底）
 *   隐藏文件   → 403
 *
 * 用法：
 *   node deploy/tools/nginx-lite.mjs <dist> <backend> [port] [upstream]
 * 生产请勿使用本脚本，用真 Nginx。
 */
import http from "node:http";
import { createReadStream, statSync, existsSync } from "node:fs";
import path from "node:path";

const [distDir, backendDir, portArg, upstreamArg] = process.argv.slice(2);
if (!distDir || !backendDir) {
  console.error("用法: node nginx-lite.mjs <frontend/dist> <backend> [port=8080] [upstream=http://127.0.0.1:8000]");
  process.exit(1);
}

const DIST = path.resolve(distDir);
const BACKEND = path.resolve(backendDir);
const PORT = Number(portArg || 8080);
const UPSTREAM = new URL(upstreamArg || "http://127.0.0.1:8000");
const MAX_BODY = 3 * 1024 * 1024; // client_max_body_size 3m

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".map": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

function sendFile(req, res, file, { cache, notFound = false } = {}) {
  if (!file || !existsSync(file) || !statSync(file).isFile()) {
    if (notFound) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      return res.end("404 Not Found\n");
    }
    return false;
  }
  const ext = path.extname(file).toLowerCase();
  const headers = {
    "Content-Type": MIME[ext] || "application/octet-stream",
    "Content-Length": statSync(file).size,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
  };
  if (cache) headers["Cache-Control"] = cache;
  res.writeHead(200, headers);
  if (req.method === "HEAD") return res.end();
  createReadStream(file).pipe(res);
  return true;
}

function proxy(req, res, body) {
  const target = {
    hostname: UPSTREAM.hostname,
    port: UPSTREAM.port || 80,
    path: req.url,
    method: req.method,
    headers: {
      ...req.headers,
      host: req.headers.host,
      "x-real-ip": req.socket.remoteAddress || "",
      "x-forwarded-proto": "http",
      "x-forwarded-host": req.headers.host || "",
    },
  };

  const upstream = http.request(target, (up) => {
    const headers = { ...up.headers };
    if (headers["set-cookie"]) headers["set-cookie"] = up.headers["set-cookie"];
    res.writeHead(up.statusCode || 502, headers);
    up.pipe(res);
  });

  upstream.on("error", (err) => {
    console.error("[proxy error]", err.message);
    res.writeHead(502, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ code: "BAD_GATEWAY", message: "上游不可达" }));
  });

  if (body) upstream.end(body);
  else req.pipe(upstream);
}

function safeJoin(root, urlPath) {
  const relPath = urlPath.startsWith("/") ? urlPath : `/${urlPath}`;
  const target = path.resolve(root, `.${relPath}`);
  const rel = path.relative(root, target);
  if (rel.startsWith("..") || path.isAbsolute(rel)) return null; // 越界
  return target;
}

const server = http.createServer((req, res) => {
  const url = decodeURIComponent((req.url || "/").split("?")[0]);

  // 隐藏文件
  if (/\/\.[^/]/.test(url) && !url.startsWith("/.well-known/")) {
    res.writeHead(403, { "Content-Type": "text/plain; charset=utf-8" });
    return res.end("403 Forbidden\n");
  }

  // 与 Nginx 一致：先看 Content-Length，超限直接 413（不读完请求体）
  const declared = Number(req.headers["content-length"] || 0);
  if (declared > MAX_BODY) {
    res.writeHead(413, { "Content-Type": "text/html; charset=utf-8", Connection: "close" });
    res.end("<html><body><h1>413 Request Entity Too Large</h1></body></html>\n");
    req.destroy();
    return;
  }

  // 读取请求体（含 413 判定）
  const chunks = [];
  let size = 0;
  let rejected = false;
  req.on("data", (chunk) => {
    if (rejected) return;
    size += chunk.length;
    if (size > MAX_BODY) {
      rejected = true;
      res.writeHead(413, { "Content-Type": "text/html; charset=utf-8" });
      res.end("<html><body><h1>413 Request Entity Too Large</h1></body></html>\n");
      req.destroy();
      return;
    }
    chunks.push(chunk);
  });

  req.on("end", () => {
    if (rejected) return;
    const body = chunks.length ? Buffer.concat(chunks) : undefined;

    if (url === "/api" || url.startsWith("/api/")) return proxy(req, res, body);

    if (url.startsWith("/media/")) {
      const target = safeJoin(path.join(BACKEND, "media"), url.slice("/media/".length));
      return sendFile(req, res, target, { cache: "public, max-age=604800", notFound: true });
    }

    if (url.startsWith("/static/")) {
      const target = safeJoin(path.join(BACKEND, "staticfiles"), url.slice("/static/".length));
      return sendFile(req, res, target, { cache: "public, max-age=2592000", notFound: true });
    }

    if (url.startsWith("/js/") || url.startsWith("/css/")) {
      return sendFile(req, res, safeJoin(DIST, url), { cache: "public, max-age=3600", notFound: true });
    }

    if (url === "/index.html") {
      return sendFile(req, res, path.join(DIST, "index.html"), { cache: "no-cache", notFound: true });
    }

    // try_files $uri $uri/ /index.html
    const direct = safeJoin(DIST, url);
    if (direct && sendFile(req, res, direct, { cache: "public, max-age=3600" })) return;
    if (sendFile(req, res, path.join(DIST, "index.html"), { cache: "no-cache", notFound: true })) return;
  });
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`nginx-lite: http://127.0.0.1:${PORT}  root=${DIST}  /api/ -> ${UPSTREAM.href}`);
});
