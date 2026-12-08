"""长期记忆：抽取（写）与检索（读）。

- 抽取：Celery 任务里调用 LLM，把对话压缩成「关于用户的关键事实」，落 MySQL
- 检索：对话前按关键词命中，SQL 层过滤（不做全表捞出后再过滤），不足则补最近记忆
- 隔离：所有读写强制带 user_id
"""
from __future__ import annotations

import json
import logging
import re

from django.conf import settings
from django.db.models import Q

from apps.memories.models import Memory

logger = logging.getLogger(__name__)

_CJK_RUN = re.compile(r"[\u4e00-\u9fa5]+")
_WORD = re.compile(r"[A-Za-z0-9]{2,}")
_STOPWORDS = {
    "什么",
    "怎么",
    "可以",
    "这个",
    "那个",
    "我们",
    "你们",
    "现在",
    "今天",
    "就是",
    "还是",
    "没有",
    "知道",
}


def extract_keywords(text: str, max_keywords: int = 8) -> list[str]:
    """轻量关键词：中文取 2-gram（无需分词依赖），英文/数字取词。"""
    keywords: list[str] = []
    for run in _CJK_RUN.findall(text or ""):
        for i in range(len(run) - 1):
            gram = run[i : i + 2]
            if gram not in _STOPWORDS:
                keywords.append(gram)
    keywords.extend(_WORD.findall(text or ""))
    # 去重保序
    seen: set[str] = set()
    result = []
    for kw in keywords:
        if kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result[:max_keywords]


def retrieve(user_id: int, query: str, limit: int | None = None) -> list[str]:
    """检索注入用的长期记忆（同一用户跨会话共享）。"""
    limit = limit or settings.MEMORY_INJECT_LIMIT
    base = Memory.objects.filter(user_id=user_id)

    facts: list[str] = []
    keywords = extract_keywords(query)
    if keywords:
        condition = Q()
        for kw in keywords:
            condition |= Q(fact__icontains=kw)
        facts = list(base.filter(condition).values_list("fact", flat=True)[:limit])

    if len(facts) < limit:  # 命中不足时用最近记忆补位，保证人设连续感
        for fact in base.values_list("fact", flat=True)[: limit * 3]:
            if fact not in facts:
                facts.append(fact)
            if len(facts) >= limit:
                break
    return facts[:limit]


EXTRACT_PROMPT = """你是记忆力助理。请从下面的「男朋友说的话」里抽取值得长期记住的关键事实。

要求：
1. 只抽事实，不抽情绪、不抽寒暄、不抽女友说过的话。
2. 每条事实用第三人称陈述，不超过 40 字，例如：「用户叫小林」「用户喜欢猫」「用户下周三要面试」。
3. 只输出 JSON 数组，不要任何解释、不要代码块。没有可记内容时输出 []。

对话内容：
{turns}"""


def _recent_turns(user_id: int, limit: int = 20) -> str:
    from apps.chat.models import Message

    rows = list(
        Message.objects.filter(user_id=user_id, role=Message.Role.USER)
        .order_by("-id")
        .values_list("content", flat=True)[:limit]
    )
    rows.reverse()
    return "\n".join(f"- {row}" for row in rows)


def _parse_facts(raw: str) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return []
    start, end = text.find("["), text.rfind("]")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start : end + 1])
            if isinstance(data, list):
                return [str(item).strip() for item in data if str(item).strip()]
        except json.JSONDecodeError:
            logger.warning("记忆抽取 JSON 解析失败，降级按行解析: %s", text[:120])
    # 兜底：按行/序号切分
    facts = []
    for line in text.splitlines():
        line = re.sub(r"^[\s\-\*\d\.、)]+", "", line).strip().strip('"')
        if line and not line.startswith("[") and not line.startswith("]"):
            facts.append(line)
    return facts


_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"我叫([\u4e00-\u9fa5A-Za-z0-9]{1,10})"), "用户叫{}"),
    (re.compile(r"我生日(?:是)?([0-9]{1,2}月[0-9]{1,2}[日号]|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2})"), "用户生日是{}"),
    (re.compile(r"我喜欢([\u4e00-\u9fa5A-Za-z0-9，、]{1,15})"), "用户喜欢{}"),
    (re.compile(r"我养了([\u4e00-\u9fa5A-Za-z0-9]{1,12})"), "用户养了{}"),
    (re.compile(r"我在([\u4e00-\u9fa5]{2,12})(?:工作|上班)"), "用户在{}工作"),
)


_INTERROGATIVE = ("什么", "吗", "怎么", "哪", "谁", "多少", "？", "?")


def _rule_based_extract(turns: str) -> list[str]:
    """mock 模式下的确定性抽取，保证无 API Key 也能验收长期记忆。

    只抽陈述句：疑问句（"你还记得我喜欢什么吗"）不能当事实入库。
    """
    facts: list[str] = []
    for pattern, template in _RULES:
        for match in pattern.findall(turns):
            match = match.strip("，。 ")
            if any(word in match for word in _INTERROGATIVE):
                continue
            fact = template.format(match)
            if fact not in facts:
                facts.append(fact)
    return facts


def save_facts(user_id: int, facts: list[str]) -> list[str]:
    cleaned: list[str] = []
    for fact in facts:
        fact = fact.strip().strip("。")[:500]
        if 2 <= len(fact) <= 500 and fact not in cleaned:
            cleaned.append(fact)
    if not cleaned:
        return []
    Memory.objects.bulk_create(
        [Memory(user_id=user_id, fact=fact) for fact in cleaned], ignore_conflicts=True
    )
    return cleaned


def extract_and_store(user_id: int) -> list[str]:
    """从该用户最近对话抽取事实并入库；返回本次新增（尝试写入）的事实。"""
    from services.llm import MockChatModel, get_llm
    from services.prompt import build_extract_messages

    turns = _recent_turns(user_id)
    if not turns.strip():
        return []

    llm = get_llm(temperature=0.2)
    if isinstance(llm, MockChatModel):
        facts = _rule_based_extract(turns)
    else:
        from services.llm import invoke_text

        raw = invoke_text(llm, build_extract_messages(EXTRACT_PROMPT.format(turns=turns)))
        facts = _parse_facts(raw)
    return save_facts(user_id, facts)
