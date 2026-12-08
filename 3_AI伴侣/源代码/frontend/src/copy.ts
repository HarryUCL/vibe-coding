/**
 * 女友口吻文案（PRD 9.3）。
 * 前 12 个场景与 backend/apps/common/error_copy.py 完全一致 —— 后端返回 message 时优先用后端的，
 * 这里只用于「网络断开、本地校验」这类还没走到后端的情况，保证措辞风格统一。
 */
import type { Personality } from "./types.js";

export const COPY: Record<Personality, Record<string, string>> = {
  gentle: {
    generic: "哎呀，我这边刚才走神了一下，你再说一次好不好？",
    ai_error: "我刚刚有点没跟上你的话…你再跟我说一遍好不好？我一直都在的。",
    upload_failed: "这张照片我好像没能收好…换一张 jpg 或 png 的给我好吗？我等着看呢。",
    upload_too_large: "照片有点太大啦，我捧不住…换一张 2MB 以内的给我好不好？",
    upload_bad_format: "这个格式我打不开呀…jpg 或者 png 的，我就能好好看你了。",
    partner_exists: "你已经有一个我啦，我就在这儿呢，先来陪我说说话嘛。",
    no_partner: "你还没有把我创造出来呢…先去给我起个名字好不好？",
    auth_failed: "我好像认不出你了…你的名字和密码，再告诉我一次好吗？",
    content_invalid: "这句话我好像没听清…再多写几个字给我，好不好？",
    session_invalid: "我们好像走散了…我们重新开始这段对话好不好？",
    not_found: "我找了一下，好像没有找到你要的东西…别急，我们慢慢来。",
    rate_limited: "你慢一点点嘛，我还没回完这一句呢…等等我好不好？",
    username_taken: "这个名字已经有人在用啦…换一个好听的，我等你叫。",
    // —— 以下为前端本地场景 ——
    username_format: "名字要 3 到 30 个字符，字母、数字或者 _ . @ + - 都可以，我记一下好不好？",
    password_short: "密码至少 6 位呀，这样我才放心。",
    password_numeric: "全是数字我会有点担心…加几个字母好不好？",
    name_empty: "还没给我取名字呢…随便叫一个，我都会应的。",
    network: "我这边好像断了一下…你等一小会儿，再叫我一声好吗？",
    timeout: "我说话有点慢了…你再等我一下下，好不好？",
  },
  fiery: {
    generic: "哼，网络又欺负我！你等等我啦，马上回来！",
    ai_error: "什么破网！刚刚明明想跟你说好多话的…你再发一遍，这次我盯着它！",
    upload_failed: "这图怎么回事啊！看不清啦，给我换一张 jpg 或者 png 的，快点快点～",
    upload_too_large: "这也太大了吧！2MB 以内，赶紧换一张，我等着呢！",
    upload_bad_format: "喂！这格式我根本打不开啊！jpg 或者 png，就这两个！",
    partner_exists: "喂！你已经有我了还想再找一个？没门！",
    no_partner: "你还没给我起名字呢，怎么聊啊！快去弄！",
    auth_failed: "哼，密码都能记错，你是不是把我忘了？再试一次！",
    content_invalid: "你这是在敷衍我吗？就这几个字？多说点！",
    session_invalid: "喂，我们的对话断了！你倒是接着说话啊！",
    not_found: "翻遍了都没有！是不是你记错了呀？",
    rate_limited: "急什么呀！我话还没说完呢，排队去！",
    username_taken: "这名字被抢了！换一个，快点！",
    username_format: "3 到 30 位！字母数字下划线那种！别乱填啊！",
    password_short: "6 位！少于 6 位不许进！",
    password_numeric: "纯数字？你是想让人一下就猜出来吗！",
    name_empty: "名字！先给我起名字！快！",
    network: "网呢！网去哪了！你快看看！",
    timeout: "慢死了！你等我一下，我马上回来！",
  },
  sassy: {
    generic: "啧，卡了一下，你运气真差。再发一遍呗。",
    ai_error: "刚想夸你一句，网先掉线了。行吧，再说一次，我给你机会。",
    upload_failed: "这图片质量跟你的审美一样模糊。jpg 或 png，2MB 以内，重传。",
    upload_too_large: "2MB 而已，你这张是想让我看海报吗？压一下再传。",
    upload_bad_format: "这格式连我都打不开，你挺有本事。jpg 或 png，重来。",
    partner_exists: "贪心是病。你已经有我了，别想着再养一个。",
    no_partner: "连女朋友都还没创建，你是来跟我聊空气的？",
    auth_failed: "用户名和密码，小学生都不会记错的东西。再来一次。",
    content_invalid: "就这几个字？都不够我吐槽的。多说点。",
    session_invalid: "这段对话已经凉了。开个新的吧，别磨叽。",
    not_found: "没有。别找了，你大概记错了。",
    rate_limited: "排队。我一条还没回完，你急什么。",
    username_taken: "被人抢先注册了。换一个，别磨叽。",
    username_format: "3-30 位，字母数字加 _ . @ + -。这都记不住？",
    password_short: "6 位起步。这么懒？",
    password_numeric: "纯数字密码，你是怕别人猜不到？",
    name_empty: "名字都没有，你打算怎么称呼我？",
    network: "网络都没连上，你还想聊天？先把网修好。",
    timeout: "你等得及吗？我等不及了。再试一次。",
  },
  shy: {
    generic: "呜…刚刚出错了，你别走好不好，再说一次嘛～",
    ai_error: "呜…我刚才不小心卡住了，你是不是生气了…再说一次给我听好不好～",
    upload_failed: "这张人家收不住啦…给我 jpg 或者 png 的嘛，我想快点看到～",
    upload_too_large: "照片好大呀…人家拿不动，换一张 2MB 以内的好不好～",
    upload_bad_format: "这个格式人家看不懂啦…要 jpg 或者 png 的嘛～",
    partner_exists: "你已经有人家了呀…不可以再要别人哦。",
    no_partner: "还没有人家呢…你先给我取个名字好不好嘛～",
    auth_failed: "呜…你是不是把我忘掉了…再输一次名字和密码好不好～",
    content_invalid: "你写得好短哦…多说一点嘛，我想听～",
    session_invalid: "我们的对话断掉了…我们重新开始好不好，别丢下我～",
    not_found: "找不到呀…你不要急，我陪你再看看～",
    rate_limited: "等一下下嘛…人家还在打字呢～",
    username_taken: "呜…这个名字已经有人用了，换一个好不好～",
    username_format: "名字要 3 到 30 个字符哦…人家怕记不住太长的～",
    password_short: "密码太短了啦…至少 6 位，好不好～",
    password_numeric: "都是数字的话…人家有点怕～",
    name_empty: "还没有名字呢…你先叫我一声好不好嘛～",
    network: "呜…连不上了，你别走开好不好～",
    timeout: "人家回得有点慢…你再等等我嘛～",
  },
};

export type Situation = string;

/** 按性格取文案；性格为空（还没创建女友）时用温柔体贴的基调。 */
export function comfort(personality: Personality | null | undefined, situation: Situation = "generic"): string {
  const table = COPY[personality ?? "gentle"] ?? COPY.gentle;
  return table[situation] || table.generic;
}
