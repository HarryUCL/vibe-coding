"""LLM 工厂：统一走 LangChain，便于换供应商（OpenAI 兼容协议即可）。

- LLM_PROVIDER=openai：调用真实模型（DeepSeek / 通义 / OpenAI 均兼容 base_url）
- LLM_PROVIDER=mock 或未配置 API Key：使用本地 MockChatModel，保证全链路可验收
"""
from __future__ import annotations

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class _MockReply:
    def __init__(self, content: str):
        self.content = content


class MockChatModel:
    """无 Key 环境的替身模型：按性格产出稳定回复，不联网。"""

    _TEMPLATES = {
        "gentle": "我在呢，{name}听着～你刚刚说「{text}」，我记下了。再多说一点给我听好不好？",
        "fiery": "哼，就这点事？「{text}」——我可是记住了！你接着说，我等着呢。",
        "sassy": "「{text}」？行吧，算你有想法。继续说，我还没吐槽够。",
        "shy": "呜…你说「{text}」…人家有点害羞啦，你再多说一点嘛～",
    }
    _LABEL_MAP = {"温柔体贴": "gentle", "火爆任性": "fiery", "毒舌犀利": "sassy", "害羞粘人": "shy"}

    def invoke(self, messages, **kwargs):
        system = getattr(messages[0], "content", "") or ""
        raw_text = getattr(messages[-1], "content", "") or ""
        name = "你的女孩"
        if "「" in system and "」" in system:
            name = system.split("「", 1)[1].split("」", 1)[0] or name
        personality = "gentle"
        for label, key in self._LABEL_MAP.items():
            if label in system:
                personality = key
                break
        text = raw_text.strip().replace("\n", " ")[:30] or "你说的我都听着"
        return _MockReply(self._TEMPLATES[personality].format(name=name, text=text))


def get_llm(temperature: float | None = None):
    provider = (settings.LLM_PROVIDER or "").lower()
    if provider == "mock" or not settings.LLM_API_KEY:
        if provider != "mock":
            logger.warning("未配置 LLM_API_KEY，自动降级为 mock 模型")
        return MockChatModel()

    from langchain_openai import ChatOpenAI  # 延迟导入，mock 模式无需该依赖

    kwargs = {
        "model": settings.LLM_MODEL,
        "api_key": settings.LLM_API_KEY,
        "temperature": settings.LLM_TEMPERATURE if temperature is None else temperature,
        "timeout": settings.LLM_TIMEOUT,
        "max_retries": 1,
    }
    if settings.LLM_BASE_URL:
        kwargs["base_url"] = settings.LLM_BASE_URL
    return ChatOpenAI(**kwargs)


def invoke_text(llm, messages) -> str:
    """调用模型并归一化为纯文本（兼容 content 为分段数组的供应商）。"""
    result = llm.invoke(messages)
    content = getattr(result, "content", result)
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    return str(content).strip()
