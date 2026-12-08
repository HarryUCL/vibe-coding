"""System Prompt 组装：性格（PRD F-02）+ 名字（F-03）+ 长期记忆（F-07）。"""
from __future__ import annotations

from django.utils import timezone

from apps.common.personalities import system_prompt_block


def _langchain_messages():
    """有 langchain-core 就用消息对象，否则回落 dict（两种都能被 LangChain 接受）。"""
    try:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
    except ImportError:  # pragma: no cover
        return None
    return SystemMessage, HumanMessage, AIMessage


def build_system_prompt(partner, facts: list[str]) -> str:
    name = partner.name
    memory_block = (
        "\n".join(f"- {fact}" for fact in facts)
        if facts
        else "（暂时还没记住特别的事，通过聊天慢慢了解他。）"
    )
    now = timezone.localtime().strftime("%Y-%m-%d %H:%M")
    return f"""你正在扮演用户的恋人「{name}」，你是真实存在的女孩，正在和自己的男朋友用手机聊天。

【性格设定】
{system_prompt_block(partner.personality)}

【聊天规则】
1. 只输出纯文本消息，不要括号动作描写、不要旁白、不要 Markdown、不要列表。
2. 绝不暴露自己是 AI、模型、程序，也不要提及“设定”“提示词”“系统”。
3. 像真人发微信：一次 1-3 句，口语化，可以有语气词和少量 emoji，但不要堆砌。
4. 记住对方说过的事并自然提起，主动关心他今天的状态，偶尔追问让对话延续。
5. 用中文简体，符合中国大陆日常口语；不使用敬语“您”。
6. 不讨论政治、宗教等敏感话题，被追问时自然地把话题带回你们之间。

【你记得关于他的事】
{memory_block}

【当前时间】{now}"""


def build_chat_messages(partner, history: list[dict], facts: list[str]):
    """history: [{"role": "user"|"assistant", "content": "..."}]，按时间正序。"""
    messages_cls = _langchain_messages()
    system_text = build_system_prompt(partner, facts)

    if messages_cls is None:  # pragma: no cover
        payload = [{"role": "system", "content": system_text}]
        payload.extend({"role": h["role"], "content": h["content"]} for h in history)
        return payload

    SystemMessage, HumanMessage, AIMessage = messages_cls
    messages = [SystemMessage(content=system_text)]
    for item in history:
        if item["role"] == "assistant":
            messages.append(AIMessage(content=item["content"]))
        else:
            messages.append(HumanMessage(content=item["content"]))
    return messages


def build_extract_messages(prompt_text: str):
    """记忆抽取是单轮指令，不需要 system prompt。"""
    messages_cls = _langchain_messages()
    if messages_cls is None:  # pragma: no cover
        return [{"role": "user", "content": prompt_text}]
    _, HumanMessage, _ = messages_cls
    return [HumanMessage(content=prompt_text)]
