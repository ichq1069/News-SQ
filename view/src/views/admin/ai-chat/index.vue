<template>
  <div class="ai-chat">
    <div class="ac-head">
      <div class="ac-head-left">
        <NSelect
          v-model:value="activeAgentId"
          style="width: 260px"
          placeholder="选择智能体"
          :loading="agentsLoading"
          :disabled="sending"
          :options="agentOptions"
          @update:value="handleAgentChange"
        />
        <span v-if="activeAgent" class="ac-agent-meta">
          {{ activeAgent.skills?.length ? `技能 ${activeAgent.skills.length} 项` : '未配置技能' }}
        </span>
      </div>
      <NButton
        danger
        :disabled="!activeAgentId || messages.length === 0"
        @click="handleClearHistory"
      >
        清空历史
      </NButton>
    </div>

    <div v-if="shortcutList.length" class="ac-skills">
      <span class="ac-skills-label">技能快捷指令：</span>
      <NButton
        v-for="s in shortcutList"
        :key="s.label"
        size="small"
        @click="applyShortcut(s)"
      >
        {{ s.label }}
      </NButton>
    </div>

    <div ref="messagesRef" class="ac-messages">
      <NEmpty v-if="!enabledAgents.length" description="暂无已启用的智能体">
        <NButton type="primary" @click="router.push('/admin/agents')">前往 AI 智能体</NButton>
      </NEmpty>
      <NEmpty
        v-else-if="!messages.length && !sending && !loadingHistory"
        description="发送消息开始对话，或点击上方技能快捷指令"
      />
      <div v-if="loadingHistory" class="ac-loading-spin">
        <NSpin size="small" />
      </div>

      <div v-for="(msg, i) in messages" :key="i" class="ac-msg" :class="msg.role">
        <div class="ac-msg-avatar">{{ msg.role === 'user' ? '我' : 'AI' }}</div>
        <div class="ac-msg-body">
          <div v-if="msg.thinking" class="ac-thinking">
            <NSpin size="small" />
            <span>{{ msg.thinking }}</span>
          </div>
          <div v-if="msg.tool" class="ac-tool-call">
            <span class="ac-tool-name">{{ msg.tool.name }}</span>
          </div>
          <div v-if="msg.content" class="ac-msg-text" v-html="renderMarkdown(msg.content)"></div>
          <div v-if="msg.images?.length" class="ac-msg-images">
            <img
              v-for="(src, imgIdx) in msg.images"
              :key="imgIdx"
              :src="resolvePending(src)"
              class="ac-msg-image"
              alt="对话图片"
            />
          </div>
          <img v-if="msg.screenshot" :src="msg.screenshot" class="ac-shot" alt="页面截图" />
        </div>
      </div>
    </div>

    <div class="ac-input">
      <div v-if="pendingImages.length" class="ac-pending-images">
        <div v-for="(src, idx) in pendingImages" :key="idx" class="ac-pending-item">
          <img :src="resolvePending(src)" alt="待发送图片" />
          <span class="ac-pending-remove" @click="removePendingImage(idx)">×</span>
        </div>
      </div>
      <div class="ac-input-row">
        <NInput
          v-model:value="chatInput"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="输入消息，Enter 发送，Shift+Enter 换行；粘贴图片链接可随消息解析"
          :disabled="!activeAgentId || sending"
          @keydown="handleEnter"
        />
        <div class="ac-input-actions">
          <NButton :disabled="!activeAgentId || sending" @click="openFilePicker">图片</NButton>
          <NPopover trigger="click" placement="top-end" :width="400" @update:show="onGalleryShow">
            <template #trigger>
              <NButton :disabled="!activeAgentId || sending">从图库</NButton>
            </template>
            <div class="ac-gallery">
              <NSpin :show="galleryLoading">
                <div v-if="galleryImages.length" class="ac-gallery-grid">
                  <div
                    v-for="img in galleryImages"
                    :key="img._id"
                    class="ac-gallery-item"
                    @click="pickGalleryImage(img)"
                  >
                    <img :src="resolvePending(img.thumb || img.url)" alt="图库图片" />
                  </div>
                </div>
                <NEmpty v-else description="暂无图片" size="small" style="margin: 16px 0" />
              </NSpin>
            </div>
          </NPopover>
          <NButton
            type="primary"
            :loading="sending"
            :disabled="!activeAgentId || (!chatInput.trim() && !pendingImages.length)"
            @click="sendChat"
          >
            发送
          </NButton>
        </div>
      </div>
      <input
        ref="fileInputRef"
        type="file"
        accept="image/*"
        style="display: none"
        @change="handleFileChange"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue';
import { useRouter } from 'vue-router';
import type { AxiosRequestConfig } from 'axios';
import MarkdownIt from 'markdown-it';
import { NButton, NEmpty, NInput, NSelect, NSpin, useDialog, useMessage } from 'naive-ui';
import axios from '@/stores/axios';
import { resolveImageUrl } from '@/stores/formatDate';
import { useUserStore } from '@/stores/user';

defineOptions({ name: 'admin-ai-chat' });

interface AgentItem {
  _id: string;
  name: string;
  enabled: boolean;
  skills?: string[];
}

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  thinking?: string;
  tool?: { name: string; args?: unknown } | null;
  screenshot?: string;
  images?: string[];
}

interface SkillShortcut {
  skill: string;
  label: string;
  text: string;
}

const userStore = useUserStore();
const router = useRouter();
const message = useMessage();
const dialog = useDialog();

const md = new MarkdownIt({ html: false, linkify: true, breaks: true });
const renderMarkdown = (text: string) => (text ? md.render(text) : '');

const agents = ref<AgentItem[]>([]);
const agentsLoading = ref(false);
const activeAgentId = ref<string | null>(null);
const messages = ref<ChatMessage[]>([]);
const messagesRef = ref<HTMLElement | null>(null);
const chatInput = ref('');
const sending = ref(false);
const loadingHistory = ref(false);

const enabledAgents = computed(() => agents.value.filter(a => a.enabled));
const activeAgent = computed(
  () => enabledAgents.value.find(a => a._id === activeAgentId.value) || null
);
const agentOptions = computed(() =>
  enabledAgents.value.map(a => ({ label: a.name, value: a._id }))
);

const SKILL_SHORTCUTS: SkillShortcut[] = [
  { skill: 'notion_query', label: '列出 Notion 画廊图片', text: '列出 Notion 画廊图片' },
  { skill: 'browser_navigate', label: '抓取网页图片', text: '打开 https://example.com 抓取页面图片' },
  { skill: 'browser_screenshot', label: '网页截图', text: '对 https://example.com 截图' },
  { skill: 'browser_extract', label: '提取网页正文', text: '提取 https://example.com 页面正文' },
  { skill: 'ocr', label: '识别图片文字', text: '识别图片中的文字：' },
  { skill: 'tag_generate', label: '生成图片标签', text: '为图片生成标签：' },
  { skill: 'desc_translate', label: '翻译图片描述', text: '把图片描述翻译成英文：' },
  { skill: 'image_audit', label: '审核图片内容', text: '审核图片内容：' },
  { skill: 'nsfw_check', label: '敏感内容检查', text: '检查图片是否包含敏感内容：' },
  { skill: 'notion_update', label: '同步信息到 Notion', text: '把图片信息同步回 Notion：' },
  { skill: 'db_query', label: '查询数据库', text: '统计 images 集合中 status=pending 的数量' },
  { skill: 'navigate', label: '打开系统配置', text: '打开系统配置' },
  { skill: 'navigate', label: '打开模型配置', text: '打开模型配置' },
  { skill: 'navigate', label: '打开相册管理', text: '打开相册管理' },
  { skill: 'navigate', label: '打开图片管理', text: '打开图片管理' },
  { skill: 'navigate', label: '打开日志', text: '打开日志' }
];

const shortcutList = computed(() => {
  const skills = activeAgent.value?.skills || [];
  // navigate 为服务端关键词直判，任何智能体都可用
  return SKILL_SHORTCUTS.filter(s => s.skill === 'navigate' || skills.includes(s.skill));
});

const applyShortcut = (s: SkillShortcut) => {
  chatInput.value = s.text;
};

// ===== 对话图片：本地上传 / 图片链接 / 图库选择 =====
const pendingImages = ref<string[]>([]);
const fileInputRef = ref<HTMLInputElement | null>(null);
const galleryImages = ref<{ _id: string; url: string; thumb?: string }[]>([]);
const galleryLoading = ref(false);
const MAX_CHAT_IMAGE_BYTES = 10 * 1024 * 1024;

const resolvePending = (src: string) =>
  resolveImageUrl(userStore.config?.site?.url || '', src);

const openFilePicker = () => {
  fileInputRef.value?.click();
};

const addPendingImage = (url: string) => {
  if (url && !pendingImages.value.includes(url)) {
    pendingImages.value.push(url);
  }
};

const removePendingImage = (idx: number) => {
  pendingImages.value.splice(idx, 1);
};

const handleFileChange = async (e: Event) => {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file) return;
  if (file.size > MAX_CHAT_IMAGE_BYTES) {
    message.warning('图片不能超过 10MB');
    return;
  }
  const formData = new FormData();
  formData.append('image', file);
  try {
    const { data } = await axios.post('/api/upload', formData, {
      timeout: 120000,
      allowConcurrent: true
    } as AxiosRequestConfig);
    if (data?.url) {
      addPendingImage(data.url);
      message.success('已添加图片');
    } else {
      message.error(data?.error || '上传失败');
    }
  } catch (err: any) {
    message.error(err?.response?.data?.error || '图片上传失败');
  }
};

const onGalleryShow = async (show: boolean) => {
  if (!show) return;
  galleryLoading.value = true;
  try {
    const { data } = await axios.post('/api/admin/images', { page: 1, limit: 12 });
    galleryImages.value = data.images || [];
  } catch {
    message.error('获取图库图片失败');
  } finally {
    galleryLoading.value = false;
  }
};

const pickGalleryImage = (img: { _id: string; url: string; thumb?: string }) => {
  addPendingImage(img.url);
  message.success('已添加图片');
};

// 发送时从消息文本识别图片链接（http(s) ...png|jpg|...）
const TEXT_IMAGE_URL_RE =
  /https?:\/\/[^\s，。）)】"'）]+\.(?:png|jpe?g|gif|webp|bmp|svg)(?:\?[^\s，。）)】"'）]*)?/gi;

const collectTextImageUrls = (text: string): string[] => {
  const matches = text.match(TEXT_IMAGE_URL_RE) || [];
  return Array.from(new Set(matches));
};

const fetchAgents = async () => {
  agentsLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/agents', { params: { page: 1, limit: 50 } });
    agents.value = data.agents || [];
    if (!activeAgentId.value && enabledAgents.value.length) {
      activeAgentId.value = enabledAgents.value[0]._id;
      await loadHistory();
    }
  } catch (e: any) {
    message.error(e.response?.data?.error || '加载智能体失败');
  } finally {
    agentsLoading.value = false;
  }
};

const scrollToBottom = () => {
  if (messagesRef.value) messagesRef.value.scrollTop = messagesRef.value.scrollHeight;
};

const loadHistory = async () => {
  if (!activeAgentId.value) return;
  loadingHistory.value = true;
  messages.value = [];
  try {
    const { data } = await axios.get('/api/admin/ai-chat/history', {
      params: { agentId: activeAgentId.value }
    });
    messages.value = (data.messages || []).map((m: any) => ({
      role: m.role,
      content: m.content,
      tool: m.tool ? { name: m.tool } : null
    }));
    await nextTick();
    scrollToBottom();
  } catch (e: any) {
    message.error(e.response?.data?.error || '加载历史失败');
  } finally {
    loadingHistory.value = false;
  }
};

const handleAgentChange = async () => {
  await loadHistory();
};

const handleClearHistory = () => {
  dialog.warning({
    title: '清空历史',
    content: '清空该智能体的全部对话历史？',
    positiveText: '清空',
    negativeText: '取消',
    onPositiveClick: clearHistory
  });
};

const clearHistory = async () => {
  try {
    await axios.delete('/api/admin/ai-chat/history', {
      params: { agentId: activeAgentId.value }
    });
    messages.value = [];
    message.success('历史已清空');
  } catch (e: any) {
    message.error(e.response?.data?.error || '清空失败');
  }
};

const handleEnter = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendChat();
  }
};

const sendChat = async () => {
  const text = chatInput.value.trim();
  if ((!text && !pendingImages.value.length) || sending.value || !activeAgentId.value) return;
  const images = Array.from(new Set([...pendingImages.value, ...collectTextImageUrls(text)]));
  const displayText = text || '（发送了图片）';
  chatInput.value = '';
  pendingImages.value = [];
  messages.value.push({ role: 'user', content: displayText, images: images.length ? images : undefined });
  const assistantMsg: ChatMessage = { role: 'assistant', content: '', thinking: '', tool: null };
  messages.value.push(assistantMsg);
  sending.value = true;
  await nextTick();
  scrollToBottom();

  try {
    const resp = await fetch(`/api/admin/agents/${activeAgentId.value}/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
      },
      body: JSON.stringify({
        message: displayText,
        context: { page: 'ai_chat' },
        images
      })
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ error: '请求失败' }));
      assistantMsg.content = err.error || '请求失败';
      return;
    }
    const reader = resp.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = line.slice(6);
        if (payload === '[DONE]') continue;
        try {
          const evt = JSON.parse(payload);
          if (evt.type === 'thinking') {
            assistantMsg.thinking = (assistantMsg.thinking || '') + (evt.content || '');
          } else if (evt.type === 'tool_call') {
            assistantMsg.tool = { name: evt.tool, args: evt.args };
          } else if (evt.type === 'result') {
            assistantMsg.content = (assistantMsg.content || '') + evt.content;
          } else if (evt.type === 'screenshot') {
            assistantMsg.screenshot = evt.data;
          } else if (evt.type === 'navigate') {
            assistantMsg.tool = { name: 'navigate', args: { path: evt.path } };
            if (evt.path && typeof evt.path === 'string') {
              router.push(evt.path);
            }
          }
        } catch {
          /* ignore malformed */
        }
        await nextTick();
        scrollToBottom();
      }
    }
    if (!assistantMsg.content) assistantMsg.content = '(无响应)';
  } catch {
    assistantMsg.content = assistantMsg.content || '连接中断，请重试';
  } finally {
    assistantMsg.thinking = '';
    sending.value = false;
    await nextTick();
    scrollToBottom();
  }
};

onMounted(() => {
  fetchAgents();
});
</script>

<style scoped>
.ai-chat {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 160px);
  min-height: 420px;
  background: var(--stb-surface);
  border: 1px solid rgba(5, 0, 0, 0.06);
  border-radius: 8px;
  overflow: hidden;
}

.ac-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(5, 0, 0, 0.06);
}

.ac-head-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.ac-agent-meta {
  font-size: 12px;
  color: var(--stb-text-3);
}

.ac-skills {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 16px;
  background: var(--stb-surface-soft);
  border-bottom: 1px solid rgba(5, 0, 0, 0.06);
}

.ac-skills-label {
  font-size: 12px;
  color: var(--stb-text-3);
}

.ac-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.ac-loading-spin {
  display: block;
  text-align: center;
  margin: 8px 0;
}

.ac-msg {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}

.ac-msg.user {
  flex-direction: row-reverse;
}

.ac-msg-avatar {
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  background: #eef2ff;
  color: #4c9aff;
}

.ac-msg.user .ac-msg-avatar {
  background: #4c9aff;
  color: #fff;
}

.ac-msg-body {
  max-width: 78%;
  min-width: 0;
}

.ac-msg-text {
  padding: 8px 12px;
  border-radius: 8px;
  background: #f4f6fa;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
  overflow-wrap: anywhere;
}

.ac-msg.user .ac-msg-text {
  background: #4c9aff;
  color: #fff;
}

.ac-thinking {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--stb-text-3);
  margin-bottom: 6px;
}

.ac-tool-call {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #7c5cff;
  background: rgba(124, 92, 255, 0.08);
  border-radius: 6px;
  padding: 3px 8px;
  margin-bottom: 6px;
}

.ac-shot {
  display: block;
  max-width: 360px;
  width: 100%;
  border-radius: 8px;
  border: 1px solid rgba(5, 0, 0, 0.08);
  margin-top: 6px;
}

.ac-input {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid rgba(5, 0, 0, 0.06);
  background: var(--stb-surface);
}

.ac-input :deep(.n-input) {
  resize: none;
}

.ac-input-row {
  display: flex;
  align-items: flex-end;
  gap: 10px;
}

.ac-input-actions {
  display: flex;
  gap: 8px;
}

.ac-pending-images {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.ac-pending-item {
  position: relative;
  width: 56px;
  height: 56px;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(5, 0, 0, 0.1);
}

.ac-pending-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.ac-pending-remove {
  position: absolute;
  top: 0;
  right: 0;
  width: 16px;
  height: 16px;
  line-height: 14px;
  text-align: center;
  font-size: 12px;
  color: #fff;
  background: rgba(0, 0, 0, 0.55);
  cursor: pointer;
  border-bottom-left-radius: 4px;
}

.ac-gallery-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
}

.ac-gallery-item {
  cursor: pointer;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(5, 0, 0, 0.08);
}

.ac-gallery-item img {
  width: 100%;
  height: 72px;
  object-fit: cover;
  display: block;
}

.ac-msg-images {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.ac-msg-image {
  width: 96px;
  height: 96px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid rgba(5, 0, 0, 0.08);
}
</style>
