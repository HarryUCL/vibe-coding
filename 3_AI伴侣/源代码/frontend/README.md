# 心屿 · AI 伴侣 前端

原生 **TypeScript + HTML + CSS**，无任何 UI 框架、无打包器。浏览器原生 ES Module 直接加载 `tsc` 产物。

## 目录结构

```
frontend/
├─ index.html              单页外壳（三个视图都挂在这里）
├─ styles/main.css         全部样式（设计变量 + 组件 + 响应式）
├─ src/
│  ├─ app.ts               入口：登录态引导 + 路由守卫
│  ├─ api.ts               fetch 封装、ApiError、任务轮询
│  ├─ copy.ts              女友口吻文案（与后端 error_copy.py 同源）
│  ├─ dom.ts               DOM 工具、图标、Toast、时间格式化
│  ├─ store.ts             登录用户 / 女友 / 会话 id
│  ├─ types.ts             与 DRF 序列化字段一一对应
│  └─ views/
│     ├─ auth.ts           注册 / 登录
│     ├─ create.ts         创建女友三步（性格 → 命名 → 头像）
│     └─ chat.ts           聊天（消息列表 + 输入框 + 正在输入）
├─ scripts/build.mjs       构建：tsc → 拷贝 html/css → 产物自检
├─ scripts/smoke.mjs       真实 Chrome 端到端冒烟 + 截图
└─ dist/                   构建产物（Django 直接托管）
```

## 构建与运行

```bash
cd frontend
npm install
npm run build      # 产出 dist/，包含 js、css、index.html
```

前端不需要独立服务器：构建完启动 Django，打开 `http://127.0.0.1:8000/` 即可。

```bash
cd ../backend
python manage.py runserver 8000
```

改样式或逻辑时开一个 watch 终端，刷新浏览器就生效（Python 服务不用重启）：

```bash
npm run watch
```

### 前后端分端口调试（可选）

用任意静态服务器（如 VS Code Live Server）打开 `dist/` 时，需要告诉前端后端地址：

```html
<!-- dist/index.html 的 <html> 上加属性，或用构建前的 index.html -->
<html lang="zh-CN" data-api-base="http://127.0.0.1:8000">
```

后端默认放行 `localhost` / `127.0.0.1` 任意端口的 CORS 请求（`settings.CORS_ALLOW_LOCALHOST`，仅在 DEBUG 下默认开启）。Session Cookie 走 `credentials: include`。

## 三个页面

**1. 注册 / 登录**（`#/auth`）
分段控件切换；用户名 3-30 位（支持中文，与后端 `\w` 一致）；密码 ≥6 位且不能纯数字；密码可见性切换；失败时在按钮上方显示一条女友口吻的错误条（带轻微抖动）。

**2. 创建女友**（`#/create`）
三步 stepper，可回退，进度条联动：

| 步骤 | 内容 | 校验 |
|---|---|---|
| 性格 | 4 选 1 卡片，选中后展示该性格的示例台词 | 必选 |
| 命名 | 输入框 + 实时字数 + 推荐名字 chips | 1-20 字符 |
| 头像 | 点击或拖拽上传，圆形预览，可移除 | 扩展名/MIME + 文件头魔数 + ≤2MB |

头像非法时**不发请求**，直接给女友口吻提示（文案取自 `copy.ts`，与后端一致）。

**3. 聊天**（`#/chat`）

- 消息按时间分组（>5 分钟插入时间分隔），进入页面自动恢复最近会话历史
- 发送后立刻插入自己的气泡（乐观渲染），接口 202 后把 `task_id` 推进队列
- **队列串行轮询**：后端 worker 串行生成，前端按序等待，回复顺序与发送顺序一致
- **正在输入**：队列非空时显示三点动画气泡 + 顶栏状态变「正在输入…」；输入框始终可用，可连续输入排队
- 失败时插入一条红色气泡展示后端返回的 `error_copy`，不污染正常消息
- Enter 发送 / Shift+Enter 换行；中文输入法确认候选词时不会误发送
- 会话过期（401）自动退回登录页

## 路由与守则

hash 只做记录，真正落点由登录态决定：未登录 → `#/auth`；已登录无女友 → `#/create`；有女友 → `#/chat`。直接手输 `#/chat` 也会被纠正，不会出现空页面。

## 端到端冒烟

需要本机 Chrome（脚本用 `playwright-core` 驱动，不下载额外浏览器）：

```bash
# 终端 A
cd ../backend && python manage.py runserver 8000

# 终端 B
cd frontend
npm run build
npm run smoke                       # 默认 http://127.0.0.1:8000
SMOKE_URL=http://127.0.0.1:8131 npm run smoke   # 指定端口
```

脚本会真实走一遍 **注册 → 选性格 → 命名 → 上传非法文件（应被拦）→ 上传合法头像 → 对话 → 连发排队 → 刷新恢复历史 → 390×844 窄屏**，同时监听 `console.error`、`pageerror`、任意 4xx/5xx 请求。有任何一条即判失败，并在 `.smoke/` 留截图。

Chrome 不在默认路径时：`CHROME_PATH="D:\...\chrome.exe" npm run smoke`。

## 兼容性

- Chrome / Edge 最新版、Safari 14+（未使用 `:has()`、`aspect-ratio`、`dialog` 等新特性）
- `backdrop-filter` 带 `-webkit-` 前缀；`100dvh` 带 `100vh` 兜底
- 移动端适配 `env(safe-area-inset-*)`，窄屏（<560px）全屏铺满
- 尊重 `prefers-reduced-motion`

## 已知限制

1. 只渲染纯文本，消息里的 Markdown / 表情图片不会解析（后端返回什么就显示什么）。
2. 不做多会话切换，始终续用最近一个会话（后端支持多会话，UI 未展开）。
3. 排队中的消息没有"撤回"，发出即入库。
4. `dist/` 不入库（见 `.gitignore`），部署前必须 `npm run build`。
