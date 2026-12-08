/**
 * 聊天页。
 * 关键交互：
 * 1. 发送后立刻插入自己的气泡，接口返回 202 就把任务丢进队列；
 * 2. 队列串行轮询（后端 worker 也是串行生成，保证回复顺序与发送一致）；
 * 3. AI 生成期间显示「正在输入」，输入框不禁用，可以继续输入排队。
 */
import { ApiError, api, waitForTask } from "../api.js";
import { comfort } from "../copy.js";
import { clear, el, formatDay, formatTime, icon, toast } from "../dom.js";
import { state } from "../store.js";
import type { ChatMessage, Partner } from "../types.js";

const MAX_LEN = 1000;
const GROUP_WINDOW_MS = 5 * 60 * 1000;
/** 回复极快时（本地 mock 模型）也让「正在输入」露个脸，避免一闪而过 */
const MIN_TYPING_MS = 420;

export interface ChatOptions {
  onLogout: () => void;
  onNoPartner: () => void;
}

const sleep = (ms: number): Promise<void> => new Promise((resolve) => window.setTimeout(resolve, ms));

export function renderChat(container: HTMLElement, options: ChatOptions): void {
  if (!state.partner) {
    options.onNoPartner();
    return;
  }
  const partner: Partner = state.partner;

  clear(container);

  let sessionId: number | null = state.sessionId;
  const queue: string[] = [];
  const renderedIds = new Set<number>();
  let pumping = false;
  let typingEl: HTMLElement | null = null;
  let lastMessageAt = 0;
  let composing = false;
  let hasMessage = false;

  const personality = partner.personality;

  /* ------------------------------ 头部 ------------------------------ */

  const avatarText = el("span", { text: [...partner.name][0] ?? "她" });
  const avatarDot = el("span", { class: "avatar__dot" });
  const avatar = el("div", { class: "avatar" }, avatarText, avatarDot);

  if (partner.avatar_url) {
    const avatarImg = el("img", { src: partner.avatar_url, alt: partner.name }) as HTMLImageElement;
    avatarImg.addEventListener("load", () => avatarText.classList.add("is-hidden"));
    avatarImg.addEventListener("error", () => avatarImg.classList.add("is-hidden"));
    avatar.insertBefore(avatarImg, avatarDot);
  }

  const statusEl = el("div", { class: "chat__status", text: "在线" });
  const nameEl = el("div", { class: "chat__name", text: partner.name });

  const menu = el(
    "div",
    { class: "menu is-hidden" },
    el(
      "button",
      {
        class: "menu__item",
        type: "button",
        on: {
          click: () => {
            menu.classList.add("is-hidden");
            options.onLogout();
          },
        },
      },
      el("span", { html: icon("logout").innerHTML }),
      el("span", { text: "退出登录" }),
    ),
  );

  const menuBtn = el("button", {
    class: "icon-btn",
    type: "button",
    "aria-label": "更多",
    html: icon("more").innerHTML,
    on: {
      click: (event) => {
        event.stopPropagation();
        menu.classList.toggle("is-hidden");
      },
    },
  });

  const head = el(
    "div",
    { class: "chat__head" },
    avatar,
    el("div", { class: "chat__meta" }, nameEl, statusEl),
    menuBtn,
    menu,
  );

  const onDocClick = (): void => {
    if (!menu.isConnected) {
      document.removeEventListener("click", onDocClick);
      return;
    }
    menu.classList.add("is-hidden");
  };
  document.addEventListener("click", onDocClick);

  /* ------------------------------ 消息区 ------------------------------ */

  const msgs = el("div", { class: "msgs", role: "log", "aria-live": "polite" });

  /* ------------------------------ 输入区 ------------------------------ */

  const input = el("textarea", {
    class: "composer__input",
    rows: "1",
    maxlength: String(MAX_LEN),
    placeholder: `和${partner.name}说点什么…`,
    "aria-label": "输入消息",
  }) as HTMLTextAreaElement;

  const sendBtn = el("button", {
    class: "send-btn",
    type: "button",
    "aria-label": "发送",
    html: icon("send").innerHTML,
  }) as HTMLButtonElement;

  const composer = el("div", { class: "composer" }, el("div", { class: "composer__box" }, input, sendBtn));

  container.append(el("div", { class: "screen" }, el("div", { class: "chat" }, head, msgs, composer)));

  /* ------------------------------ 渲染工具 ------------------------------ */

  function aiAvatar(): HTMLElement {
    const label = el("span", { text: [...partner.name][0] ?? "她" });
    const node = el("div", { class: "msg__avatar" }, label);
    if (partner.avatar_url) {
      const img = el("img", { src: partner.avatar_url, alt: partner.name }) as HTMLImageElement;
      img.addEventListener("load", () => label.classList.add("is-hidden"));
      img.addEventListener("error", () => img.classList.add("is-hidden"));
      node.append(img);
    }
    return node;
  }

  function timeSeparator(iso: string): HTMLElement {
    return el("div", { class: "time-sep" }, el("span", { text: `${formatDay(iso)} ${formatTime(iso)}` }));
  }

  function isNearBottom(): boolean {
    return msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 160;
  }

  function scrollToBottom(behavior: ScrollBehavior = "smooth"): void {
    msgs.scrollTo({ top: msgs.scrollHeight, behavior });
  }

  function place(node: HTMLElement): void {
    if (typingEl && typingEl.parentNode === msgs) msgs.insertBefore(node, typingEl);
    else msgs.append(node);
  }

  function mount(node: HTMLElement, behavior: ScrollBehavior = "smooth"): void {
    const stick = isNearBottom();
    place(node);
    if (stick) scrollToBottom(behavior);
  }

  function appendMessage(message: ChatMessage, opts: { pending?: boolean; silent?: boolean } = {}): HTMLElement | null {
    if (!opts.pending && renderedIds.has(message.id)) return null;
    if (!opts.pending) renderedIds.add(message.id);

    // 已经有真实消息时，开场引导就没有存在意义了
    const intro = msgs.querySelector(".msgs__intro");
    if (intro) intro.remove();
    msgs.classList.remove("msgs--empty");

    const time = new Date(message.created_at).getTime();
    if (!Number.isNaN(time) && (!lastMessageAt || time - lastMessageAt > GROUP_WINDOW_MS)) {
      place(timeSeparator(message.created_at));
      lastMessageAt = time;
    }

    const bubble = el("div", { class: "bubble", text: message.content });
    const row = el("div", { class: message.role === "user" ? "msg msg--user" : "msg" });
    if (message.role === "assistant") row.append(aiAvatar());
    if (opts.pending) row.classList.add("is-pending");
    row.append(bubble);

    if (opts.silent) place(row);
    else mount(row);

    hasMessage = true;
    return row;
  }

  function appendAiError(text: string): void {
    const bubble = el(
      "div",
      { class: "bubble bubble--error" },
      el("span", { text }),
      el("span", { class: "bubble__note", text: "她刚刚没说出来，再逗她说一句吧" }),
    );
    mount(el("div", { class: "msg" }, aiAvatar(), bubble));
    lastMessageAt = Date.now();
    hasMessage = true;
  }

  function setTyping(on: boolean): void {
    if (on) {
      if (!typingEl) {
        typingEl = el(
          "div",
          { class: "msg" },
          aiAvatar(),
          el("div", { class: "bubble bubble--typing", "aria-label": `${partner.name}正在输入` }, el("i"), el("i"), el("i")),
        );
        msgs.append(typingEl);
        scrollToBottom();
      }
    } else if (typingEl) {
      typingEl.remove();
      typingEl = null;
    }

    const busy = queue.length > 0 || pumping;
    statusEl.textContent = busy ? "正在输入…" : "在线";
    statusEl.classList.toggle("is-busy", busy);
  }

  /* ------------------------------ 任务队列 ------------------------------ */

  function syncTyping(): void {
    setTyping(queue.length > 0 || pumping);
  }

  async function pump(): Promise<void> {
    if (pumping) return;
    pumping = true;
    syncTyping();

    while (queue.length > 0) {
      const taskId = queue[0];
      const startedAt = Date.now();

      try {
        const status = await waitForTask(taskId);

        const remain = MIN_TYPING_MS - (Date.now() - startedAt);
        if (remain > 0) await sleep(remain);

        if (status.status === "done" && status.message) {
          appendMessage(status.message);
        } else if (status.status === "failed") {
          appendAiError(status.error_copy || comfort(personality, "ai_error"));
        }
      } catch (error) {
        const message = error instanceof ApiError ? error.message : comfort(personality, "generic");
        appendAiError(message);

        if (error instanceof ApiError && error.status === 401) {
          toast(message, "error");
          queue.length = 0;
          window.setTimeout(() => options.onLogout(), 900);
          break;
        }
      } finally {
        queue.shift();
        syncTyping();
      }
    }

    pumping = false;
    syncTyping();
  }

  /* ------------------------------ 发送 ------------------------------ */

  function autoResize(): void {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 118)}px`;
  }

  function refreshSendState(): void {
    sendBtn.disabled = input.value.trim().length === 0;
  }

  async function send(): Promise<void> {
    const text = input.value.trim();
    if (!text) {
      toast(comfort(personality, "content_invalid"), "error");
      return;
    }
    if ([...text].length > MAX_LEN) {
      toast(comfort(personality, "content_invalid"), "error");
      return;
    }

    input.value = "";
    autoResize();
    refreshSendState();

    const tempId = -Date.now();
    const row = appendMessage(
      {
        id: tempId,
        session_id: sessionId ?? 0,
        role: "user",
        content: text,
        created_at: new Date().toISOString(),
      },
      { pending: true },
    );
    scrollToBottom();

    try {
      const result = await api.sendMessage(text, sessionId);
      sessionId = result.session_id;
      state.sessionId = sessionId;

      renderedIds.add(tempId);
      renderedIds.add(result.user_message.id);
      row?.classList.remove("is-pending");

      queue.push(result.task_id);
      syncTyping();
      void pump();
    } catch (error) {
      const message = error instanceof ApiError ? error.message : comfort(personality, "generic");
      row?.classList.remove("is-pending");
      const bubble = row ? row.querySelector(".bubble") : null;
      if (bubble) bubble.append(el("span", { class: "bubble__note", text: "没送出去…" }));
      toast(message, "error");

      if (error instanceof ApiError && error.status === 401) {
        window.setTimeout(() => options.onLogout(), 900);
      }
    }
  }

  sendBtn.addEventListener("click", () => void send());

  input.addEventListener("input", () => {
    autoResize();
    refreshSendState();
  });

  input.addEventListener("compositionstart", () => {
    composing = true;
  });
  input.addEventListener("compositionend", () => {
    composing = false;
  });

  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey) return;
    // 中文输入法确认候选词时也会触发 Enter，此时不能发送
    if (composing || event.isComposing) return;
    event.preventDefault();
    void send();
  });

  /* ------------------------------ 初始化 ------------------------------ */

  function renderSkeleton(): void {
    for (let index = 0; index < 3; index += 1) {
      const row = el(
        "div",
        { class: "msg" },
        el("div", { class: "msg__avatar" }),
        el("div", { class: "bubble", style: `width:${140 + index * 34}px;height:42px;opacity:.5` }),
      );
      msgs.append(row);
    }
  }

  function renderIntro(): void {
    msgs.classList.add("msgs--empty");
    msgs.append(
      el(
        "div",
        { class: "msgs__intro" },
        el("strong", { text: `你和${partner.name}的第一句话` }),
        el("p", { text: "她记得你说过的事，也会一直在这里等你。", style: "margin:0" }),
      ),
    );
  }

  async function bootstrap(): Promise<void> {
    renderSkeleton();

    try {
      if (!sessionId) {
        const { sessions } = await api.getSessions();
        if (sessions.length > 0) sessionId = sessions[0].id;
        state.sessionId = sessionId;
      }

      if (sessionId) {
        const { messages } = await api.getMessages(sessionId);
        clear(msgs);
        messages.forEach((message) => appendMessage(message, { silent: true }));
      }
    } catch (error) {
      clear(msgs);
      const message = error instanceof ApiError ? error.message : comfort(personality, "generic");
      toast(message, "error");
      if (error instanceof ApiError && error.status === 401) {
        window.setTimeout(() => options.onLogout(), 900);
        return;
      }
    }

    if (!hasMessage) {
      clear(msgs);
      renderIntro();
    }

    scrollToBottom("auto");
    refreshSendState();
    if (window.matchMedia("(pointer: fine)").matches) input.focus();
  }

  void bootstrap();
}
