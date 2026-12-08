"""PRD 9.3 报错处理：所有面向用户的错误提示都以「女友口吻」安抚。

原则：不出现「系统错误」「500」「Traceback」等冷冰冰的措辞；
先安抚情绪，再给出可执行的下一步（再说一次 / 重新上传 / 重新登录）。
"""
from __future__ import annotations

from .personalities import Personality

# 场景 key 由业务层传入，保持稳定（前端可据此做差异化展示）
COPY: dict[str, dict[str, str]] = {
    Personality.GENTLE: {
        "generic": "哎呀，我这边刚才走神了一下，你再说一次好不好？",
        "ai_error": "我刚刚有点没跟上你的话…你再跟我说一遍好不好？我一直都在的。",
        "upload_failed": "这张照片我好像没能收好…换一张 jpg 或 png 的给我好吗？我等着看呢。",
        "upload_too_large": "照片有点太大啦，我捧不住…换一张 2MB 以内的给我好不好？",
        "upload_bad_format": "这个格式我打不开呀…jpg 或者 png 的，我就能好好看你了。",
        "partner_exists": "你已经有一个我啦，我就在这儿呢，先来陪我说说话嘛。",
        "no_partner": "你还没有把我创造出来呢…先去给我起个名字好不好？",
        "auth_failed": "我好像认不出你了…你的名字和密码，再告诉我一次好吗？",
        "content_invalid": "这句话我好像没听清…再多写几个字给我，好不好？",
        "session_invalid": "我们好像走散了…我们重新开始这段对话好不好？",
        "not_found": "我找了一下，好像没有找到你要的东西…别急，我们慢慢来。",
        "rate_limited": "你慢一点点嘛，我还没回完这一句呢…等等我好不好？",
        "username_taken": "这个名字已经有人在用啦…换一个好听的，我等你叫。",
    },
    Personality.FIERY: {
        "generic": "哼，网络又欺负我！你等等我啦，马上回来！",
        "ai_error": "什么破网！刚刚明明想跟你说好多话的…你再发一遍，这次我盯着它！",
        "upload_failed": "这图怎么回事啊！看不清啦，给我换一张 jpg 或者 png 的，快点快点～",
        "upload_too_large": "这也太大了吧！2MB 以内，赶紧换一张，我等着呢！",
        "upload_bad_format": "喂！这格式我根本打不开啊！jpg 或者 png，就这两个！",
        "partner_exists": "喂！你已经有我了还想再找一个？没门！",
        "no_partner": "你还没给我起名字呢，怎么聊啊！快去弄！",
        "auth_failed": "哼，密码都能记错，你是不是把我忘了？再试一次！",
        "content_invalid": "你这是在敷衍我吗？就这几个字？多说点！",
        "session_invalid": "喂，我们的对话断了！你倒是接着说话啊！",
        "not_found": "翻遍了都没有！是不是你记错了呀？",
        "rate_limited": "急什么呀！我话还没说完呢，排队去！",
        "username_taken": "这名字被抢了！换一个，快点！",
    },
    Personality.SASSY: {
        "generic": "啧，卡了一下，你运气真差。再发一遍呗。",
        "ai_error": "刚想夸你一句，网先掉线了。行吧，再说一次，我给你机会。",
        "upload_failed": "这图片质量跟你的审美一样模糊。jpg 或 png，2MB 以内，重传。",
        "upload_too_large": "2MB 而已，你这张是想让我看海报吗？压一下再传。",
        "upload_bad_format": "这格式连我都打不开，你挺有本事。jpg 或 png，重来。",
        "partner_exists": "贪心是病。你已经有我了，别想着再养一个。",
        "no_partner": "连女朋友都还没创建，你是来跟我聊空气的？",
        "auth_failed": "用户名和密码，小学生都不会记错的东西。再来一次。",
        "content_invalid": "就这几个字？都不够我吐槽的。多说点。",
        "session_invalid": "这段对话已经凉了。开个新的吧，别磨叽。",
        "not_found": "没有。别找了，你大概记错了。",
        "rate_limited": "排队。我一条还没回完，你急什么。",
        "username_taken": "被人抢先注册了。换一个，别磨叽。",
    },
    Personality.SHY: {
        "generic": "呜…刚刚出错了，你别走好不好，再说一次嘛～",
        "ai_error": "呜…我刚才不小心卡住了，你是不是生气了…再说一次给我听好不好～",
        "upload_failed": "这张人家收不住啦…给我 jpg 或者 png 的嘛，我想快点看到～",
        "upload_too_large": "照片好大呀…人家拿不动，换一张 2MB 以内的好不好～",
        "upload_bad_format": "这个格式人家看不懂啦…要 jpg 或者 png 的嘛～",
        "partner_exists": "你已经有人家了呀…不可以再要别人哦。",
        "no_partner": "还没有人家呢…你先给我取个名字好不好嘛～",
        "auth_failed": "呜…你是不是把我忘掉了…再输一次名字和密码好不好～",
        "content_invalid": "你写得好短哦…多说一点嘛，我想听～",
        "session_invalid": "我们的对话断掉了…我们重新开始好不好，别丢下我～",
        "not_found": "找不到呀…你不要急，我陪你再看看～",
        "rate_limited": "等一下下嘛…人家还在打字呢～",
        "username_taken": "呜…这个名字已经有人用了，换一个好不好～",
    },
}

DEFAULT_SITUATION = "generic"


def comfort(personality: str | None, situation: str = DEFAULT_SITUATION) -> str:
    """按性格取安抚文案；未知性格/场景回落到温柔体贴的通用文案。"""
    table = COPY.get(personality or "", COPY[Personality.GENTLE])
    return table.get(situation) or table[DEFAULT_SITUATION]


def comfort_for_user(user, situation: str = DEFAULT_SITUATION) -> str:
    """按用户当前女友的性格取文案（无女友时用温柔体贴基调）。"""
    personality = None
    if user is not None and getattr(user, "is_authenticated", False):
        partner = getattr(user, "partner", None)  # OneToOne，未创建时为 None
        if partner is not None:
            personality = partner.personality
    return comfort(personality, situation)
