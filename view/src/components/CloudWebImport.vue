<template>
  <div class="cw-root">
    <!-- 云端配置：密钥与服务地址（仅存本浏览器） -->
    <div v-if="configOpen" class="cw-config">
      <div class="cw-config-row">
        <a-input
          v-model:value="secretInput"
          placeholder="云端密钥（?secret=）"
          allow-clear
          :disabled="busy"
          @press-enter="saveConfig"
        />
        <a-input
          v-model:value="baseInput"
          placeholder="云端服务地址"
          allow-clear
          :disabled="busy"
          @press-enter="saveConfig"
        />
        <a-button type="primary" :disabled="busy || !secretInput.trim()" @click="saveConfig">
          保存
        </a-button>
      </div>
      <div class="cw-hint">密钥仅保存在本浏览器，只会发送到云端服务，不经过本站后端。</div>
    </div>
    <div v-else class="cw-config-bar">
      <span class="cw-hint">目标相册：{{ albumName || albumId }} · 云端服务：{{ cloudBase() }}</span>
      <a-button size="small" type="link" :disabled="busy" @click="configOpen = true">修改密钥</a-button>
    </div>

    <!-- 断点续传恢复条：上次云端导入未完成 -->
    <div v-if="phase === 'idle' && resumeInfo" class="cw-resume">
      <span class="cw-hint">
        上次云端导入未完成：{{ resumeInfo.albumName || resumeInfo.albumId }} · {{ resumeInfo.total }} 张
      </span>
      <a-button size="small" type="primary" @click="resumePending">继续</a-button>
      <a-button size="small" @click="discardPending">丢弃</a-button>
    </div>

    <!-- 上次云端导入失败：提供补录重试入口 -->
    <div v-if="phase === 'idle' && failedResume" class="cw-resume">
      <span class="cw-hint">
        上次云端导入失败：成功 {{ failedResume.succeeded }} · 失败 {{ failedResume.failed }} 张
      </span>
      <a-button size="small" type="primary" :loading="retrying" @click="retryFailedResume">补录重试</a-button>
      <a-button size="small" @click="dismissFailedResume">清除</a-button>
    </div>

    <!-- 阶段 0：输入与预览 -->
    <template v-if="phase === 'idle'">
      <div class="cw-input-block">
        <a-textarea
          v-model:value="input"
          :rows="2"
          placeholder="粘贴 Google 相册分享链接；或多条图片直链（每行一条）"
          :disabled="busy"
        />
        <div class="cw-input-actions">
          <a-button :loading="parsing" :disabled="busy || !singleLineUrl" @click="runParse">
            解析预览
          </a-button>
        </div>
      </div>

      <div v-if="images.length" class="cw-toolbar">
        <a-button size="small" :disabled="busy" @click="selectAll(true)">全选</a-button>
        <a-button size="small" :disabled="busy" @click="invertSelection">反选</a-button>
        <a-button size="small" :disabled="busy" @click="selectAll(false)">清空</a-button>
        <span class="cw-selected">已选 {{ selectedCount }} / {{ images.length }} 张</span>
        <span class="cw-public-label">公开到图片广场</span>
        <a-switch
          v-model:checked="publicFlag"
          checked-children="开"
          un-checked-children="关"
          :disabled="busy"
        />
      </div>

      <div v-if="images.length" class="cw-grid">
        <div
          v-for="(img, i) in images"
          :key="i"
          class="cw-cell"
          :class="{ checked: img.checked }"
          @click="toggle(i)"
        >
          <template v-if="!img.loadError">
            <img :src="img.src" loading="lazy" alt="" @error="img.loadError = true" />
          </template>
          <div v-else class="cw-placeholder">预览失败<br />仍可导入</div>
          <span v-if="img.imported" class="cw-imported">已导入</span>
          <span class="cw-check">
            <CheckOutlined v-if="img.checked" />
          </span>
        </div>
      </div>

      <div class="cw-footer">
        <a-button
          type="primary"
          :loading="submitting"
          :disabled="busy || submitCount === 0"
          @click="submitCloud"
        >
          提交下载 {{ submitCount }} 张到云端
        </a-button>
        <span v-if="submitCount === 0" class="cw-hint">输入链接并解析，或直接粘贴图片直链</span>
      </div>

      <!-- 按云端批次 ID 直接入库：救回已下载未入库的批次 -->
      <div class="cw-batch-row">
        <a-input
          v-model:value="batchIdInput"
          placeholder="云端批次 ID（云端日志中的 batch_id）"
          :disabled="busy"
          allow-clear
        />
        <a-button :loading="batchImporting" :disabled="busy || !batchIdInput.trim()" @click="importByBatchId">
          按批次入库
        </a-button>
      </div>
    </template>

    <!-- 阶段 1：云端下载 -->
    <div v-else-if="phase === 'cloud'" class="cw-phase">
      <a-progress :percent="cloudPercent" status="active" />
      <div class="cw-phase-text">
        云端下载中：已完成 {{ cloudStat.completed }} / 共 {{ cloudStat.total }}，待处理
        {{ cloudStat.pending }}，失败 {{ cloudStat.failed }}
      </div>
      <div v-if="batchIdDisplay" class="cw-hint">批次 ID：{{ batchIdDisplay }}（超时可用此 ID 按批次入库）</div>
      <div class="cw-phase-actions">
        <a-button size="small" @click="handleClose">关闭（后台继续入库）</a-button>
      </div>
    </div>

    <!-- 阶段 2：本地写入相册 -->
    <div v-else-if="phase === 'import'" class="cw-phase">
      <a-progress :percent="importPercent" status="active" />
      <div class="cw-phase-text">写入相册：{{ importProgress.done }} / {{ importProgress.total }}</div>
      <div class="cw-phase-actions">
        <a-button size="small" @click="handleClose">转入后台</a-button>
      </div>
    </div>

    <!-- 阶段 3：结果 -->
    <div v-else-if="phase === 'done' && result" class="cw-result">
      <div class="cw-result-summary">
        <span class="ok">成功 {{ result.succeeded.length }}</span>
        <span class="skip">已存在跳过 {{ result.skipped.length }}</span>
        <span class="fail">失败 {{ result.failed.length }}</span>
      </div>
      <div v-if="result.failed.length" class="cw-retry-row">
        <a-button size="small" :loading="retrying" @click="retryDoneTask">云端补录重试</a-button>
        <span class="cw-hint">云端补成功的条目可再次入库</span>
      </div>
      <div v-if="result.failed.length" class="cw-result-list">
        <div v-for="(f, i) in result.failed" :key="i" class="cw-result-item fail">
          <span class="cw-url">{{ f.url }}</span>
          <span class="cw-reason">{{ f.error }}</span>
        </div>
      </div>
      <div v-if="result.skipped.length" class="cw-result-list">
        <div v-for="(s, i) in result.skipped" :key="i" class="cw-result-item skip">
          <span class="cw-url">{{ s.url }}</span>
          <span class="cw-reason">{{ s.reason || '已存在相同图片' }}</span>
        </div>
      </div>
      <div class="cw-footer">
        <a-button @click="resetInput">再导入一批</a-button>
        <a-button type="primary" @click="handleClose">完成</a-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { message } from 'ant-design-vue'
import { CheckOutlined } from '@ant-design/icons-vue'
import { useUserStore } from '@/stores/user'

const props = defineProps({
  albumId: { type: String, default: '' },
  albumName: { type: String, default: '' },
  prefillUrls: { type: Array, default: () => [] },
  pageTitle: { type: String, default: '' },
  // 链接库/相册原始页面地址：用于 LinkEntry 状态回写（sourceUrl 可能被 batch 兜底覆盖）
  sourceUrl: { type: String, default: '' }
})
const emit = defineEmits(['imported', 'close', 'busy'])

const userStore = useUserStore()

const SECRET_KEY = 'stb_cloud_import_secret'
const BASE_KEY = 'stb_cloud_import_base'
const PENDING_KEY = 'stb_cloud_import_pending'
const DEFAULT_BASE = 'https://r2-down.wo58.cn'
const MAX_STATUS_POLLS = 150
const MAX_NETWORK_ERRORS = 5

class CloudApiError extends Error {
  constructor(kind, msg) {
    super(msg)
    this.kind = kind
  }
}

const hasSecret = () => Boolean((localStorage.getItem(SECRET_KEY) || '').trim())
const cloudBase = () => (localStorage.getItem(BASE_KEY) || DEFAULT_BASE).replace(/\/+$/, '')

const input = ref('')
const secretInput = ref(localStorage.getItem(SECRET_KEY) || '')
const baseInput = ref(localStorage.getItem(BASE_KEY) || DEFAULT_BASE)
const configOpen = ref(!hasSecret())
const images = ref([])
const publicFlag = ref(false)
const phase = ref('idle')
const parsing = ref(false)
const submitting = ref(false)
const cloudStat = ref({ total: 0, completed: 0, pending: 0, failed: 0 })
const importProgress = ref({ done: 0, total: 0 })
const result = ref(null)
const sourceUrl = ref('')
const resumeInfo = ref(null)
const failedResume = ref(null)
const retrying = ref(false)
const batchIdInput = ref('')
const batchIdDisplay = ref('')
const batchImporting = ref(false)

let batchId = ''
let importTaskId = ''
let pairs = []
let cloudTimer = null
let importTimer = null
let cloudPollCount = 0
let cloudNetFails = 0
let cloudEmptyStatus = 0

const busy = computed(
  () => parsing.value || submitting.value || phase.value !== 'idle'
)

// 父组件「云端导入」预填的图片直链：挂载时按行写入链接表单
if (Array.isArray(props.prefillUrls) && props.prefillUrls.length) {
  input.value = props.prefillUrls.join('\n')
}

// 云端流程执行中通知父组件禁用模式切换，防止轮询状态被切走
watch(busy, (v) => emit('busy', v), { immediate: true })
const singleLineUrl = computed(() => {
  const lines = input.value.split('\n').map((s) => s.trim()).filter(Boolean)
  return lines.length === 1 && /^https?:\/\//i.test(lines[0]) ? lines[0] : ''
})
const directUrls = computed(() =>
  input.value
    .split('\n')
    .map((s) => s.trim())
    .filter((s) => /^https?:\/\//i.test(s))
)
const selectedCount = computed(() => images.value.filter((i) => i.checked).length)
const submitCount = computed(() => (images.value.length ? selectedCount.value : directUrls.value.length))
const cloudPercent = computed(() => {
  const { total, completed, failed } = cloudStat.value
  return total > 0 ? Math.round(((completed + failed) / total) * 100) : 0
})
const importPercent = computed(() =>
  importProgress.value.total > 0
    ? Math.round((importProgress.value.done / importProgress.value.total) * 100)
    : 0
)

const authHeaders = () => ({
  'Content-Type': 'application/json',
  Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
})

const saveConfig = () => {
  const secret = secretInput.value.trim()
  if (!secret) {
    message.warning('请输入云端密钥')
    return
  }
  if (secret.length > 512) {
    message.warning('密钥过长')
    return
  }
  localStorage.setItem(SECRET_KEY, secret)
  localStorage.setItem(BASE_KEY, baseInput.value.trim() || DEFAULT_BASE)
  configOpen.value = false
  message.success('云端密钥已保存')
}

// 云端请求统一出口：全端点 ?secret= query 鉴权（与 r2-down API 文档一致）；只发往云端域名
const cloudFetch = async (pathAndQuery, { method = 'GET', body, timeout = 30000 } = {}) => {
  const secret = (localStorage.getItem(SECRET_KEY) || '').trim()
  if (!secret) {
    configOpen.value = true
    throw new CloudApiError('auth', '请先配置云端密钥')
  }
  let url = `${cloudBase()}${pathAndQuery}`
  url += `${url.includes('?') ? '&' : '?'}secret=${encodeURIComponent(secret)}`
  // text/plain 属 CORS 简单请求头，避免触发 OPTIONS 预检（云端 Worker 用 request.json() 解析，不校验 Content-Type）
  const headers = body ? { 'Content-Type': 'text/plain;charset=UTF-8' } : {}
  let resp
  try {
    resp = await fetch(url, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(timeout)
    })
  } catch (error) {
    if (error && (error.name === 'TimeoutError' || error.name === 'AbortError')) {
      throw new CloudApiError('network', '云端请求超时，请稍后重试')
    }
    throw new CloudApiError('network', '无法连接云端服务（检查网络或云端跨域配置）')
  }
  const raw = await resp.json().catch(() => ({}))
  if (resp.status === 401) {
    configOpen.value = true
    throw new CloudApiError('auth', raw.error || '云端密钥无效或未配置')
  }
  if (!resp.ok) {
    throw new CloudApiError('api', raw.error || `云端服务返回 HTTP ${resp.status}`)
  }
  // 新版云端统一 { success, data }；旧版直接业务字段
  if (raw && typeof raw === 'object' && 'success' in raw) {
    if (raw.success === false) {
      throw new CloudApiError('api', raw.error || '云端返回失败')
    }
    return raw.data && typeof raw.data === 'object' ? raw.data : {}
  }
  return raw
}

// 批量标记已导入来源：命中的默认取消勾选并标角标
const markImported = async () => {
  const urls = images.value.map((img) => img.src).filter(Boolean)
  if (!urls.length) return
  try {
    const resp = await fetch('/api/parse/check-imported', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ urls })
    })
    const data = await resp.json().catch(() => ({}))
    const existing = new Set(resp.ok ? data.existing || [] : [])
    images.value = images.value.map((img) => ({
      ...img,
      imported: existing.has(img.src),
      checked: !existing.has(img.src)
    }))
  } catch {
    // 标记失败不阻断导入
  }
}

// 降级通道：本地无头浏览器解析（能过目标站质询，约 20-30 秒）
const parseByLocalBrowser = async (u) => {
  const resp = await fetch('/api/parse/browser', {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ url: u, screenshot: false, extractImages: true })
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) throw new Error(data.error || '本地解析失败')
  const list = Array.isArray(data.images) ? data.images : []
  return list.map((x) => x && (x.src || x.url)).filter((s) => typeof s === 'string' && s)
}

const runParse = async () => {
  const u = singleLineUrl.value
  if (!u) {
    message.warning('解析仅支持单个链接；多条直链可直接提交下载')
    return
  }
  parsing.value = true
  try {
    let links = []
    let cloudFailed = false
    try {
      const data = await cloudFetch('/api/parse', { method: 'POST', body: { url: u } })
      links = Array.isArray(data['链接']) ? data['链接'] : []
    } catch (error) {
      if (error instanceof CloudApiError && error.kind === 'auth') throw error
      cloudFailed = true
    }
    if (!links.length) cloudFailed = true
    if (cloudFailed) {
      message.warning('云端解析受限，改用本地浏览器解析（约需 20-30 秒）')
      links = await parseByLocalBrowser(u)
    }
    links = [...new Set(links)]
    if (!links.length) {
      message.warning('未解析到图片')
      return
    }
    sourceUrl.value = u
    images.value = links.map((src) => ({ src, checked: true, loadError: false, imported: false }))
    await markImported()
  } catch (error) {
    message.error(error.message)
  } finally {
    parsing.value = false
  }
}

const toggle = (i) => {
  if (busy.value) return
  images.value[i].checked = !images.value[i].checked
}

const selectAll = (checked) => {
  if (busy.value) return
  images.value = images.value.map((img) => ({ ...img, checked }))
}

const invertSelection = () => {
  if (busy.value) return
  images.value = images.value.map((img) => ({ ...img, checked: !img.checked }))
}

const stopCloudPoll = () => {
  if (cloudTimer) {
    clearInterval(cloudTimer)
    cloudTimer = null
  }
}

const stopImportPoll = () => {
  if (importTimer) {
    clearInterval(importTimer)
    importTimer = null
  }
}

const finishImport = (taskData) => {
  stopImportPoll()
  clearPending()
  resumeInfo.value = null
  const rows = taskData.results || []
  result.value = {
    succeeded: rows.filter((r) => r.status === 'success').map((r) => ({ url: r.link, id: r.imageId })),
    skipped: rows
      .filter((r) => r.status === 'skipped')
      .map((r) => ({ url: r.link, reason: r.error || '已存在相同图片' })),
    failed: rows
      .filter((r) => r.status === 'failed')
      .map((r) => ({ url: r.link, error: r.error || '导入失败' }))
  }
  importProgress.value = {
    done: taskData.progress?.processed || 0,
    total: taskData.progress?.total || importProgress.value.total
  }
  phase.value = 'done'
  if (result.value.succeeded.length) emit('imported')
}

const startImportPoll = () => {
  stopImportPoll()
  let fullProgressTicks = 0
  let reNudged = false
  importTimer = setInterval(async () => {
    if (!importTaskId) return
    try {
      const resp = await fetch(`/api/admin/import-batch/${importTaskId}`, { headers: authHeaders() })
      const data = await resp.json().catch(() => ({}))
      if (!resp.ok) {
        stopImportPoll()
        message.error(data.error || '查询任务进度失败')
        phase.value = 'idle'
        return
      }
      importProgress.value = {
        done: data.progress?.processed || 0,
        total: data.progress?.total || importProgress.value.total
      }
      if (['completed', 'failed', 'cancelled'].includes(data.status)) {
        finishImport(data)
        return
      }
      // 卡死兜底：进度已满但任务未终结 → 再踢一次 cloud-done；仍不终结则按完成展示
      const total = data.progress?.total || 0
      const processed = data.progress?.processed || 0
      if (total > 0 && processed >= total) {
        fullProgressTicks += 1
        if (fullProgressTicks === 4 && !reNudged) {
          reNudged = true
          fetch(`/api/parse/cloud-import/${importTaskId}/cloud-done`, {
            method: 'POST',
            headers: authHeaders()
          }).catch(() => {})
          return
        }
        if (fullProgressTicks >= 12) {
          message.warning('任务进度已满但状态未更新，按已完成展示；可在任务列表核对')
          finishImport(data)
        }
      } else {
        fullProgressTicks = 0
      }
    } catch {
      // 网络抖动继续轮询
    }
  }, 1500)
}

// 云端对已存储过的链接会把 results.r2_url 指向不存在的新对象名（去重后对象名不一致），
// 入库前用 /api/query 按来源地址换取真实 R2 链接（密钥仍在浏览器侧，不经过自有后端）
const resolvePairs = async () => {
  return Promise.all(
    pairs.map(async (p) => {
      if (!p.origin) return p
      try {
        const q = await cloudFetch(`/api/query?url=${encodeURIComponent(p.origin)}`, { timeout: 15000 })
        const stored = q.stored === true || q['已存储'] === true
        const link = String(q.r2_url || q['R2链接'] || '')
        if (stored && link && link !== p.r2) return { ...p, r2: link }
      } catch {
        // 解析失败沿用原链接
      }
      return p
    })
  )
}

// 本地持久化未完成任务：关弹窗/关页面后重开可从恢复条继续
const persistPending = () => {
  if (!importTaskId) return
  localStorage.setItem(
    PENDING_KEY,
    JSON.stringify({
      taskId: importTaskId,
      batchId,
      albumId: props.albumId,
      albumName: props.albumName,
      total: pairs.length || importProgress.value.total,
      ts: Date.now()
    })
  )
}

const clearPending = () => {
  localStorage.removeItem(PENDING_KEY)
}

const readPending = () => {
  try {
    const raw = localStorage.getItem(PENDING_KEY)
    if (!raw) return null
    const data = JSON.parse(raw)
    if (!data || !data.taskId) return null
    // 超过 7 天的恢复记录视为陈旧
    if (Date.now() - (Number(data.ts) || 0) > 7 * 24 * 3600 * 1000) {
      localStorage.removeItem(PENDING_KEY)
      return null
    }
    return data
  } catch {
    localStorage.removeItem(PENDING_KEY)
    return null
  }
}

// 登记服务端入库任务：解析真实 R2 链接后立即创建，携带批次 ID 时服务端等待云端完成
const registerImport = async (extra = {}) => {
  const resolved = await resolvePairs()
  // 优先级：父组件传入的原始页面地址 > 本地已解析的 sourceUrl > 批次兜底
  const pageUrl = (props.sourceUrl || '').trim() || sourceUrl.value
  if (pageUrl) sourceUrl.value = pageUrl
  const resp = await fetch('/api/parse/cloud-import', {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({
      url: pageUrl,
      linkUrl: (props.sourceUrl || '').trim(),
      imageUrls: resolved.map((p) => ({ url: p.r2, originUrl: p.origin, alt: '' })),
      albumId: props.albumId,
      isPublic: publicFlag.value,
      pageTitle: props.pageTitle || '',
      ...extra
    })
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new Error(data.error || `入库请求失败（HTTP ${resp.status}）`)
  }
  importTaskId = String(data.taskId || '')
  if (!importTaskId) {
    throw new Error('未返回入库任务标识')
  }
  pairs = resolved
  importProgress.value = { done: 0, total: Number(data.total) || resolved.length }
  persistPending()
}

// 浏览器通知服务端云端下载已结束，立即执行入库并转入进度视图
const nudgeCloudDone = async () => {
  phase.value = 'import'
  if (importTaskId) {
    try {
      const resp = await fetch(`/api/parse/cloud-import/${importTaskId}/cloud-done`, {
        method: 'POST',
        headers: authHeaders()
      })
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({}))
        throw new Error(data.error || '通知服务端入库失败')
      }
    } catch (error) {
      message.warning(error.message)
    }
  }
  startImportPoll()
}

// 恢复条：继续跟进上次未完成任务
const resumePending = async () => {
  const info = resumeInfo.value
  if (!info) return
  try {
    const resp = await fetch(`/api/admin/import-batch/${info.taskId}`, { headers: authHeaders() })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      clearPending()
      resumeInfo.value = null
      message.error(data.error || '恢复任务失败')
      return
    }
    if (['completed', 'failed', 'cancelled'].includes(data.status)) {
      if (data.status === 'failed' && data.type === 'cloud') {
        failedResume.value = {
          taskId: info.taskId,
          succeeded: data.progress?.succeeded || 0,
          failed: data.progress?.failed || 0
        }
        resumeInfo.value = null
        return
      }
      const succeeded = data.progress?.succeeded || 0
      message.info(
        data.status === 'completed' ? `上次云端导入已完成（成功 ${succeeded} 张）` : '上次云端导入已结束'
      )
      clearPending()
      resumeInfo.value = null
      return
    }
    importTaskId = String(info.taskId)
    batchId = String(data.meta?.cloudBatchId || info.batchId || '')
    importProgress.value = {
      done: data.progress?.processed || 0,
      total: data.progress?.total || info.total || 0
    }
    resumeInfo.value = null
    // 等待云端且浏览器有密钥：恢复云端轮询，完成时通知服务端入库
    if (data.status === 'waiting_cloud' && batchId && hasSecret()) {
      cloudStat.value = { total: info.total || 0, completed: 0, pending: info.total || 0, failed: 0 }
      cloudPollCount = 0
      cloudNetFails = 0
      cloudEmptyStatus = 0
      phase.value = 'cloud'
      startCloudPoll()
      return
    }
    phase.value = 'import'
    startImportPoll()
  } catch {
    message.error('恢复任务失败')
  }
}

const discardPending = () => {
  clearPending()
  resumeInfo.value = null
  message.info('已清除本地恢复记录（服务端任务可继续，可在任务列表查看进度）')
}

// 补录重试：对失败的云端任务立即复查一次并续窗；成功清恢复记录，未完则刷新计数
const retryRecheck = async (taskId) => {
  if (!taskId || retrying.value) return null
  retrying.value = true
  try {
    let resp
    let data
    // 409=补录一轮正在后台执行（调度轮询或上一次点击未返回），自动等待后重试
    for (let i = 0; i < 24; i += 1) {
      resp = await fetch(`/api/parse/cloud-import/${taskId}/retry-recheck`, {
        method: 'POST',
        headers: authHeaders()
      })
      data = await resp.json().catch(() => ({}))
      if (resp.status !== 409) break
      if (i === 0) message.info('补录正在后台执行，自动等待结果…')
      await new Promise((r) => setTimeout(r, 2500))
    }
    if (!resp.ok) throw new Error(data.error || '补录重试失败')
    const p = data.progress || {}
    if (data.status === 'completed') {
      message.success(`云端补录完成：共成功 ${p.succeeded || 0} 张`)
      clearPending()
      resumeInfo.value = null
      failedResume.value = null
    } else {
      message.warning(`补录一轮结束：成功 ${p.succeeded || 0} 张，仍有失败 ${p.failed || 0} 张`)
    }
    return data
  } catch (error) {
    message.error(error.message || '补录重试失败')
    return null
  } finally {
    retrying.value = false
  }
}

const retryFailedResume = async () => {
  const info = failedResume.value
  if (!info) return
  const data = await retryRecheck(info.taskId)
  if (data && data.status !== 'completed') {
    failedResume.value = {
      ...info,
      succeeded: data.progress?.succeeded || 0,
      failed: data.progress?.failed || 0
    }
  }
}

const dismissFailedResume = () => {
  failedResume.value = null
  message.info('已清除本地恢复记录')
}

// 结果视图的补录重试：完成后按最新任务状态刷新计数
const retryDoneTask = async () => {
  const data = await retryRecheck(importTaskId)
  if (!data) return
  try {
    const resp = await fetch(`/api/admin/import-batch/${importTaskId}`, { headers: authHeaders() })
    if (resp.ok) {
      const task = await resp.json().catch(() => ({}))
      finishImport(task)
    }
  } catch {
    // 拉取失败保留旧结果
  }
}

// 按云端批次 ID 直接入库：救回已下载但未入库的批次
const importByBatchId = async () => {
  if (!hasSecret()) {
    configOpen.value = true
    message.warning('请先配置云端密钥')
    return
  }
  const bid = batchIdInput.value.trim()
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(bid)) {
    message.warning('批次 ID 格式错误')
    return
  }
  if (!props.albumId) {
    message.warning('目标相册无效')
    return
  }
  batchImporting.value = true
  try {
    const st = await cloudFetch(`/api/status?batch_id=${encodeURIComponent(bid)}`, { timeout: 20000 })
    const tasks = Array.isArray(st.tasks) ? st.tasks : (Array.isArray(st.items) ? st.items : [])
    const usable = tasks.filter(
      (t) => t && (t.status === 'completed' || t.status === 'duplicate' || t.status === 'pending') && typeof t.r2_url === 'string' && t.r2_url
    )
    if (!usable.length) {
      message.warning(tasks.length ? '批次存在，但没有已下载且带 R2 地址的任务' : '批次不存在或云端尚未创建任务')
      return
    }
    if (!sourceUrl.value) sourceUrl.value = (props.sourceUrl || '').trim() || `${cloudBase()}/batch/${bid}`
    batchId = bid
    batchIdDisplay.value = bid
    pairs = usable.map((t) => ({ origin: String(t.original_url || ''), r2: t.r2_url }))
    const pendingCloud = usable.filter((t) => t.status === 'pending').length
    cloudStat.value = {
      total: usable.length,
      completed: usable.length - pendingCloud,
      pending: pendingCloud,
      failed: 0
    }
    cloudPollCount = 0
    cloudNetFails = 0
    cloudEmptyStatus = 0
    phase.value = 'import'
    importProgress.value = { done: 0, total: usable.length }
    await registerImport({ cloudBatchId: bid })
    if (pendingCloud === 0) {
      await nudgeCloudDone()
      return
    }
    phase.value = 'cloud'
    startCloudPoll()
  } catch (error) {
    message.error(error.message)
    phase.value = 'idle'
  } finally {
    batchImporting.value = false
  }
}

const startCloudPoll = () => {
  stopCloudPoll()
  const tick = async () => {
    cloudPollCount += 1
    if (cloudPollCount > MAX_STATUS_POLLS) {
      stopCloudPoll()
      message.warning(`云端处理超时，批次 ID ${batchIdDisplay.value || batchId}；可稍后用「按批次入库」恢复`)
      phase.value = 'idle'
      return
    }
    try {
      const data = await cloudFetch(`/api/status?batch_id=${encodeURIComponent(batchId)}`, {
        timeout: 20000
      })
      cloudNetFails = 0
      const statusEmpty = !Number(data.total) && !(Array.isArray(data.tasks) && data.tasks.length) && !(Array.isArray(data.items) && data.items.length)
      if (statusEmpty) {
        // 兜底：submit 返回待处理但批次无任务（云端去重/入队异常），连续 5 次为空则跳过轮询直接入库
        cloudEmptyStatus += 1
        if (cloudEmptyStatus >= 5 && phase.value === 'cloud') {
          stopCloudPoll()
          message.warning('云端批次为空，直接进入入库')
          await nudgeCloudDone()
          return
        }
      } else {
        cloudEmptyStatus = 0
      }
      cloudStat.value = {
        total: Number(data.total) || cloudStat.value.total,
        completed: Number(data.completed) || 0,
        pending: Number(data.pending) || 0,
        failed: Number(data.failed) || 0
      }
      const { total, completed, pending, failed } = cloudStat.value
      if (total > 0 && pending === 0 && completed + failed >= total) {
        stopCloudPoll()
        // 并发 tick 可能同时满足完成条件：phase 守卫保证只触发一次入库
        if (phase.value !== 'cloud') return
        await nudgeCloudDone()
      }
    } catch (error) {
      if (error.kind === 'auth') {
        stopCloudPoll()
        phase.value = 'idle'
        configOpen.value = true
        message.error(error.message)
        return
      }
      if (error.kind === 'api') {
        stopCloudPoll()
        phase.value = 'idle'
        message.error(error.message)
        return
      }
      cloudNetFails += 1
      if (cloudNetFails >= MAX_NETWORK_ERRORS) {
        stopCloudPoll()
        phase.value = 'idle'
        message.error(error.message)
      }
    }
  }
  tick()
  cloudTimer = setInterval(tick, 2000)
}

const submitCloud = async () => {
  if (!hasSecret()) {
    configOpen.value = true
    message.warning('请先配置云端密钥')
    return
  }
  const urls = images.value.length
    ? images.value.filter((img) => img.checked).map((img) => img.src)
    : directUrls.value
  if (!urls.length) {
    message.warning('请选择要提交的图片')
    return
  }
  if (!sourceUrl.value) sourceUrl.value = (props.sourceUrl || '').trim() || singleLineUrl.value || urls[0]
  submitting.value = true
  try {
    const data = await cloudFetch('/api/submit', { method: 'POST', body: { urls }, timeout: 300000 })
    const nextBatchId = String(data.batch_id || '')
    batchIdDisplay.value = nextBatchId
    // 新版 items（含 r2_url 预生成）；旧版 results
    const results = Array.isArray(data.items) && data.items.length
      ? data.items
      : Array.isArray(data.results)
        ? data.results
        : []
    const nextPairs = results
      .filter((r) => r && typeof r.r2_url === 'string' && r.r2_url)
      .map((r) => ({ origin: String(r.original_url || ''), r2: r.r2_url }))
    if (!nextBatchId) {
      throw new CloudApiError('api', '云端未返回任务标识')
    }
    if (!nextPairs.length) {
      // 新版提交时 items 可能尚无 r2_url（异步预生成）：允许空 pairs，后续轮询补齐
      if (!results.length) {
        throw new CloudApiError('api', '云端未返回任务列表')
      }
    }
    batchId = nextBatchId
    pairs = nextPairs
    // 新版：pending/duplicate 中 pending 需下载；旧版非 completed 视为待处理
    const pendingAtSubmit = results.filter((r) => {
      const st = String(r.status || '').toLowerCase()
      return st !== 'completed' && st !== 'duplicate' && st !== 'done'
    }).length
    const totalN = results.length || nextPairs.length
    cloudStat.value = {
      total: totalN,
      completed: Math.max(0, totalN - pendingAtSubmit),
      pending: pendingAtSubmit,
      failed: 0
    }
    cloudPollCount = 0
    cloudNetFails = 0
    cloudEmptyStatus = 0
    // 立即在服务端登记入库任务（携带批次 ID），关弹窗/关页面不丢，服务端等待云端完成
    await registerImport({ cloudBatchId: nextBatchId })
    if (pendingAtSubmit === 0) {
      // 全部命中云端去重（已存储）：云端不会生成批次任务，status 永远为空，直接通知入库
      await nudgeCloudDone()
      return
    }
    // 触发云端立即处理（失败忽略，云端 cron 兜底）
    cloudFetch('/api/process', { method: 'POST', timeout: 10000 }).catch(() => {})
    phase.value = 'cloud'
    startCloudPoll()
  } catch (error) {
    message.error(error.message)
  } finally {
    submitting.value = false
  }
}

const resetInput = () => {
  stopCloudPoll()
  stopImportPoll()
  batchId = ''
  batchIdDisplay.value = ''
  importTaskId = ''
  pairs = []
  result.value = null
  images.value = []
  input.value = ''
  sourceUrl.value = ''
  cloudStat.value = { total: 0, completed: 0, pending: 0, failed: 0 }
  importProgress.value = { done: 0, total: 0 }
  phase.value = 'idle'
}

const handleClose = () => {
  emit('close')
}

onBeforeUnmount(() => {
  stopCloudPoll()
  stopImportPoll()
})

// 挂载时检测上次未完成的云端导入，提供恢复入口（放在函数定义之后）
resumeInfo.value = readPending()
</script>

<style scoped>
.cw-root {
  display: block;
}

.cw-config {
  margin-bottom: 12px;
}

.cw-config-row {
  display: flex;
  gap: 10px;
}

.cw-config-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.cw-hint {
  font-size: 12px;
  color: var(--stb-text-3);
}

.cw-resume {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: #f6f8fb;
  border: 1px solid #e4e8f0;
  border-radius: 6px;
}

.cw-retry-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.cw-batch-row {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.cw-input-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.cw-input-actions {
  display: flex;
  justify-content: flex-end;
}

.cw-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.cw-selected {
  font-size: 13px;
  color: var(--stb-text-3);
}

.cw-public-label {
  font-size: 13px;
}

.cw-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
  margin-bottom: 12px;
}

.cw-cell {
  position: relative;
  aspect-ratio: 1;
  border: 2px solid transparent;
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  background: #f5f6f8;
}

.cw-cell.checked {
  border-color: #4c9aff;
}

.cw-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.cw-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  font-size: 12px;
  color: var(--stb-text-3);
  text-align: center;
}

.cw-imported {
  position: absolute;
  left: 0;
  top: 0;
  padding: 1px 6px;
  font-size: 11px;
  color: #fff;
  background: rgba(0, 0, 0, 0.55);
  border-radius: 6px 0 6px 0;
}

.cw-check {
  position: absolute;
  right: 4px;
  bottom: 4px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  background: rgba(0, 0, 0, 0.35);
}

.cw-cell.checked .cw-check {
  background: #4c9aff;
}

.cw-footer {
  display: flex;
  align-items: center;
  gap: 10px;
}

.cw-phase {
  padding: 8px 0;
}

.cw-phase-text {
  font-size: 13px;
  color: var(--stb-text-3);
  margin-top: 6px;
}

.cw-phase-actions {
  margin-top: 10px;
  display: flex;
  justify-content: flex-end;
}

.cw-result {
  margin-top: 4px;
}

.cw-result-summary {
  display: flex;
  gap: 16px;
  font-size: 14px;
  margin-bottom: 8px;
}

.cw-result-summary .ok {
  color: #52c41a;
}

.cw-result-summary .skip {
  color: #faad14;
}

.cw-result-summary .fail {
  color: #ff4d4f;
}

.cw-result-list {
  max-height: 180px;
  overflow-y: auto;
  margin-bottom: 8px;
}

.cw-result-item {
  display: flex;
  gap: 10px;
  font-size: 12px;
  padding: 3px 0;
}

.cw-result-item.fail .cw-reason {
  color: #ff4d4f;
}

.cw-result-item.skip .cw-reason {
  color: #faad14;
}

.cw-url {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--stb-text-3);
}
</style>
