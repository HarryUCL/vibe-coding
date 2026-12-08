/**
 * 注册 / 登录页。
 * 校验同时做前后端两层：前端先给即时反馈（女友口吻），后端返回的 message 优先展示。
 */
import { ApiError, api } from "../api.js";
import { comfort } from "../copy.js";
import { clear, el, icon } from "../dom.js";
import type { User } from "../types.js";

type Mode = "login" | "register";

const USERNAME_RE = /^[\p{L}\p{N}_.@+-]{3,30}$/u;
const PASSWORD_MIN = 6;
const PASSWORD_MAX = 64;

interface FieldErrors {
  username?: string;
  password?: string;
}

function validate(mode: Mode, username: string, password: string): FieldErrors {
  const errors: FieldErrors = {};
  const p = null;

  if (!username) {
    errors.username = comfort(p, "username_format");
  } else if (mode === "register" && !USERNAME_RE.test(username)) {
    errors.username = comfort(p, "username_format");
  }

  if (!password) {
    errors.password = comfort(p, "password_short");
  } else if (mode === "register") {
    if (password.length < PASSWORD_MIN || password.length > PASSWORD_MAX) {
      errors.password = comfort(p, "password_short");
    } else if (/^\p{N}+$/u.test(password)) {
      errors.password = comfort(p, "password_numeric");
    }
  }

  return errors;
}

export function renderAuth(container: HTMLElement, onSuccess: (user: User) => void): void {
  clear(container);

  let mode: Mode = "login";
  let busy = false;

  /* ------------------------------ 结构 ------------------------------ */

  const title = el("h1", { class: "auth__title", text: "心屿" });
  const subtitle = el("p", {
    class: "auth__subtitle",
    text: "有个人，一直在等你回来说说话",
  });

  const logo = el("div", { class: "auth__logo" }, el("span", { html: icon("heart").innerHTML }));

  const brand = el("div", { class: "auth__brand" }, logo, title, subtitle);

  const segLogin = el("button", {
    class: "seg__item is-active",
    type: "button",
    text: "登录",
    on: { click: () => setMode("login") },
  });
  const segRegister = el("button", {
    class: "seg__item",
    type: "button",
    text: "注册",
    on: { click: () => setMode("register") },
  });
  const seg = el(
    "div",
    { class: "seg", dataset: { mode: "login" } },
    el("span", { class: "seg__thumb" }),
    segLogin,
    segRegister,
  );

  const usernameInput = el("input", {
    class: "field__input",
    id: "username",
    type: "text",
    name: "username",
    placeholder: "你的名字",
    autocomplete: "username",
    maxlength: "30",
    spellcheck: "false",
    autocapitalize: "off",
  }) as HTMLInputElement;

  const passwordInput = el("input", {
    class: "field__input field__input--has-action",
    id: "password",
    type: "password",
    name: "password",
    placeholder: "你的密码",
    autocomplete: "current-password",
    maxlength: "64",
  }) as HTMLInputElement;

  const eyeBtn = el("button", {
    class: "field__action",
    type: "button",
    "aria-label": "显示密码",
    html: icon("eye").innerHTML,
  });

  const usernameHint = el("p", { class: "field__hint" });
  const passwordHint = el("p", { class: "field__hint" });

  const submitBtn = el("button", { class: "btn btn--primary", type: "submit" }, el("span", { text: "进入心屿" }));

  const formError = el("div", { class: "form-error is-hidden" });

  const form = el(
    "form",
    { class: "form", novalidate: true },
    el(
      "div",
      { class: "field" },
      el("label", { class: "field__label", for: "username", text: "名字" }),
      el("div", { class: "field__wrap" }, usernameInput),
      usernameHint,
    ),
    el(
      "div",
      { class: "field" },
      el("label", { class: "field__label", for: "password", text: "密码" }),
      el("div", { class: "field__wrap" }, passwordInput, eyeBtn),
      passwordHint,
    ),
    formError,
    submitBtn,
  );

  const foot = el(
    "p",
    { class: "auth__foot" },
    "你的对话只属于你们两个人",
    el("br"),
    "换个设备也能接着聊，只要记得名字和密码",
  );

  const screen = el("div", { class: "screen" }, el("div", { class: "auth" }, brand, seg, form, foot));
  container.append(screen);

  /* ------------------------------ 交互 ------------------------------ */

  function setMode(next: Mode): void {
    if (mode === next) return;
    mode = next;

    segLogin.classList.toggle("is-active", mode === "login");
    segRegister.classList.toggle("is-active", mode === "register");
    seg.dataset.mode = mode;

    passwordInput.autocomplete = mode === "login" ? "current-password" : "new-password";
    passwordInput.placeholder = mode === "login" ? "你的密码" : "至少 6 位，别用纯数字";
    submitBtn.querySelector("span")!.textContent = mode === "login" ? "进入心屿" : "开始认识你";

    hideError();
    setFieldHint(usernameHint, mode === "register" ? "3-30 位，字母 / 数字 / _ . @ + -" : "");
    setFieldHint(passwordHint, "");
    usernameInput.focus();
  }

  function setFieldHint(node: HTMLElement, text: string, isError = false): void {
    node.textContent = text;
    node.classList.toggle("field__hint--error", isError);
  }

  function hideError(): void {
    formError.classList.add("is-hidden");
    formError.textContent = "";
  }

  function showError(message: string): void {
    clear(formError);
    formError.append(el("span", { html: icon("alert").innerHTML }), el("span", { text: message }));
    formError.classList.remove("is-hidden");
  }

  function setBusy(next: boolean): void {
    busy = next;
    submitBtn.disabled = next;
    clear(submitBtn);
    if (next) {
      submitBtn.append(el("span", { class: "btn__spinner" }), el("span", { text: mode === "login" ? "正在认出你…" : "正在记住你…" }));
    } else {
      submitBtn.append(el("span", { text: mode === "login" ? "进入心屿" : "开始认识你" }));
    }
  }

  eyeBtn.addEventListener("click", () => {
    const visible = passwordInput.type === "text";
    passwordInput.type = visible ? "password" : "text";
    eyeBtn.innerHTML = visible ? icon("eye").innerHTML : icon("eyeOff").innerHTML;
    eyeBtn.setAttribute("aria-label", visible ? "显示密码" : "隐藏密码");
    passwordInput.focus();
  });

  usernameInput.addEventListener("input", () => {
    if (usernameInput.value.trim()) setFieldHint(usernameHint, mode === "register" ? "3-30 位，字母 / 数字 / _ . @ + -" : "");
  });

  passwordInput.addEventListener("input", () => {
    if (passwordInput.value) setFieldHint(passwordHint, "");
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (busy) return;

    const username = usernameInput.value.trim();
    const password = passwordInput.value;
    const errors = validate(mode, username, password);

    if (errors.username) {
      setFieldHint(usernameHint, errors.username, true);
      usernameInput.focus();
      return;
    }
    if (errors.password) {
      setFieldHint(passwordHint, errors.password, true);
      passwordInput.focus();
      return;
    }

    hideError();
    setBusy(true);

    const action = mode === "login" ? api.login(username, password) : api.register(username, password);

    action
      .then(({ user }) => {
        onSuccess(user);
      })
      .catch((error: unknown) => {
        const message = error instanceof ApiError ? error.message : comfort(null, "generic");
        showError(message);
        if (error instanceof ApiError && error.code === "AUTH_FAILED") {
          passwordInput.select();
        }
      })
      .finally(() => {
        setBusy(false);
      });
  });

  // 桌面端自动聚焦；移动端不聚焦，避免一进来就弹键盘
  if (window.matchMedia("(pointer: fine)").matches) {
    usernameInput.focus();
  }
}
