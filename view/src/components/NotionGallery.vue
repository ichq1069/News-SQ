<template>
  <div class="notion-gallery">
    <div class="ng-toolbar">
      <a-input-search
        v-model:value="searchQuery"
        placeholder="搜索名称/标签/备注"
        style="width: 280px;"
        allow-clear
        @search="fetchGallery"
        @press-enter="fetchGallery"
      />
      <a-button @click="fetchGallery">刷新</a-button>
      <span class="ng-count">共 {{ total }} 张</span>
    </div>

    <a-spin :spinning="loading">
      <div v-if="!loading && galleryImages.length === 0" class="ng-empty">
        <a-empty :description="emptyDesc" />
      </div>
      <div v-else class="ng-grid">
        <div v-for="img in galleryImages" :key="img.id" class="ng-card">
          <div class="ng-thumb">
            <img v-img-fade :src="img.link" :alt="img.name" @error="img._broken = true" />
            <span v-if="img._broken" class="ng-broken">图片不可用</span>
          </div>
          <div class="ng-info">
            <div class="ng-name" :title="img.name">{{ img.name || '未命名' }}</div>
            <div class="ng-tags" v-if="img.tags">{{ img.tags }}</div>
            <div class="ng-meta">
              <span v-if="img.uploader">{{ img.uploader }}</span>
              <span v-if="img.uploadedAt">{{ formatDate(img.uploadedAt) }}</span>
            </div>
          </div>
        </div>
      </div>
    </a-spin>

    <a-pagination
      v-if="total > 0"
      class="ng-pagination"
      v-model:current="page"
      v-model:page-size="limit"
      :total="total"
      show-size-changer
      @change="fetchGallery"
    />

    <!-- AI 浏览对话面板 -->
    <div class="ng-chat-wrap">
      <button class="ng-chat-toggle" :class="{ on: chatOpen }" @click="chatOpen = !chatOpen">
        <span v-if="chatOpen">✕</span>
        <span v-else>💬</span>
      </button>
      <transition name="ng-chat">
        <div v-if="chatOpen" class="ng-chat-panel">
          <div class="ng-chat-head">
            <span>AI 浏览对话</span>
            <a-button type="link" size="small" @click="clearChat">清空</a-button>
          </div>
          <div class="ng-chat-messages" ref="messagesRef">
            <div
              v-for="(msg, i) in messages"
              :key="i"
              class="ng-msg"
              :class="msg.role"
            >
              <div class="ng-msg-avatar">{{ msg.role === 'user' ? '我' : 'AI' }}</div>
              <div class="ng-msg-body">
                <template v-if="msg.thinking">
                  <div class="ng-thinking">
                    <a-spin size="small" />
                    <span>{{ msg.thinking }}</span>
                  </div>
                </template>
                <template v-if="msg.tool">
                  <div class="ng-tool-call">
                    <span class="ng-tool-name">🔧 {{ msg.tool.name }}</span>
                    <span class="ng-tool-args">{{ JSON.stringify(msg.tool.args) }}</span>
                  </div>
                </template>
                <div class="ng-msg-text" v-html="renderMarkdown(msg.content)"></div>
              </div>
            </div>
          </div>
          <div class="ng-chat-input">
            <a-input
              v-model:value="chatInput"
              placeholder="例如：列出所有标签含摄影的图片"
              @press-enter="sendChat"
            />
            <a-button type="primary" @click="sendChat" :loading="chatSending">发送</a-button>
          </div>
        </div>
      </transition>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick, computed } from 'vue'
import { message } from 'ant-design-vue'
import axios from '@/stores/axios'
import { useUserStore } from '@/stores/user'
import { formatDate } from '@/utils/datetime'
import MarkdownIt from 'markdown-it'

const userStore = useUserStore()
const md = new MarkdownIt({ html: false, linkify: true, breaks: true })

const renderMarkdown = (text) => {
  if (!text) return ''
  return md.render(text)
}

const loading = ref(false)
const galleryImages = ref([])
const searchQuery = ref('')
const page = ref(1)
const limit = ref(30)
const total = ref(0)
const emptyDesc = ref('暂无数据')

const chatOpen = ref(false)
const chatInput = ref('')
const chatSending = ref(false)
const messages = ref([])
const messagesRef = ref(null)

const fetchGallery = async () => {
  loading.value = true
  try {
    const { data } = await axios.get('/api/admin/notion/gallery', {
      params: { page: page.value, limit: limit.value, search: searchQuery.value }
    })
    galleryImages.value = data.images || []
    total.value = data.total || 0
    if (data.images.length === 0) {
      emptyDesc.value = searchQuery.value ? '未匹配到图片' : 'Notion 数据库暂无图片'
    }
  } catch (e) {
    const msg = e.response?.data?.error || '加载失败'
    message.error(msg)
    emptyDesc.value = msg
    galleryImages.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

const sendChat = async () => {
  const text = chatInput.value.trim()
  if (!text || chatSending.value) return
  chatInput.value = ''
  messages.value.push({ role: 'user', content: text })
  await nextTick()
  scrollToBottom()

  // 找一个已启用的 Agent（含浏览器/Notion 技能）
  let agentId = null
  try {
    const { data } = await axios.get('/api/admin/agents', { params: { page: 1, limit: 50 } })
    const agent = (data.agents || []).find(
      (a) => a.enabled && a.skills.some((s) => ['notion_query', 'browser_navigate', 'browser_screenshot', 'browser_extract'].includes(s))
    )
    agentId = agent?._id
  } catch { /* ignore */ }

  const assistantMsg = { role: 'assistant', content: '', thinking: '', tool: null }
  messages.value.push(assistantMsg)
  chatSending.value = true
  await nextTick()
  scrollToBottom()

  if (!agentId) {
    assistantMsg.content = '未找到已启用且带浏览器/Notion 技能的智能体。请在「AI 智能体」管理页创建并启用一个含 browser_navigate 或 notion_query 技能的智能体。'
    chatSending.value = false
    return
  }

  try {
    const endpoint = `/api/admin/agents/${agentId}/chat`
    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
      },
      body: JSON.stringify({
        message: text,
        context: { page: 'notion_gallery', search: searchQuery.value }
      })
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ error: '请求失败' }))
      assistantMsg.content = err.error || '请求失败'
      return
    }
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop()
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const payload = line.slice(6)
        if (payload === '[DONE]') continue
        try {
          const evt = JSON.parse(payload)
          if (evt.type === 'thinking') {
            assistantMsg.thinking = (assistantMsg.thinking || '') + evt.content
          } else if (evt.type === 'tool_call') {
            assistantMsg.tool = { name: evt.tool, args: evt.args }
          } else if (evt.type === 'result') {
            assistantMsg.content = (assistantMsg.content || '') + evt.content
          }
        } catch { /* ignore malformed */ }
        await nextTick()
        scrollToBottom()
      }
    }
  } catch (e) {
    assistantMsg.content = assistantMsg.content || '连接中断，请重试'
  } finally {
    chatSending.value = false
  }
}

const clearChat = () => {
  messages.value = []
}

const scrollToBottom = () => {
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  }
}

onMounted(() => {
  fetchGallery()
})
</script>

<style scoped>
.notion-gallery {
  padding: 16px;
  position: relative;
}
.ng-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.ng-count {
  font-size: 13px;
  color: var(--stb-text-3);
}
.ng-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 14px;
}
.ng-card {
  border: 1px solid var(--stb-border-soft);
  border-radius: 8px;
  overflow: hidden;
  background: var(--stb-surface);
  transition: box-shadow 0.2s;
}
.ng-card:hover {
  box-shadow: var(--stb-shadow);
}
.ng-thumb {
  position: relative;
  aspect-ratio: 3 / 2;
  background: var(--stb-surface-soft);
  overflow: hidden;
}
.ng-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.ng-broken {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: #ff4d4f;
  background: rgba(255, 77, 79, 0.12);
}
.ng-info {
  padding: 10px;
}
.ng-name {
  font-size: 13px;
  color: var(--stb-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ng-tags {
  font-size: 12px;
  color: #1677ff;
  margin-top: 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ng-meta {
  font-size: 11px;
  color: var(--stb-text-3);
  margin-top: 4px;
  display: flex;
  gap: 8px;
}
.ng-pagination {
  margin-top: 16px;
  text-align: right;
}
.ng-empty {
  text-align: center;
  padding: 60px 0;
}

/* AI 对话面板 */
.ng-chat-wrap {
  position: fixed;
  bottom: 24px;
  right: 24px;
  z-index: 1000;
}
.ng-chat-toggle {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  border: none;
  background: #1677ff;
  color: #fff;
  font-size: 20px;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(22,119,255,0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.2s;
}
.ng-chat-toggle:hover {
  transform: scale(1.08);
}
.ng-chat-panel {
  position: absolute;
  bottom: 60px;
  right: 0;
  width: 420px;
  max-height: 560px;
  background: var(--stb-surface);
  border: 1px solid var(--stb-border-soft);
  border-radius: 12px;
  box-shadow: var(--stb-shadow);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.ng-chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: #1677ff;
  color: #fff;
  font-weight: 600;
  font-size: 14px;
}
.ng-chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  max-height: 400px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ng-msg {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
.ng-msg.user {
  flex-direction: row-reverse;
}
.ng-msg-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: #fff;
  flex-shrink: 0;
}
.ng-msg.user .ng-msg-avatar {
  background: #1677ff;
}
.ng-msg.assistant .ng-msg-avatar {
  background: #52c41a;
}
.ng-msg-body {
  flex: 1;
  background: var(--stb-surface-soft);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
  line-height: 1.6;
  max-width: 85%;
}
.ng-msg.user .ng-msg-body {
  background: #e6f4ff;
}
.ng-thinking {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--stb-text-3);
  font-size: 12px;
}
.ng-tool-call {
  margin: 4px 0;
  padding: 4px 8px;
  background: rgba(250, 140, 22, 0.14);
  border-radius: 4px;
  font-size: 11px;
}
.ng-tool-name {
  font-weight: 600;
  color: #fa8c16;
}
.ng-tool-args {
  color: var(--stb-text-3);
  margin-left: 4px;
}
.ng-chat-input {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid #f0f0f0;
}
.ng-chat-input .ant-input {
  flex: 1;
}
</style>