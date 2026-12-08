/** 与后端 DRF 序列化字段一一对应，改动前请同步 backend/apps 下各应用的 serializers.py */

export type Personality = "gentle" | "fiery" | "sassy" | "shy";

export interface User {
  id: number;
  username: string;
  date_joined: string;
  has_partner: boolean;
  partner_id: number | null;
}

export interface Partner {
  id: number;
  name: string;
  personality: Personality;
  personality_label: string;
  avatar_url: string;
  created_at: string;
}

export interface ChatMessage {
  id: number;
  session_id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ChatSession {
  id: number;
  started_at: string;
  last_active_at: string;
  message_count: number;
}

export interface SendMessageResult {
  task_id: string;
  status: string;
  session_id: number;
  user_message: ChatMessage;
  partner_name: string;
  status_url: string;
}

export type TaskState = "pending" | "generating" | "done" | "failed";

export interface TaskStatus {
  task_id: string;
  status: TaskState;
  session_id?: number;
  message?: ChatMessage | null;
  error_copy?: string;
}

export interface PersonalityMeta {
  key: Personality;
  label: string;
  emoji: string;
  tagline: string;
  sample: string;
}

/** 四种性格的展示信息（文案对齐 PRD F-02 行为规格） */
export const PERSONALITIES: PersonalityMeta[] = [
  {
    key: "gentle",
    label: "温柔体贴",
    emoji: "🌙",
    tagline: "先接住你的情绪，再慢慢说",
    sample: "今天是不是很累呀？先歇一会儿，说给我听听。",
  },
  {
    key: "fiery",
    label: "火爆任性",
    emoji: "🔥",
    tagline: "嘴上凶你，心里黏你",
    sample: "喂！这么久才回我，你干嘛去了！…算了，回来就好。",
  },
  {
    key: "sassy",
    label: "毒舌犀利",
    emoji: "🌶️",
    tagline: "先损你一句，再抱抱你",
    sample: "哟，终于想起我了？行吧，原谅你这次。",
  },
  {
    key: "shy",
    label: "害羞粘人",
    emoji: "🌸",
    tagline: "话没说完先红了脸",
    sample: "呜…你、你来啦…我等你好久了，别走好不好～",
  },
];
