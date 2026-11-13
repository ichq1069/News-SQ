<script setup>
import { ref, computed, watch } from 'vue'
import { message } from 'ant-design-vue'
import { CheckOutlined } from '@ant-design/icons-vue'
import { useUserStore } from '@/stores/user'
import { toOriginalImageUrl } from '@/stores/url'
import CloudWebImport from '@/components/CloudWebImport.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  albumId: { type: String, default: '' },
  albumName: { type: String, default: '' },
  initialUrl: { type: String, default: '' },
  initialData: { type: Object, default: null }
})
const emit = defineEmits(['update:open', 'imported'])

const userStore = useUserStore()

const url = ref('')
const mode = ref('local')
const fetching = ref(false)
const importing = ref(false)
const cloudBusy = ref(false)
const cloudPrefill = ref([])
const pageInfo = ref(null)
const images = ref([])
const step = ref('select')
const publicFlag = ref(false)
const showShot = ref(false)
const progress = ref({ done: 0, total: 0 })
const result = ref(null)
let taskId = ''
let pollTimer = null

const selectedCount = computed(() => images.value.filter((i) => i.checked).length)
const progressPercent = computed(() =>
  progress.value.total ? Math.round((progress.value.done / progress.value.total) * 100) : 0
)

const authHeaders = () => ({
  'Content-Type': 'application/json',
  Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
})

// 抓取后批量查询已导入来源 URL：命中的默认取消勾选并标角标
const markImported = async (list) => {
  const urls = list.map((img) => img.src).filter(Boolean)
  if (!urls.length) return list
  try {
    const resp = await fetch('/api/parse/check-imported', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ urls })
    })
    const data = await resp.json().catch(() => ({}))
    const existing = new Set(resp.ok ? (data.existing || []) : [])
    return list.map((img) => ({
      ...img,
      imported: existing.has(img.src),
      checked: !existing.has(img.src)
    }))
  } catch {
    return list
  }
}

const stopPoll = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

const aggregateResult = (taskData) => {
  const rows = (taskData.results || []).map((r, index) => ({ ...r, index }))
  result.value = {
    succeeded: rows.filter((r) => r.status === 'success').map((r) => ({ url: r.link, id: r.imageId })),
    skipped: rows.filter((r) => r.status === 'skipped').map((r) => ({
      url: r.link,
      index: r.index,
      id: r.imageId,
      thumb: r.existingThumb || '',
      name: r.existingName || '',
      reason: r.error || '已存在相同图片'
    })),
    ignored: rows.filter((r) => r.status === 'ignored').map((r) => ({ url: r.link, reason: r.error || '非图片内容，已忽略' })),
    failed: rows.filter((r) => r.status === 'failed').map((r) => ({ url: r.link, error: r.error || '导入失败' }))
  }
}

const finishTask = (taskData) => {
  stopPoll()
  importing.value = false
  progress.value = {
    done: taskData.progress?.processed || 0,
    total: taskData.progress?.total || progress.value.total
  }
  aggregateResult(taskData)
  step.value = 'done'
  if (result.value.succeeded.length) emit('imported')
}

const startPoll = () => {
  stopPoll()
  pollTimer = setInterval(async () => {
    if (!taskId) return
    try {
      const resp = await fetch(`/api/admin/import-batch/${taskId}`, { headers: authHeaders() })
      const data = await resp.json().catch(() => ({}))
      if (!resp.ok) {
        stopPoll()
        importing.value = false
        message.error(data.error || '查询任务进度失败')
        return
      }
      progress.value = {
        done: data.progress?.processed || 0,
        total: data.progress?.total || progress.value.total
      }
      if (['completed', 'failed', 'cancelled'].includes(data.status)) {
        finishTask(data)
      }
    } catch {
      // 网络抖动继续轮询
    }
  }, 1500)
}

watch(() => props.open, (val) => {
  if (val) resetState()
})

const resetState = () => {
  stopPoll()
  taskId = ''
  mode.value = 'local'
  url.value = props.initialUrl || ''
  fetching.value = false
  importing.value = false
  cloudBusy.value = false
  cloudPrefill.value = []
  pageInfo.value = null
  images.value = []
  step.value = 'select'
  result.value = null
  progress.value = { done: 0, total: 0 }
  showShot.value = false
  // 网页创建相册流程：标题抓取时已一并提取图片，直接复用，免二次抓取
  if (props.initialData && Array.isArray(props.initialData.images)) {
    pageInfo.value = {
      title: props.initialData.title || '',
      screenshot: props.initialData.screenshot || ''
    }
    const raw = props.initialData.images.map((img) => ({ ...img, checked: true, loadError: false }))
    markImported(raw).then((marked) => { images.value = marked })
    return
  }
  // 填了网页地址但没抓过：打开即自动抓取
  if (url.value) fetchPage()
}

const isGoogleShare = (raw) => {
  try {
    const u = new URL(raw)
    if (u.hostname === 'photos.app.goo.gl' || u.hostname === 'goo.gl') return true
    return u.hostname === 'photos.google.com' && u.pathname.startsWith('/share/')
  } catch {
    return false
  }
}

const fetchPage = async () => {
  const u = url.value.trim()
  if (!/^https?:\/\//i.test(u)) {
    message.warning('请输入以 http:// 或 https:// 开头的网页地址')
    return
  }
  fetching.value = true
  pageInfo.value = null
  images.value = []
  step.value = 'select'
  try {
    const google = isGoogleShare(u)
    const resp = await fetch(google ? '/api/parse/google-photos' : '/api/parse/browser', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify(google ? { url: u } : { url: u, screenshot: true, extractImages: true })
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      message.error(data.error || '抓取失败')
      return
    }
    pageInfo.value = { title: data.title || '', screenshot: google ? '' : (data.screenshot || '') }
    const raw = (data.images || []).map((img) => ({ ...img, checked: true, loadError: false }))
    images.value = raw
    images.value = await markImported(raw)
    if (!images.value.length) {
      message.warning('该网页未提取到图片')
    }
  } catch (e) {
    message.error(e.message || '抓取失败')
  } finally {
    fetching.value = false
  }
}

// 预览先用页面缩略图秒开，进入视口后换载原图；原图失败回退缩略图，不触发占位
const vFullsrc = {
  mounted(el, binding) {
    const { thumb, full } = binding.value || {}
    if (!full || !thumb || full === thumb) return
    el.dataset.srcState = 'thumb'
    const onError = (e) => {
      if (el.dataset.srcState !== 'full') return
      e.stopImmediatePropagation()
      el.dataset.srcState = 'thumb'
      el.src = thumb
    }
    // capture 阶段先于模板 @error：原图失败回退缩略图，不冒泡成 loadError 占位
    el.addEventListener('error', onError, true)
    const onLoad = () => {
      if (el.dataset.srcState !== 'full') return
      const { onLoaded } = binding.value || {}
      if (onLoaded) onLoaded(el.naturalWidth, el.naturalHeight)
    }
    el.addEventListener('load', onLoad)
    const io = new IntersectionObserver((entries) => {
      if (!entries.some((en) => en.isIntersecting)) return
      io.disconnect()
      el.dataset.srcState = 'full'
      el.src = full
    }, { rootMargin: '400px 0px' })
    io.observe(el)
    el.fullsrcCleanup = () => {
      io.disconnect()
      el.removeEventListener('error', onError, true)
      el.removeEventListener('load', onLoad)
    }
  },
  unmounted(el) {
    if (el.fullsrcCleanup) el.fullsrcCleanup()
  }
}

// 原图加载完成后把尺寸标注更新为真实像素
const onFullLoaded = (i, w, h) => {
  const item = images.value[i]
  if (!item || !w || !h) return
  item.width = w
  item.height = h
}

const toggle = (i) => {
  if (importing.value) return
  images.value[i].checked = !images.value[i].checked
}

const selectAll = (v) => {
  if (importing.value) return
  images.value.forEach((img) => { img.checked = v })
}

const invertSelection = () => {
  if (importing.value) return
  images.value.forEach((img) => { img.checked = !img.checked })
}

// 云端导入：勾选地址每行一条填入云端链接表单并切换模式
const sendToCloud = () => {
  const selected = images.value.filter((i) => i.checked && i.src).map((i) => i.src)
  if (!selected.length || importing.value || fetching.value) return
  cloudPrefill.value = selected
  mode.value = 'cloud'
  if (!(localStorage.getItem('stb_cloud_import_secret') || '').trim()) {
    message.warning('请先配置云端密钥')
  }
}

// 从云端切回本地时清空预填，避免手动再切云端时回填过期地址
watch(mode, (m) => {
  if (m === 'local') cloudPrefill.value = []
})

const startImport = async () => {
  const selected = images.value.filter(i => i.checked).map(i => ({ url: i.src, alt: i.alt || '' }))
  if (!selected.length || importing.value) return
  importing.value = true
  result.value = { succeeded: [], skipped: [], failed: [] }
  progress.value = { done: 0, total: selected.length }

  try {
    const resp = await fetch('/api/parse/web-import', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({
        url: url.value.trim(),
        pageTitle: pageInfo.value?.title || '',
        imageUrls: selected,
        albumId: props.albumId,
        isPublic: publicFlag.value ? 'true' : 'false'
      })
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      importing.value = false
      // 请求体超限（413 / body-parser 报文）给出可读中文提示，替换英文裸错误
      const rawError = String(data.error || '')
      const tooLarge = resp.status === 413 || rawError.toLowerCase().includes('entity too large')
      const errorMsg = tooLarge
        ? '图片列表过大，请减少单次导入数量'
        : (data.error || '提交失败')
      result.value.failed = selected.map((b) => ({ url: b.url, error: errorMsg }))
      step.value = 'done'
      return
    }
    taskId = data.taskId
    startPoll()
  } catch (e) {
    importing.value = false
    result.value.failed = selected.map((b) => ({ url: b.url, error: e.message || '网络错误' }))
    step.value = 'done'
  }
}

const retryFailed = async () => {
  if (!taskId || importing.value) return
  importing.value = true
  try {
    const resp = await fetch(`/api/parse/web-import/${taskId}/retry`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({})
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      importing.value = false
      message.error(data.error || '重试失败')
      return
    }
    if (!data.retried) {
      importing.value = false
      message.info(data.message || '没有可重试的失败条目')
      return
    }
    result.value = { succeeded: result.value?.succeeded || [], skipped: result.value?.skipped || [], ignored: result.value?.ignored || [], failed: [] }
    progress.value = { done: data.retried ? 0 : progress.value.done, total: data.retried }
    startPoll()
  } catch (e) {
    importing.value = false
    message.error(e.message || '网络错误')
  }
}

const forcingIndex = ref(-1)

const forceReimport = async (item) => {
  if (!taskId || importing.value || forcingIndex.value >= 0) return
  forcingIndex.value = item.index
  try {
    const resp = await fetch(`/api/parse/web-import/${taskId}/force/${item.index}`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({})
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      message.error(data.error || '强制重新下载失败')
      return
    }
    importing.value = true
    startPoll()
  } catch (e) {
    message.error(e.message || '网络错误')
  } finally {
    forcingIndex.value = -1
  }
}

const resetToInput = () => {
  stopPoll()
  taskId = ''
  pageInfo.value = null
  images.value = []
  result.value = null
  step.value = 'select'
  progress.value = { done: 0, total: 0 }
}

const handleClose = () => {
  // 导入中关闭 = 转入后台继续执行，任务进度可在日志页回看
  emit('update:open', false)
}
</script>

<template>
  <AModal
    :open="open"
    :title="`网页导入图片 · ${albumName || ''}`"
    :width="900"
    :footer="null"
    destroy-on-close
    @cancel="handleClose"
  >
    <div class="wi-mode-row">
      <ARadioGroup v-model:value="mode" size="small" :disabled="fetching || importing || cloudBusy">
        <ARadioButton value="local">本地模式</ARadioButton>
        <ARadioButton value="cloud">云端模式</ARadioButton>
      </ARadioGroup>
      <span class="wi-mode-hint">
        {{ mode === 'cloud' ? '云端解析并下载到云端存储，本地仅保存图片链接' : '本地浏览器抓取并转存到本站存储' }}
      </span>
    </div>

    <div v-show="mode === 'local'">
      <!-- 步骤 1：输入网页地址 -->
      <div class="wi-input-row">
        <AInput
          v-model:value="url"
          placeholder="输入网页地址，例如 https://example.com/photo-page"
          allow-clear
          :disabled="fetching || importing"
          @press-enter="fetchPage"
        />
        <AButton type="primary" :loading="fetching" :disabled="importing" @click="fetchPage">
          抓取图片
        </AButton>
      </div>
      <div v-if="pageInfo" class="wi-title-bar">
        <span class="wi-page-title">{{ pageInfo.title || '(无标题)' }}</span>
        <span class="wi-count">共 {{ images.length }} 张</span>
      </div>

      <!-- 步骤 2：选图 -->
      <template v-if="step === 'select' && pageInfo">
        <div class="wi-toolbar">
          <AButton size="small" @click="selectAll(true)">全选</AButton>
          <AButton size="small" @click="invertSelection">反选</AButton>
          <AButton size="small" @click="selectAll(false)">清空</AButton>
          <span class="wi-selected">已选 {{ selectedCount }} / {{ images.length }} 张</span>
          <span class="wi-public-label">公开到图片广场</span>
          <ASwitch
            v-model:checked="publicFlag"
            checked-children="开"
            un-checked-children="关"
            :disabled="importing"
          />
          <ACheckbox v-model:checked="showShot" :disabled="importing">页面截图</ACheckbox>
        </div>
        <div v-if="showShot && pageInfo.screenshot" class="wi-shot">
          <img :src="pageInfo.screenshot" alt="页面截图" />
        </div>
        <div class="wi-grid">
          <div
            v-for="(img, i) in images"
            :key="i"
            class="wi-cell"
            :class="{ checked: img.checked, importing }"
            @click="toggle(i)"
          >
            <template v-if="!img.loadError">
              <img
                v-fullsrc="{
                  thumb: img.src,
                  full: toOriginalImageUrl(img.src),
                  onLoaded: (w, h) => onFullLoaded(i, w, h)
                }"
                :src="img.src"
                loading="lazy"
                alt=""
                @error="img.loadError = true"
              />
            </template>
            <div v-else class="wi-placeholder">预览失败<br />仍可导入</div>
            <span class="wi-dim">{{ img.width || '?' }}x{{ img.height || '?' }}</span>
            <span v-if="img.imported" class="wi-imported">已导入</span>
            <span class="wi-check">
              <CheckOutlined v-if="img.checked" />
            </span>
          </div>
        </div>

        <div class="wi-footer">
          <template v-if="step === 'select'">
            <AButton type="primary" :loading="importing" :disabled="selectedCount === 0" @click="startImport">
              本地导入 {{ selectedCount }} 张
            </AButton>
            <AButton :disabled="selectedCount === 0 || importing || fetching" @click="sendToCloud">
              云端导入 {{ selectedCount }} 张
            </AButton>
            <span v-if="importing" class="wi-progress">
              处理中 {{ progress.done }} / {{ progress.total }}
              <AProgress :percent="progressPercent" size="small" style="width: 160px" />
              <AButton size="small" @click="handleClose">转入后台</AButton>
            </span>
          </template>
          <template v-else>
            <AButton @click="resetToInput">再导入一批</AButton>
            <AButton type="primary" @click="handleClose">完成</AButton>
          </template>
        </div>
      </template>

      <!-- 步骤 3：结果明细 -->
      <div v-if="step === 'done' && result" class="wi-result">
        <div class="wi-result-summary">
          <span class="ok">成功 {{ result.succeeded.length }}</span>
          <span class="skip">已存在跳过 {{ result.skipped.length }}</span>
          <span class="ignore">已忽略 {{ result.ignored?.length || 0 }}</span>
          <span class="fail">失败 {{ result.failed.length }}</span>
          <span v-if="importing" class="wi-progress">
            <ASpin size="small" /> 处理中
          </span>
          <AButton
            v-if="result.failed.length"
            size="small"
            type="primary"
            :loading="importing"
            style="margin-left: 12px"
            @click="retryFailed"
          >
            重试失败 {{ result.failed.length }} 张
          </AButton>
        </div>
        <div v-if="result.failed.length" class="wi-result-list">
          <div v-for="(f, i) in result.failed" :key="i" class="wi-result-item fail">
            <span class="wi-url">{{ f.url }}</span>
            <span class="wi-reason">{{ f.error }}</span>
          </div>
        </div>
        <div v-if="result.skipped.length" class="wi-result-list">
          <div v-for="(s, i) in result.skipped" :key="i" class="wi-result-item skip">
            <img v-if="s.thumb" :src="s.thumb" class="wi-existing-thumb" loading="lazy" referrerpolicy="no-referrer" alt="" />
            <span class="wi-url">
              {{ s.url }}
              <span v-if="s.name" class="wi-existing-name">· 已有：{{ s.name }}</span>
            </span>
            <span class="wi-reason">{{ s.reason || '已存在相同图片' }}</span>
            <a v-if="s.thumb" :href="s.thumb" target="_blank" rel="noopener noreferrer" class="wi-link">查看已有图片</a>
            <AButton
              size="small"
              :loading="forcingIndex === s.index"
              :disabled="importing"
              @click="forceReimport(s)"
            >
              判定不同，重新下载
            </AButton>
          </div>
        </div>
        <div v-if="result.ignored?.length" class="wi-result-list">
          <div v-for="(s, i) in result.ignored" :key="i" class="wi-result-item ignore">
            <span class="wi-url">{{ s.url }}</span>
            <span class="wi-reason">{{ s.reason }}</span>
          </div>
        </div>
      </div>
    </div>

    <CloudWebImport
      v-if="mode === 'cloud'"
      :album-id="albumId"
      :album-name="albumName"
      :prefill-urls="cloudPrefill"
      :page-title="pageInfo?.title || ''"
      :source-url="url || initialUrl || ''"
      @busy="cloudBusy = $event"
      @imported="emit('imported')"
      @close="handleClose"
    />
  </AModal>
</template>

<style scoped>
.wi-mode-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.wi-mode-hint {
  font-size: 12px;
  color: var(--stb-text-3);
}

.wi-input-row {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.wi-title-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.wi-page-title {
  font-weight: 600;
}

.wi-count {
  font-size: 12px;
  color: var(--stb-text-3);
}

.wi-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.wi-selected {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-right: auto;
}

.wi-public-label {
  font-size: 12px;
  color: var(--stb-text-3);
}

.wi-shot {
  margin-bottom: 10px;
}

.wi-shot img {
  max-width: 100%;
  max-height: 240px;
  border: 1px solid rgba(5, 0, 0, 0.08);
  border-radius: 6px;
  display: block;
}

.wi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 8px;
  max-height: 380px;
  overflow-y: auto;
  padding: 2px;
}

.wi-cell {
  position: relative;
  aspect-ratio: 1;
  border: 2px solid transparent;
  border-radius: 6px;
  overflow: hidden;
  background: #f4f6fa;
  cursor: pointer;
}

.wi-cell.importing {
  cursor: default;
}

.wi-cell.checked {
  border-color: #4c9aff;
}

.wi-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.wi-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  color: var(--stb-text-3);
  text-align: center;
}

.wi-dim {
  position: absolute;
  left: 4px;
  bottom: 4px;
  font-size: 10px;
  color: #fff;
  background: rgba(0, 0, 0, 0.55);
  padding: 1px 4px;
  border-radius: 3px;
}

.wi-check {
  position: absolute;
  right: 5px;
  top: 5px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.35);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
}

.wi-cell.checked .wi-check {
  background: #4c9aff;
}

.wi-imported {
  position: absolute;
  left: 4px;
  top: 4px;
  font-size: 10px;
  color: #fff;
  background: rgba(250, 173, 20, 0.9);
  padding: 1px 5px;
  border-radius: 3px;
}

.wi-footer {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 14px;
}

.wi-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--stb-text-3);
}

.wi-result-summary {
  display: flex;
  gap: 16px;
  font-size: 13px;
  margin-bottom: 8px;
}

.wi-result-summary .ok { color: #52c41a; }
.wi-result-summary .skip { color: #faad14; }
.wi-result-summary .fail { color: #ff4d4f; }

.wi-result-list {
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid rgba(5, 0, 0, 0.06);
  border-radius: 6px;
  padding: 6px 10px;
  margin-bottom: 8px;
}

.wi-result-item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px 10px;
  font-size: 12px;
  padding: 3px 0;
  border-bottom: 1px dashed rgba(5, 0, 0, 0.06);
}

.wi-existing-thumb {
  width: 40px;
  height: 40px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid rgba(5, 0, 0, 0.08);
  flex: none;
}

.wi-existing-name {
  color: var(--stb-text-3);
}

.wi-link {
  flex: none;
  font-size: 12px;
}

.wi-progress {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--stb-text-3);
}

.wi-result-item .wi-url {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wi-result-item.fail .wi-reason { color: #ff4d4f; flex: none; }
.wi-result-item.skip .wi-reason { color: #faad14; flex: none; }
.wi-result-item.ignore .wi-reason { color: var(--stb-text-3); flex: none; }
.wi-result-summary .ignore { color: var(--stb-text-3); }
</style>
