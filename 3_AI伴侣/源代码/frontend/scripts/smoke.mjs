/**
 * 端到端冒烟脚本（真实 Chrome，无头）。
 *
 * 前置：后端已启动 + 前端已构建。
 *   cd backend && python manage.py runserver 8000
 *   cd frontend && npm run build && npm run smoke
 *
 * 覆盖：注册 → 选性格 → 命名 → 上传头像（含非法格式拦截）→ 对话（含正在输入/排队）→ 刷新恢复历史
 * 同时收集 console 报错、页面异常、4xx/5xx 请求 —— 有任意一条即视为不通过。
 */
import { chromium } from "playwright-core";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url)).replace(/scripts$/, "");
const BASE = process.env.SMOKE_URL || "http://127.0.0.1:8000";
const CHROME =
  process.env.CHROME_PATH || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const SHOTS = join(root, ".smoke");

const problems = [];
const steps = [];

function ok(message) {
  steps.push(`  ✓ ${message}`);
}
function fail(message) {
  steps.push(`  ✗ ${message}`);
  problems.push(message);
}

const PNG_1PX =
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";

await mkdir(SHOTS, { recursive: true });
const avatarPath = join(SHOTS, "avatar.png");
const badPath = join(SHOTS, "avatar.txt");
await writeFile(avatarPath, Buffer.from(PNG_1PX, "base64"));
await writeFile(badPath, "not an image", "utf8");

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const context = await browser.newContext({
  viewport: { width: 430, height: 900 },
  deviceScaleFactor: 2,
  locale: "zh-CN",
});
const page = await context.newPage();

page.on("console", (msg) => {
  if (msg.type() === "error") problems.push(`console.error: ${msg.text()}`);
});
page.on("pageerror", (err) => problems.push(`pageerror: ${err.message}`));
page.on("requestfailed", (req) => {
  problems.push(`requestfailed: ${req.url()} ${req.failure()?.errorText ?? ""}`);
});
page.on("response", (res) => {
  if (res.status() >= 400) problems.push(`http ${res.status()}: ${res.url()}`);
});

const username = `smoke_${Date.now().toString().slice(-8)}`;

/** 截图前等一下入场动画，否则拍到的是半透明中间帧 */
const shot = async (name) => {
  await page.waitForTimeout(480);
  await page.screenshot({ path: join(SHOTS, name) });
};

try {
  /* ------------------------------ 1. 注册/登录页 ------------------------------ */
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".auth__title", { timeout: 15000 });
  ok("打开根路径，落到注册/登录页");
  await shot("01-auth.png");

  await page.locator(".seg__item").nth(1).click();
  await page.fill("#username", username);
  await page.fill("#password", "Passw0rd!");
  await shot("02-register.png");
  await page.locator('button[type="submit"]').click();

  /* ------------------------------ 2. 创建女友 ------------------------------ */
  await page.waitForSelector(".persona-grid", { timeout: 20000 });
  ok("注册成功，进入创建女友第 1 步");

  await page.locator(".persona").nth(1).click(); // 火爆任性
  await shot("03-persona.png");
  await page.locator(".create__foot .btn--primary").click();

  const nameInput = page.locator("#partner-name");
  await nameInput.waitFor({ timeout: 8000 });
  ok("进入第 2 步（命名）");
  await nameInput.fill("小棠");
  await page.locator(".create__foot .btn--primary").click();

  /* --------------------------- 3. 头像：先错误后正确 --------------------------- */
  await page.locator(".uploader").waitFor({ timeout: 8000 });
  ok("进入第 3 步（上传头像）");

  await page.locator('input[type="file"]').setInputFiles(badPath);
  const errorCopy = await page.locator(".create__error .form-error").first().textContent({ timeout: 8000 });
  if (errorCopy && errorCopy.trim().length > 0) ok(`非法格式被拦截，提示：${errorCopy.trim()}`);
  else fail("非法格式没有给出提示");

  await page.locator('input[type="file"]').setInputFiles(avatarPath);
  await page.waitForSelector(".uploader__frame img", { timeout: 8000 });
  ok("合法 PNG 预览成功");
  await shot("04-avatar.png");

  await page.locator(".create__foot .btn--primary").click();

  /* ------------------------------ 4. 聊天 ------------------------------ */
  await page.waitForSelector(".composer__input", { timeout: 25000 });
  ok("创建成功，进入聊天页");
  await shot("05-chat-empty.png");

  const aiBubbles = page.locator('.msg:not(.msg--user) .bubble:not(.bubble--typing)');
  const before = await aiBubbles.count();

  await page.fill(".composer__input", "我叫小林，我喜欢猫");
  await page.keyboard.press("Enter");

  // 正在输入状态（至少出现过一次）
  const typingSeen = await page
    .waitForSelector(".bubble--typing", { timeout: 4000 })
    .then(() => true)
    .catch(() => false);
  if (typingSeen) ok("AI 生成期间出现「正在输入」");
  else fail("没有观察到「正在输入」状态");

  await page.waitForFunction(
    (count) =>
      document.querySelectorAll(".msg:not(.msg--user) .bubble:not(.bubble--typing)").length > count,
    before,
    { timeout: 30000 },
  );
  ok("第一条消息收到 AI 回复");
  await shot("06-chat.png");

  // 排队：连发两条，输入框不被禁用
  await page.fill(".composer__input", "我生日是 5 月 20 日");
  await page.keyboard.press("Enter");
  await page.fill(".composer__input", "你还记得我喜欢什么吗");
  await page.keyboard.press("Enter");

  const disabledWhileBusy = await page.locator(".composer__input").isDisabled();
  if (!disabledWhileBusy) ok("生成期间输入框仍可继续输入");
  else fail("生成期间输入框被禁用，无法排队");

  await page.waitForFunction(
    (count) =>
      document.querySelectorAll(".msg:not(.msg--user) .bubble:not(.bubble--typing)").length >= count,
    before + 3,
    { timeout: 40000 },
  );
  ok("连发的两条都收到回复（排队生效）");
  await shot("07-chat-queue.png");

  /* --------------------------- 5. 刷新恢复历史 --------------------------- */
  await page.reload({ waitUntil: "networkidle" });
  await page.waitForSelector(".composer__input", { timeout: 20000 });
  const restored = await page.locator(".msg").count();
  if (restored >= 6) ok(`刷新后恢复历史消息 ${restored} 条`);
  else fail(`刷新后历史消息只有 ${restored} 条`);

  const headerName = await page.locator(".chat__name").textContent();
  if (headerName && headerName.trim() === "小棠") ok("顶栏展示女友名字");
  else fail(`顶栏名字异常：${headerName}`);

  await shot("08-chat-reload.png");

  /* ------------------------------ 6. 移动端 ------------------------------ */
  const mobile = await context.newPage();
  await mobile.setViewportSize({ width: 390, height: 844 });
  const mobileErrors = [];
  mobile.on("pageerror", (err) => mobileErrors.push(err.message));
  await mobile.goto(BASE, { waitUntil: "networkidle" });
  await mobile.waitForSelector(".composer__input, .auth__title", { timeout: 15000 });
  await mobile.screenshot({ path: join(SHOTS, "09-mobile.png") });
  if (mobileErrors.length === 0) ok("390×844 窄屏渲染无异常");
  else fail(`窄屏下出现页面异常：${mobileErrors.join("; ")}`);
  await mobile.close();
} catch (error) {
  fail(`流程中断：${error.message}`);
  await page.screenshot({ path: join(SHOTS, "99-failure.png") }).catch(() => {});
} finally {
  await browser.close();
}

process.stdout.write(`\n[smoke] ${BASE}\n${steps.join("\n")}\n`);
process.stdout.write(`[smoke] 截图目录：${SHOTS}\n`);

if (problems.length > 0) {
  process.stdout.write(`\n[smoke] 发现 ${problems.length} 个问题：\n`);
  for (const item of problems) process.stdout.write(`  - ${item}\n`);
  process.exit(1);
}
process.stdout.write("\n[smoke] 通过\n");
