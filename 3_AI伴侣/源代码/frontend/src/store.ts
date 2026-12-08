/** 全局会话状态：登录用户、女友档案、当前会话 id。 */
import type { Partner, User } from "./types.js";

export const state = {
  user: null as User | null,
  partner: null as Partner | null,
  sessionId: null as number | null,
};

export function resetState(): void {
  state.user = null;
  state.partner = null;
  state.sessionId = null;
}

export function currentPersonality() {
  return state.partner?.personality ?? null;
}
