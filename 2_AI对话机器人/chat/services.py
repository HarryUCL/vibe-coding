"""DeepSeek 大模型对接服务"""
import requests
from django.conf import settings


def chat_completion(messages):
    """
    调用 DeepSeek 大模型进行对话补全。

    :param messages: 形如 [{'role': 'user', 'content': '...'}, ...] 的消息列表
    :return: (assistant_content, error) 元组；出错时 content 为 None，error 为错误信息
    """
    url = f"{settings.DEEPSEEK_BASE_URL}/chat/completions"
    headers = {
        'Authorization': f'Bearer {settings.DEEPSEEK_API_KEY}',
        'Content-Type': 'application/json',
    }
    payload = {
        'model': settings.DEEPSEEK_MODEL,
        'messages': messages,
        'temperature': 0.7,
        'stream': False,
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=120)
    except requests.exceptions.RequestException as exc:
        return None, f'网络请求失败：{exc}'

    if resp.status_code != 200:
        return None, f'API 返回错误（{resp.status_code}）：{resp.text[:300]}'

    try:
        data = resp.json()
        content = data['choices'][0]['message']['content']
        return content, None
    except (KeyError, IndexError, ValueError) as exc:
        return None, f'解析响应失败：{exc}'
