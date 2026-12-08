/**
 * 应用入口：会话引导 + 视图路由。
 * 路由只是「记录」，真正的落点由登录态决定 —— 任何直接输入 #/chat 的访问都会被守卫纠正，
 * 所以不存在空页面或死链接。
 */
import { ApiError, api, setPersonalityProvider } from "./api.js";
import { clear, clearToasts, toast } from "./dom.js";
import { currentPersonality, resetState, state } from "./store.js";
import { renderAuth } from "./views/auth.js";
import { renderCreate } from "./views/create.js";
import { renderChat } from "./views/chat.js";

type Route = "auth" | "create" | "chat";

const root = document.getElementById("app");
if (!root) throw new Error("缺少 #app 挂载点");

let rendered: Route | null = null;

function parseHash(): Route | null {
  const raw = location.hash.replace(/^#\/?/, "").trim();
  return raw === "auth" || raw === "create" || raw === "chat" ? raw : null;
}

/** 当前登录态对应的唯一合法落点 */
function targetRoute(): Route {
  if (!state.user) return "auth";
  return state.partner ? "chat" : "create";
}

function navigate(name: Route): void {
  const hash = `#/${name}`;
  if (location.hash !== hash) {
    // 用 replaceState：不触发 hashchange，避免与 render 互相拉扯
    history.replaceState(null, "", hash);
  }
  render(name);
}

function render(name: Route): void {
  if (rendered === name && root!.querySelector(".screen")) return;
  rendered = name;

  clearToasts();
  // 聊天页消息占满底部，提示改挂顶部
  document.getElementById("toast-root")?.classList.toggle("toast-root--top", name === "chat");
  clear(root!);

  if (name === "auth") {
    renderAuth(root!, (user) => {
      state.user = user;
      rendered = null;
      if (user.has_partner) {
        api
          .getPartner()
          .then(({ partner }) => {
            state.partner = partner;
            navigate("chat");
          })
          .catch(() => navigate("create"));
      } else {
        navigate("create");
      }
    });
    return;
  }

  if (name === "create") {
    renderCreate(root!, {
      onDone: (partner) => {
        state.partner = partner;
        if (state.user) state.user.has_partner = true;
        rendered = null;
        navigate("chat");
        // 放在导航之后：render 会清理上一个视图残留的 toast
        toast(`她来了，${partner.name}说：你好呀。`);
      },
      onLogout: () => void logout(),
    });
    return;
  }

  renderChat(root!, {
    onLogout: () => void logout(),
    onNoPartner: () => navigate("create"),
  });
}

async function logout(): Promise<void> {
  try {
    await api.logout();
  } catch {
    // 会话已过期也照常清理本地状态
  }
  resetState();
  rendered = null;
  toast("门我先帮你关上，想回来随时。");
  navigate("auth");
}

async function bootstrap(): Promise<void> {
  setPersonalityProvider(currentPersonality);

  try {
    const { authenticated, user } = await api.session();
    if (!authenticated || !user) {
      state.user = null;
      navigate("auth");
      return;
    }

    state.user = user;

    if (user.has_partner) {
      try {
        state.partner = (await api.getPartner()).partner;
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          state.user.has_partner = false;
          state.partner = null;
        }
      }
    }
  } catch (error) {
    toast(error instanceof ApiError ? error.message : "我这边好像出了点小状况，你再刷新一下好不好？", "error");
  }

  navigate(targetRoute());
}

// 浏览器前进/后退：以登录态为准纠正到合法落点
window.addEventListener("hashchange", () => {
  const wanted = parseHash();
  if (!wanted || wanted !== targetRoute()) {
    navigate(targetRoute());
    return;
  }
  render(wanted);
});

void bootstrap();
