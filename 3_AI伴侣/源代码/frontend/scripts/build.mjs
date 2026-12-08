/**
 * 构建脚本：清空 dist → tsc 编译 → 拷贝 index.html / styles。
 * 不引入打包器：浏览器原生 ES Module 直接加载 dist/js 下的产物。
 */
import { cp, mkdir, readFile, rm, writeFile, access } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url)).replace(/scripts$/, "");
const dist = join(root, "dist");

async function exists(p) {
  try {
    await access(p);
    return true;
  } catch {
    return false;
  }
}

const log = (msg) => process.stdout.write(`[build] ${msg}\n`);

await rm(dist, { recursive: true, force: true });
await mkdir(join(dist, "js"), { recursive: true });

log("编译 TypeScript …");
const tsc = spawnSync(
  process.platform === "win32" ? "npx.cmd" : "npx",
  ["tsc", "-p", "tsconfig.json"],
  { cwd: root, stdio: "inherit", shell: process.platform === "win32" },
);
if (tsc.status !== 0) {
  log("TypeScript 编译失败");
  process.exit(tsc.status ?? 1);
}

log("拷贝静态资源 …");
await cp(join(root, "styles"), join(dist, "css"), { recursive: true });

const html = await readFile(join(root, "index.html"), "utf8");
await writeFile(join(dist, "index.html"), html, "utf8");

// 产物自检：任何一个缺失都会导致页面上出现 404 死链
const required = ["index.html", "css/main.css", "js/app.js", "js/api.js", "js/views/auth.js", "js/views/create.js", "js/views/chat.js"];
const missing = [];
for (const rel of required) {
  if (!(await exists(join(dist, rel)))) missing.push(rel);
}
if (missing.length) {
  log(`产物缺失：${missing.join(", ")}`);
  process.exit(1);
}

log(`完成 → ${dist}`);
