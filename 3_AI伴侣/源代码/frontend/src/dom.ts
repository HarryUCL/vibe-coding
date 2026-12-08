/** 极简 DOM 工具：不引框架，但把创建元素、图标、Toast 收敛到一处。 */

type Child = Node | string | null | undefined | false;

type Attrs = {
  class?: string;
  text?: string;
  /** 仅用于内置图标等可信常量，绝不拼接用户输入 */
  html?: string;
  dataset?: Record<string, string>;
  on?: Record<string, EventListener>;
  [key: string]: unknown;
};

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Attrs = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);

  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;

    if (key === "class") {
      node.className = String(value);
    } else if (key === "text") {
      node.textContent = String(value);
    } else if (key === "html") {
      node.innerHTML = String(value);
    } else if (key === "dataset") {
      Object.assign(node.dataset, value as Record<string, string>);
    } else if (key === "on") {
      for (const [event, handler] of Object.entries(value as Record<string, EventListener>)) {
        node.addEventListener(event, handler);
      }
    } else if (key === "value") {
      (node as unknown as { value: string }).value = String(value);
    } else if (key === "checked" || key === "disabled" || key === "selected") {
      (node as unknown as Record<string, boolean>)[key] = Boolean(value);
    } else {
      node.setAttribute(key, value === true ? "" : String(value));
    }
  }

  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    node.append(typeof child === "string" ? document.createTextNode(child) : child);
  }

  return node;
}

export function clear(node: Element): void {
  while (node.firstChild) node.removeChild(node.firstChild);
}

/* ------------------------------- 图标 ------------------------------- */

const svg = (path: string, extra = ""): string =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${path}</svg>`;

export const ICONS = {
  heart: svg(
    `<path d="M12 20.4c-1.6-1.2-7.2-5.3-7.2-9.4A4.2 4.2 0 0 1 12 8.3a4.2 4.2 0 0 1 7.2 2.7c0 4.1-5.6 8.2-7.2 9.4z" fill="currentColor" stroke="none"/>`,
  ),
  eye: svg(`<path d="M2.4 12S5.8 5.8 12 5.8 21.6 12 21.6 12 18.2 18.2 12 18.2 2.4 12 2.4 12z"/><circle cx="12" cy="12" r="2.9"/>`),
  eyeOff: svg(
    `<path d="M4 4l16 16"/><path d="M9.7 5.9A10.6 10.6 0 0 1 12 5.7c6.2 0 9.6 6.3 9.6 6.3a17 17 0 0 1-3.2 4"/><path d="M6.4 7.9A17 17 0 0 0 2.4 12s3.4 6.3 9.6 6.3a10.3 10.3 0 0 0 3.3-.54"/><path d="M9.9 10.1a2.9 2.9 0 0 0 4 4"/>`,
  ),
  check: svg(`<path d="M4.8 12.6l4.4 4.4 10-10.2"/>`),
  arrowLeft: svg(`<path d="M14.8 5.4L8.2 12l6.6 6.6"/>`),
  arrowRight: svg(`<path d="M9.2 5.4L15.8 12l-6.6 6.6"/>`),
  send: svg(`<path d="M4.2 11.7l15.4-7-4.1 14.9-4-5.2-7.3-2.7z"/>`),
  close: svg(`<path d="M6 6l12 12M18 6L6 18"/>`),
  more: svg(`<circle cx="5.4" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="18.6" cy="12" r="1.5" fill="currentColor" stroke="none"/>`),
  logout: svg(`<path d="M15 5.4h3.2a1.8 1.8 0 0 1 1.8 1.8v9.6a1.8 1.8 0 0 1-1.8 1.8H15"/><path d="M10.6 8.4L7 12l3.6 3.6"/><path d="M7 12h8.2"/>`),
  image: svg(`<rect x="3.4" y="4.8" width="17.2" height="14.4" rx="3"/><circle cx="9" cy="10" r="1.6"/><path d="M4.4 16.4l4.3-3.6 3.4 3 2.6-2.3 4.6 3.9"/>`),
  alert: svg(`<circle cx="12" cy="12" r="8.6"/><path d="M12 8.2v5"/><circle cx="12" cy="16.2" r="1" fill="currentColor" stroke="none"/>`),
  lock: svg(`<rect x="4.8" y="10.4" width="14.4" height="9.2" rx="2.6"/><path d="M8.4 10.4V8.2a3.6 3.6 0 0 1 7.2 0v2.2"/>`),
  user: svg(`<circle cx="12" cy="8.4" r="3.6"/><path d="M4.8 19.6a7.4 7.4 0 0 1 14.4 0"/>`),
  sparkle: svg(`<path d="M12 4.4l1.6 4.6 4.6 1.6-4.6 1.6L12 16.8l-1.6-4.6L5.8 10.6l4.6-1.6L12 4.4z" fill="currentColor" stroke="none"/>`),
} as const;

export type IconName = keyof typeof ICONS;

export function icon(name: IconName, cls?: string): HTMLSpanElement {
  const span = el("span", { class: cls ? `icon ${cls}` : "icon", html: ICONS[name] });
  span.setAttribute("aria-hidden", "true");
  return span;
}

/* ------------------------------- Toast ------------------------------- */

let toastRoot: HTMLElement | null = null;
const activeToasts: HTMLElement[] = [];

function dropToast(node: HTMLElement): void {
  const index = activeToasts.indexOf(node);
  if (index >= 0) activeToasts.splice(index, 1);
  node.remove();
}

/** 切换视图时清场，避免上一个页面的提示飘到新页面上 */
export function clearToasts(): void {
  for (const node of [...activeToasts]) dropToast(node);
}

export function toast(message: string, kind: "info" | "error" = "info"): void {
  if (!toastRoot) toastRoot = document.getElementById("toast-root");
  if (!toastRoot) return;

  const node = el("div", { class: kind === "error" ? "toast toast--error" : "toast", text: message });
  toastRoot.append(node);
  activeToasts.push(node);

  // 最多同时两条，超出就把最早的挤掉
  while (activeToasts.length > 2) {
    const oldest = activeToasts[0];
    if (!oldest) break;
    dropToast(oldest);
  }

  const remove = (): void => {
    node.classList.add("is-out");
    window.setTimeout(() => dropToast(node), 240);
  };

  window.setTimeout(remove, kind === "error" ? 4200 : 2800);
}

/* ------------------------------ 时间格式 ------------------------------ */

const pad = (n: number): string => (n < 10 ? `0${n}` : String(n));

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function formatDay(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";

  const now = new Date();
  const sameDay = (a: Date, b: Date): boolean =>
    a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

  if (sameDay(date, now)) return "今天";
  const yesterday = new Date(now.getTime() - 86400000);
  if (sameDay(date, yesterday)) return "昨天";
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日`;
}
