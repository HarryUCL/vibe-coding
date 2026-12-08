/**
 * API 层：所有请求集中在这里。
 * 错误一律抛 ApiError，message 已是「女友口吻」——后端返回什么就透传什么，
 * 只有网络层失败才用本地文案兜底。
 */
import { comfort } from "./copy.js";
import type {
  ChatMessage,
  ChatSession,
  Partner,
  Personality,
  SendMessageResult,
  TaskStatus,
  User,
} from "./types.js";

/** 允许通过 <html data-api-base="http://127.0.0.1:8000"> 指定后端地址（前后端分端口开发时用） */
const API_BASE = (document.documentElement.dataset.apiBase || "").replace(/\/$/, "");

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly detail: unknown;

  constructor(code: string, message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.detail = detail;
  }
}

let personalityProvider: () => Personality | null = () => null;

/** 由 app 注入：让网络错误也能用当前女友的口吻说话 */
export function setPersonalityProvider(fn: () => Personality | null): void {
  personalityProvider = fn;
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  timeout?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, timeout = 20000 } = options;

  const headers: Record<string, string> = { Accept: "application/json" };
  let payload: BodyInit | undefined;

  if (body instanceof FormData) {
    payload = body; // 交给浏览器自动带 boundary
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);

  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      method,
      headers,
      body: payload,
      credentials: "include",
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (error) {
    const aborted = error instanceof DOMException && error.name === "AbortError";
    const situation = aborted ? "timeout" : "network";
    throw new ApiError(
      aborted ? "TIMEOUT" : "NETWORK",
      comfort(personalityProvider(), situation),
      0,
    );
  } finally {
    window.clearTimeout(timer);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const payloadObj = (data ?? {}) as { code?: string; message?: string; detail?: unknown };
    const message =
      typeof payloadObj.message === "string" && payloadObj.message.trim()
        ? payloadObj.message
        : comfort(personalityProvider(), response.status === 429 ? "rate_limited" : "generic");
    throw new ApiError(
      typeof payloadObj.code === "string" ? payloadObj.code : `HTTP_${response.status}`,
      message,
      response.status,
      payloadObj.detail,
    );
  }

  return (data ?? {}) as T;
}

/* ------------------------------- 认证 ------------------------------- */

export const api = {
  register(username: string, password: string): Promise<{ user: User }> {
    return request("/api/auth/register/", { method: "POST", body: { username, password } });
  },

  login(username: string, password: string): Promise<{ user: User }> {
    return request("/api/auth/login/", { method: "POST", body: { username, password } });
  },

  logout(): Promise<void> {
    return request("/api/auth/logout/", { method: "POST" });
  },

  me(): Promise<{ user: User }> {
    return request("/api/auth/me/");
  },

  /** 登录态探测：匿名也返回 200，避免控制台出现 401 错误 */
  session(): Promise<{ authenticated: boolean; user: User | null }> {
    return request("/api/auth/session/");
  },

  /* ------------------------------- 女友 ------------------------------- */

  getPartner(): Promise<{ partner: Partner }> {
    return request("/api/partner/");
  },

  createPartner(form: FormData): Promise<{ partner: Partner }> {
    return request("/api/partner/", { method: "POST", body: form, timeout: 30000 });
  },

  updateAvatar(form: FormData): Promise<{ partner: Partner }> {
    return request("/api/partner/avatar/", { method: "POST", body: form, timeout: 30000 });
  },

  /* ------------------------------- 对话 ------------------------------- */

  getSessions(): Promise<{ sessions: ChatSession[] }> {
    return request("/api/chat/sessions/");
  },

  getMessages(sessionId: number, afterId?: number): Promise<{ session_id: number; messages: ChatMessage[] }> {
    const query = afterId ? `?after_id=${afterId}` : "";
    return request(`/api/chat/sessions/${sessionId}/messages/${query}`);
  },

  sendMessage(content: string, sessionId?: number | null): Promise<SendMessageResult> {
    const body: Record<string, unknown> = { content };
    if (sessionId) body.session_id = sessionId;
    return request("/api/chat/messages/", { method: "POST", body, timeout: 30000 });
  },

  taskStatus(taskId: string): Promise<TaskStatus> {
    return request(`/api/chat/messages/task/${encodeURIComponent(taskId)}/`, { timeout: 15000 });
  },
};

/* --------------------------- 任务状态轮询 --------------------------- */

const POLL_INTERVALS = [600, 800, 1000, 1200, 1500];
const POLL_MAX_MS = 120000;

/**
 * 轮询 AI 生成结果，直到 done / failed。
 * 首次间隔短（本地 mock 模型几乎瞬时完成），之后逐步退避，最长 120 秒。
 */
export async function waitForTask(
  taskId: string,
  onProgress?: (status: TaskStatus) => void,
): Promise<TaskStatus> {
  const startedAt = Date.now();
  let round = 0;

  for (;;) {
    const status = await api.taskStatus(taskId);
    onProgress?.(status);

    if (status.status === "done" || status.status === "failed") {
      return status;
    }
    if (Date.now() - startedAt > POLL_MAX_MS) {
      throw new ApiError("TIMEOUT", comfort(personalityProvider(), "timeout"), 0);
    }

    const delay = POLL_INTERVALS[Math.min(round, POLL_INTERVALS.length - 1)];
    round += 1;
    await new Promise<void>((resolve) => window.setTimeout(resolve, delay));
  }
}
