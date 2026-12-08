/* ================= AI 对话助手 前端逻辑 ================= */

const state = {
  currentConversationId: null, // null 表示新对话
  conversations: [],
  sending: false,
};

const $ = (sel) => document.querySelector(sel);

const messagesEl = $('#messages');
const emptyStateEl = $('#emptyState');
const conversationListEl = $('#conversationList');
const messageInputEl = $('#messageInput');
const sendBtn = $('#sendBtn');
const chatHeaderTitleEl = $('#chatHeaderTitle');
const deleteChatBtn = $('#deleteChatBtn');
const toastEl = $('#toast');

/* ================= 工具函数 ================= */

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function toast(message, isError = false) {
  toastEl.textContent = message;
  toastEl.className = 'toast show' + (isError ? ' error' : '');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { toastEl.className = 'toast'; }, 2800);
}

function formatTime(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return '';
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const pad = (n) => String(n).padStart(2, '0');
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  if (sameDay) return hm;
  return `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

/* ================= Markdown 渲染（安全、基础） ================= */

function renderInline(s) {
  s = escapeHtml(s);
  // 先保护行内代码
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (m, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  // 加粗
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  // 斜体
  s = s.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, '$1<em>$2</em>');
  // 链接
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  // 还原行内代码
  s = s.replace(/\u0000(\d+)\u0000/g, (m, i) => '<code>' + codes[i] + '</code>');
  return s;
}

function renderMarkdown(text) {
  const lines = text.split('\n');
  let html = '';
  let inCode = false;
  let codeBuf = [];
  let inList = null; // 'ul' | 'ol' | null
  const paraBuf = [];

  const flushPara = () => {
    if (paraBuf.length) {
      html += '<p>' + paraBuf.map(renderInline).join(' ') + '</p>';
      paraBuf.length = 0;
    }
  };
  const closeList = () => { if (inList) { html += `</${inList}>`; inList = null; } };

  for (const rawLine of lines) {
    const line = rawLine;
    // 代码块
    if (/^```/.test(line.trim())) {
      if (!inCode) {
        flushPara(); closeList();
        inCode = true; codeBuf = [];
      } else {
        html += '<pre><code>' + escapeHtml(codeBuf.join('\n')) + '</code></pre>';
        inCode = false; codeBuf = [];
      }
      continue;
    }
    if (inCode) { codeBuf.push(line); continue; }

    const t = line.trim();
    if (t === '') { flushPara(); closeList(); continue; }

    let m;
    // 标题
    if ((m = t.match(/^(#{1,3})\s+(.*)/))) {
      flushPara(); closeList();
      const lvl = m[1].length;
      html += `<h${lvl}>${renderInline(m[2])}</h${lvl}>`;
      continue;
    }
    // 引用
    if ((m = t.match(/^>\s?(.*)/))) {
      flushPara(); closeList();
      html += '<blockquote>' + renderInline(m[1]) + '</blockquote>';
      continue;
    }
    // 无序列表
    if ((m = t.match(/^[-*+]\s+(.*)/))) {
      flushPara();
      if (inList !== 'ul') { closeList(); html += '<ul>'; inList = 'ul'; }
      html += '<li>' + renderInline(m[1]) + '</li>';
      continue;
    }
    // 有序列表
    if ((m = t.match(/^\d+[.)]\s+(.*)/))) {
      flushPara();
      if (inList !== 'ol') { closeList(); html += '<ol>'; inList = 'ol'; }
      html += '<li>' + renderInline(m[1]) + '</li>';
      continue;
    }
    // 分隔线
    if (/^(-{3,}|\*{3,})$/.test(t)) { flushPara(); closeList(); html += '<hr>'; continue; }

    closeList();
    paraBuf.push(t);
  }
  if (inCode) { html += '<pre><code>' + escapeHtml(codeBuf.join('\n')) + '</code></pre>'; }
  flushPara();
  closeList();
  return html || escapeHtml(text);
}

/* ================= 消息渲染 ================= */

function createMessageRow(role, content) {
  const row = document.createElement('div');
  row.className = 'message-row ' + role;

  const avatar = document.createElement('div');
  avatar.className = 'avatar ' + role;
  avatar.textContent = role === 'user' ? '👤' : '✨';

  const wrap = document.createElement('div');
  wrap.className = 'message-content';

  const meta = document.createElement('div');
  meta.className = 'message-meta';
  meta.textContent = role === 'user' ? '我' : 'AI 助手';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  if (role === 'assistant') {
    bubble.innerHTML = renderMarkdown(content);
  } else {
    bubble.textContent = content;
  }

  wrap.appendChild(meta);
  wrap.appendChild(bubble);
  row.appendChild(avatar);
  row.appendChild(wrap);
  return row;
}

function appendMessage(role, content) {
  hideEmptyState();
  messagesEl.appendChild(createMessageRow(role, content));
  scrollToBottom();
}

function showTyping() {
  hideEmptyState();
  const row = document.createElement('div');
  row.className = 'message-row assistant typing-row';
  row.innerHTML = `
    <div class="avatar ai">✨</div>
    <div class="message-content">
      <div class="message-meta">AI 助手</div>
      <div class="bubble"><div class="typing-indicator"><span></span><span></span><span></span></div></div>
    </div>`;
  messagesEl.appendChild(row);
  scrollToBottom();
  return row;
}

function hideEmptyState() { emptyStateEl.style.display = 'none'; }
function showEmptyState() { emptyStateEl.style.display = 'flex'; }
function scrollToBottom() { messagesEl.scrollTop = messagesEl.scrollHeight; }

/* ================= 会话列表 ================= */

function renderConversationList() {
  conversationListEl.innerHTML = '';
  if (state.conversations.length === 0) {
    conversationListEl.innerHTML = '<div class="sidebar-section-title" style="padding:16px;color:var(--text-muted)">暂无历史对话</div>';
    return;
  }
  state.conversations.forEach((c) => {
    const item = document.createElement('div');
    item.className = 'conversation-item' + (c.id === state.currentConversationId ? ' active' : '');
    item.innerHTML = `
      <div class="conversation-item-main">
        <div class="conversation-item-title">${escapeHtml(c.title || '新对话')}</div>
        <div class="conversation-item-preview">${escapeHtml(c.preview || '暂无消息')}</div>
      </div>
      <span class="conversation-item-time">${formatTime(c.updated_at)}</span>
      <button class="item-delete" title="删除">
        <svg viewBox="0 0 24 24" width="14" height="14"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </button>`;

    item.addEventListener('click', (e) => {
      if (e.target.closest('.item-delete')) return;
      selectConversation(c.id);
    });
    item.querySelector('.item-delete').addEventListener('click', (e) => {
      e.stopPropagation();
      deleteConversation(c.id);
    });
    conversationListEl.appendChild(item);
  });
}

async function loadConversations() {
  try {
    const res = await axios.get('/api/conversations/');
    state.conversations = res.data.conversations;
    renderConversationList();
  } catch (err) {
    toast('加载会话列表失败', true);
  }
}

/* ================= 选择 / 新建 / 删除 ================= */

async function selectConversation(id) {
  try {
    const res = await axios.get(`/api/conversations/${id}/`);
    state.currentConversationId = id;
    chatHeaderTitleEl.textContent = res.data.conversation.title || '新对话';
    deleteChatBtn.style.display = 'grid';
    renderConversationList();

    // 清空并渲染消息
    messagesEl.innerHTML = '';
    messagesEl.appendChild(emptyStateEl);
    const msgs = res.data.messages;
    if (msgs.length === 0) {
      showEmptyState();
    } else {
      hideEmptyState();
      msgs.forEach((m) => appendMessage(m.role, m.content));
    }
    closeSidebar();
  } catch (err) {
    toast('加载对话失败', true);
  }
}

function newChat() {
  state.currentConversationId = null;
  chatHeaderTitleEl.textContent = '新对话';
  deleteChatBtn.style.display = 'none';
  messagesEl.innerHTML = '';
  messagesEl.appendChild(emptyStateEl);
  showEmptyState();
  renderConversationList();
  messageInputEl.focus();
  closeSidebar();
}

async function deleteConversation(id) {
  if (!confirm('确定删除这段对话吗？删除后不可恢复。')) return;
  try {
    await axios.delete(`/api/conversations/${id}/`);
    toast('已删除对话');
    if (state.currentConversationId === id) {
      state.currentConversationId = null;
    }
    await loadConversations();
    if (state.currentConversationId === null) {
      newChat();
    }
  } catch (err) {
    toast('删除失败', true);
  }
}

/* ================= 发送消息 ================= */

async function sendMessage() {
  const content = messageInputEl.value.trim();
  if (!content || state.sending) return;

  state.sending = true;
  sendBtn.disabled = true;
  messageInputEl.value = '';
  autoResize();

  appendMessage('user', content);

  const typingRow = showTyping();

  try {
    const payload = { message: content };
    if (state.currentConversationId) payload.conversation_id = state.currentConversationId;

    const res = await axios.post('/api/chat/', payload);
    const data = res.data;

    typingRow.remove();

    if (data.error) {
      toast('AI 回复失败：' + data.error, true);
    } else {
      state.currentConversationId = data.conversation_id;
      chatHeaderTitleEl.textContent = data.title || '新对话';
      deleteChatBtn.style.display = 'grid';
      appendMessage('assistant', data.reply.content);
    }
    await loadConversations();
    renderConversationList();
  } catch (err) {
    typingRow.remove();
    const msg = err.response?.data?.error || err.message || '网络错误';
    toast('发送失败：' + msg, true);
    await loadConversations();
  } finally {
    state.sending = false;
    sendBtn.disabled = false;
    messageInputEl.focus();
  }
}

/* ================= 输入框自适应 ================= */

function autoResize() {
  messageInputEl.style.height = 'auto';
  messageInputEl.style.height = Math.min(messageInputEl.scrollHeight, 160) + 'px';
}

/* ================= 侧边栏（移动端） ================= */

const sidebar = $('#sidebar');
const backdrop = $('#backdrop');
function openSidebar() { sidebar.classList.add('open'); backdrop.classList.add('show'); }
function closeSidebar() { sidebar.classList.remove('open'); backdrop.classList.remove('show'); }

/* ================= 事件绑定 ================= */

function bindEvents() {
  $('#sendBtn').addEventListener('click', sendMessage);
  $('#newChatBtn').addEventListener('click', newChat);
  $('#refreshBtn').addEventListener('click', loadConversations);
  $('#deleteChatBtn').addEventListener('click', () => {
    if (state.currentConversationId) deleteConversation(state.currentConversationId);
  });
  $('#sidebarToggle').addEventListener('click', closeSidebar);
  $('#mobileMenuBtn').addEventListener('click', openSidebar);
  backdrop.addEventListener('click', closeSidebar);

  messageInputEl.addEventListener('input', autoResize);
  messageInputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // 建议卡片点击
  document.querySelectorAll('.suggestion-card').forEach((card) => {
    card.addEventListener('click', () => {
      messageInputEl.value = card.dataset.prompt;
      autoResize();
      sendMessage();
    });
  });
}

/* ================= 初始化 ================= */

async function init() {
  bindEvents();
  await loadConversations();
  // 打开后自动继续最近一次对话
  if (state.conversations.length > 0) {
    await selectConversation(state.conversations[0].id);
  } else {
    newChat();
  }
  messageInputEl.focus();
}

document.addEventListener('DOMContentLoaded', init);
