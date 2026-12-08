import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import Conversation, Message
from .services import chat_completion


# ============ 页面 ============

def index(request):
    """聊天页面入口"""
    return render(request, 'index.html')


# ============ 工具函数 ============

def conversation_to_dict(conversation):
    """将会话对象转为字典，用于 JSON 返回"""
    last_message = conversation.messages.last()
    return {
        'id': conversation.id,
        'title': conversation.title,
        'created_at': conversation.created_at.isoformat(),
        'updated_at': conversation.updated_at.isoformat(),
        'preview': (last_message.content[:50] if last_message else ''),
        'message_count': conversation.messages.count(),
    }


def message_to_dict(message):
    """将消息对象转为字典"""
    return {
        'id': message.id,
        'role': message.role,
        'content': message.content,
        'created_at': message.created_at.isoformat(),
    }


def json_body(request):
    """解析请求体中的 JSON，解析失败返回 None"""
    try:
        return json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return None


# ============ API：会话管理 ============

@csrf_exempt
@require_http_methods(['GET', 'POST'])
def conversation_list(request):
    """GET: 会话列表；POST: 新建会话"""
    if request.method == 'GET':
        conversations = Conversation.objects.all()
        return JsonResponse({
            'conversations': [conversation_to_dict(c) for c in conversations],
        })

    # POST：新建会话
    data = json_body(request)
    title = (data or {}).get('title', '').strip() or '新对话'
    conversation = Conversation.objects.create(title=title)
    return JsonResponse(conversation_to_dict(conversation), status=201)


@csrf_exempt
@require_http_methods(['GET', 'PATCH', 'DELETE'])
def conversation_detail(request, conversation_id):
    """GET: 会话详情(含消息)；PATCH: 重命名；DELETE: 删除会话"""
    try:
        conversation = Conversation.objects.get(id=conversation_id)
    except Conversation.DoesNotExist:
        return JsonResponse({'error': '会话不存在'}, status=404)

    if request.method == 'GET':
        messages = conversation.messages.all()
        return JsonResponse({
            'conversation': conversation_to_dict(conversation),
            'messages': [message_to_dict(m) for m in messages],
        })

    if request.method == 'PATCH':
        data = json_body(request)
        new_title = (data or {}).get('title', '').strip()
        if new_title:
            conversation.title = new_title
            conversation.save(update_fields=['title', 'updated_at'])
        return JsonResponse(conversation_to_dict(conversation))

    # DELETE
    conversation.delete()
    return JsonResponse({'ok': True})


# ============ API：对话 ============

@csrf_exempt
@require_http_methods(['POST'])
def chat(request):
    """
    发送消息并获取 AI 回复。
    请求体: { "conversation_id": 123(可选), "message": "你好" }
    返回:   { "conversation_id", "title", "user_message", "reply", "error"(可选) }
    """
    data = json_body(request)
    if data is None:
        return JsonResponse({'error': '请求体不是合法 JSON'}, status=400)

    user_content = (data.get('message') or '').strip()
    if not user_content:
        return JsonResponse({'error': '消息不能为空'}, status=400)

    # 1. 确定会话
    conversation_id = data.get('conversation_id')
    if conversation_id:
        try:
            conversation = Conversation.objects.get(id=conversation_id)
        except Conversation.DoesNotExist:
            return JsonResponse({'error': '会话不存在'}, status=404)
    else:
        conversation = Conversation.objects.create(title='新对话')

    # 2. 保存用户消息
    user_message = Message.objects.create(
        conversation=conversation,
        role='user',
        content=user_content,
    )

    # 3. 自动生成标题（首次对话时）
    if conversation.title == '新对话':
        conversation.title = user_content[:20]
        conversation.save(update_fields=['title', 'updated_at'])

    # 4. 组装历史消息并调用 DeepSeek
    history = [
        {'role': m.role, 'content': m.content}
        for m in conversation.messages.all()
    ]
    system_message = {'role': 'system', 'content': settings.DEEPSEEK_SYSTEM_PROMPT}
    reply_content, error = chat_completion([system_message] + history)

    if error:
        # 保留用户消息，返回错误让前端提示
        conversation.refresh_from_db()
        return JsonResponse({
            'conversation_id': conversation.id,
            'title': conversation.title,
            'error': error,
        }, status=502)

    # 5. 保存 AI 回复
    assistant_message = Message.objects.create(
        conversation=conversation,
        role='assistant',
        content=reply_content,
    )

    conversation.refresh_from_db()
    return JsonResponse({
        'conversation_id': conversation.id,
        'title': conversation.title,
        'user_message': message_to_dict(user_message),
        'reply': message_to_dict(assistant_message),
    })
