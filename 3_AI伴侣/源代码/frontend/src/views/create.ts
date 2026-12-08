/**
 * 创建女友：三步（性格 → 命名 → 头像）。
 * 头像在前端先做一遍格式/大小/魔数校验，失败用女友口吻提示，避免白跑一趟后端。
 */
import { ApiError, api } from "../api.js";
import { comfort } from "../copy.js";
import { clear, el, icon, toast } from "../dom.js";
import { state } from "../store.js";
import { PERSONALITIES, type Partner, type Personality } from "../types.js";

const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const MIME_ALLOWED = ["image/jpeg", "image/png", "image/jpg", "image/pjpeg"];
const EXT_ALLOWED = [".jpg", ".jpeg", ".png"];
const NAME_MAX = 20;
const NAME_SUGGESTIONS = ["小雅", "棠棠", "南栀", "阿眠", "清和"];

type AvatarProblem = "missing" | "too_large" | "bad_format" | "unreadable";

interface AvatarCheck {
  ok: boolean;
  problem?: AvatarProblem;
}

/** 读文件头，按魔数判断真实格式（与后端 validators.py 保持一致） */
function readHead(file: File): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error ?? new Error("read failed"));
    reader.readAsArrayBuffer(file.slice(0, 8));
  });
}

function isJpeg(head: Uint8Array): boolean {
  return head.length >= 3 && head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff;
}

function isPng(head: Uint8Array): boolean {
  const sig = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  return head.length >= 8 && sig.every((byte, index) => head[index] === byte);
}

async function checkAvatar(file: File | null): Promise<AvatarCheck> {
  if (!file) return { ok: false, problem: "missing" };
  if (file.size > MAX_AVATAR_BYTES) return { ok: false, problem: "too_large" };

  const name = file.name.toLowerCase();
  const extensionOk = EXT_ALLOWED.some((ext) => name.endsWith(ext));
  const mimeOk = !file.type || MIME_ALLOWED.includes(file.type.toLowerCase());
  if (!extensionOk && !mimeOk) return { ok: false, problem: "bad_format" };

  try {
    const head = await readHead(file);
    if (isJpeg(head) || isPng(head)) return { ok: true };
    return { ok: false, problem: "bad_format" };
  } catch {
    return { ok: false, problem: "unreadable" };
  }
}

function problemSituation(problem: AvatarProblem | undefined): string {
  if (problem === "too_large") return "upload_too_large";
  if (problem === "bad_format") return "upload_bad_format";
  return "upload_failed";
}

export interface CreateOptions {
  onDone: (partner: Partner) => void;
  onLogout: () => void;
}

export function renderCreate(container: HTMLElement, options: CreateOptions): void {
  clear(container);

  let step: 1 | 2 | 3 = 1;
  let personality: Personality | null = null;
  let name = "";
  let avatarFile: File | null = null;
  let avatarUrl = "";
  let submitting = false;

  const personalityPreview = () => personality;

  /* ------------------------------ 骨架 ------------------------------ */

  const stepLabel = el("span", { class: "create__step-label", text: "STEP 1 / 3 · 她的性格" });

  const logoutBtn = el("button", {
    class: "icon-btn",
    type: "button",
    "aria-label": "退出登录",
    html: icon("logout").innerHTML,
    on: { click: () => options.onLogout() },
  });

  const head = el("div", { class: "create__head" }, stepLabel, logoutBtn);

  const bars = [0, 1, 2].map(() => el("div", { class: "steps__bar" }, el("span")));
  const steps = el("div", { class: "steps" }, ...bars);

  const body = el("div", { class: "create__body" });

  const errorSlot = el("div", { class: "create__error" });

  const backBtn = el("button", {
    class: "btn btn--ghost",
    type: "button",
    text: "上一步",
    on: { click: () => goStep((step - 1) as 1 | 2) },
  });

  const nextBtn = el("button", { class: "btn btn--primary", type: "button", text: "下一步" });

  const foot = el("div", { class: "create__foot" }, backBtn, nextBtn);

  container.append(el("div", { class: "screen" }, el("div", { class: "create" }, head, steps, body, errorSlot, foot)));

  /* ------------------------------ 通用 ------------------------------ */

  function showError(message: string): void {
    clear(errorSlot);
    errorSlot.append(
      el("div", { class: "form-error" }, el("span", { html: icon("alert").innerHTML }), el("span", { text: message })),
    );
  }

  function hideError(): void {
    clear(errorSlot);
  }

  function updateChrome(): void {
    const labels: Record<number, string> = {
      1: "STEP 1 / 3 · 她的性格",
      2: "STEP 2 / 3 · 她的名字",
      3: "STEP 3 / 3 · 她的样子",
    };
    stepLabel.textContent = labels[step];

    bars.forEach((bar, index) => {
      bar.classList.toggle("is-done", index + 1 < step);
      bar.classList.toggle("is-active", index + 1 === step);
    });

    backBtn.classList.toggle("is-hidden", step === 1);
    nextBtn.textContent = step === 3 ? "就是她了" : "下一步";
    refreshNextState();
  }

  function refreshNextState(): void {
    if (submitting) return;
    if (step === 1) nextBtn.disabled = personality === null;
    else if (step === 2) nextBtn.disabled = name.trim().length === 0;
    else nextBtn.disabled = avatarFile === null;
  }

  function goStep(next: 1 | 2 | 3): void {
    if (next < 1 || next > 3) return;
    step = next;
    hideError();
    updateChrome();
    renderStep();
  }

  /* ------------------------------ 步骤 1 ------------------------------ */

  function renderPersonaStep(): HTMLElement {
    const grid = el("div", { class: "persona-grid" });

    for (const meta of PERSONALITIES) {
      const card = el(
        "button",
        {
          class: `persona${personality === meta.key ? " is-active" : ""}`,
          type: "button",
          "aria-pressed": personality === meta.key ? "true" : "false",
          on: {
            click: () => {
              personality = meta.key;
              renderStep();
              refreshNextState();
            },
          },
        },
        el("span", { class: "persona__check", html: icon("check").innerHTML }),
        el("span", { class: "persona__emoji", text: meta.emoji }),
        el("span", { class: "persona__name", text: meta.label }),
        el("span", { class: "persona__line", text: meta.tagline }),
      );
      grid.append(card);
    }

    const panel = el(
      "div",
      { class: "step-panel" },
      el("h2", { class: "create__title", text: "她想以什么样子认识你？" }),
      el("p", { class: "create__desc", text: "四种性格，四种说话方式。选定之后她会一直用这个方式陪你。" }),
      grid,
    );

    const selected = PERSONALITIES.find((item) => item.key === personality);
    if (selected) {
      panel.append(
        el(
          "div",
          { class: "persona__sample" },
          el("b", { text: `${selected.label}会这样说：` }),
          el("br"),
          el("span", { text: `「${selected.sample}」` }),
        ),
      );
    }

    return panel;
  }

  /* ------------------------------ 步骤 2 ------------------------------ */

  function renderNameStep(): HTMLElement {
    const input = el("input", {
      class: "field__input",
      id: "partner-name",
      type: "text",
      maxlength: String(NAME_MAX),
      placeholder: "比如：小雅",
      autocomplete: "off",
      value: name,
    }) as HTMLInputElement;

    const counter = el("span", { class: "name-box__count", text: `${[...name].length}/20` });
    const hint = el("p", { class: "field__hint", text: "1-20 个字符，取个你叫着顺口的" });

    const refresh = (): void => {
      const length = [...input.value].length;
      counter.textContent = `${length}/${NAME_MAX}`;
      hint.classList.toggle("field__hint--error", length > NAME_MAX);
      hint.textContent = length > NAME_MAX ? "超过 20 个字符啦" : "1-20 个字符，取个你叫着顺口的";
      refreshNextState();
    };

    input.addEventListener("input", () => {
      name = input.value;
      refresh();
    });

    const chips = el(
      "div",
      { class: "chips" },
      ...NAME_SUGGESTIONS.map((suggestion) =>
        el("button", {
          class: "chip",
          type: "button",
          text: suggestion,
          on: {
            click: () => {
              name = suggestion;
              input.value = suggestion;
              refresh();
              input.focus();
            },
          },
        }),
      ),
    );

    const panel = el(
      "div",
      { class: "step-panel" },
      el("h2", { class: "create__title", text: "给她取个名字吧" }),
      el("p", { class: "create__desc", text: "这个名字她会记一辈子，也会在每句回复里叫住你。" }),
      el("div", { class: "field" }, el("div", { class: "name-box" }, input, counter), hint),
      chips,
    );

    window.setTimeout(() => input.focus(), 60);
    return panel;
  }

  /* ------------------------------ 步骤 3 ------------------------------ */

  function renderAvatarStep(): HTMLElement {
    const frame = el("div", { class: "uploader__frame" });

    if (avatarFile && avatarUrl) {
      frame.append(el("img", { src: avatarUrl, alt: "头像预览" }));
      frame.append(
        el(
          "button",
          {
            class: "uploader__clear",
            type: "button",
            "aria-label": "移除头像",
            html: icon("close").innerHTML,
            on: {
              click: (event) => {
                event.stopPropagation();
                resetAvatar();
                renderStep();
              },
            },
          },
        ),
      );
    } else {
      frame.append(
        el(
          "div",
          { class: "uploader__placeholder" },
          el("span", { html: icon("image").innerHTML }),
          el("span", { text: "选一张照片" }),
        ),
      );
    }

    const uploader = el(
      "div",
      { class: "uploader", role: "button", tabindex: "0" },
      frame,
      el("div", { class: "uploader__text", html: avatarFile ? "换一张也可以，<b>点这里</b>" : "点击选择，或把图片拖进来" }),
      el("div", { class: "uploader__meta", text: "JPG / PNG · 不超过 2MB" }),
    );

    const fileInput = el("input", { type: "file", accept: "image/jpeg,image/png", class: "is-hidden" }) as HTMLInputElement;

    const pick = (): void => fileInput.click();

    uploader.addEventListener("click", pick);
    uploader.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        pick();
      }
    });

    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0] ? fileInput.files[0] : null;
      void handleFile(file);
    });

    // 拖拽上传
    uploader.addEventListener("dragover", (event) => {
      event.preventDefault();
      uploader.classList.add("is-drag");
    });
    uploader.addEventListener("dragleave", () => uploader.classList.remove("is-drag"));
    uploader.addEventListener("drop", (event) => {
      event.preventDefault();
      uploader.classList.remove("is-drag");
      const file = event.dataTransfer?.files?.[0] ?? null;
      void handleFile(file);
    });

    const panel = el(
      "div",
      { class: "step-panel" },
      el("h2", { class: "create__title", text: "最后，让她有个样子" }),
      el("p", { class: "create__desc", text: "选一张你喜欢的照片。她每次开口前，你都会先看到她。" }),
      uploader,
      fileInput,
    );

    return panel;
  }

  async function handleFile(file: File | null): Promise<void> {
    hideError();
    const result = await checkAvatar(file);
    if (!result.ok || !file) {
      const message = comfort(personalityPreview(), problemSituation(result.problem));
      showError(message);
      toast(message, "error");
      refreshNextState();
      return;
    }

    resetAvatar();
    avatarFile = file;
    avatarUrl = URL.createObjectURL(file);
    renderStep();
  }

  function resetAvatar(): void {
    if (avatarUrl) URL.revokeObjectURL(avatarUrl);
    avatarUrl = "";
    avatarFile = null;
    refreshNextState();
  }

  /* ------------------------------ 渲染 ------------------------------ */

  function renderStep(): void {
    clear(body);
    if (step === 1) body.append(renderPersonaStep());
    else if (step === 2) body.append(renderNameStep());
    else body.append(renderAvatarStep());
    refreshNextState();
  }

  /* ------------------------------ 提交 ------------------------------ */

  async function submit(): Promise<void> {
    if (submitting || !personality || !avatarFile) return;

    submitting = true;
    hideError();
    nextBtn.disabled = true;
    clear(nextBtn);
    nextBtn.append(el("span", { class: "btn__spinner" }), el("span", { text: "正在叫她出来…" }));

    const form = new FormData();
    form.append("name", name.trim());
    form.append("personality", personality);
    form.append("avatar", avatarFile, avatarFile.name);

    try {
      const { partner } = await api.createPartner(form);
      state.partner = partner;
      options.onDone(partner);
    } catch (error) {
      const message = error instanceof ApiError ? error.message : comfort(personalityPreview(), "generic");
      showError(message);
      toast(message, "error");
    } finally {
      submitting = false;
      clear(nextBtn);
      nextBtn.textContent = step === 3 ? "就是她了" : "下一步";
      refreshNextState();
    }
  }

  nextBtn.addEventListener("click", () => {
    if (step === 1) {
      if (!personality) {
        toast(comfort(null, "generic"), "error");
        return;
      }
      goStep(2);
    } else if (step === 2) {
      if (!name.trim()) {
        showError(comfort(personalityPreview(), "name_empty"));
        return;
      }
      if ([...name.trim()].length > NAME_MAX) {
        showError("名字最多 20 个字符哦");
        return;
      }
      goStep(3);
    } else {
      if (!avatarFile) {
        showError(comfort(personalityPreview(), "upload_failed"));
        return;
      }
      void submit();
    }
  });

  updateChrome();
  renderStep();
  // 预渲染时若已有档案（异常态），提示但允许重建
  if (state.partner) {
    showError(comfort(state.partner.personality, "partner_exists"));
  }
}
