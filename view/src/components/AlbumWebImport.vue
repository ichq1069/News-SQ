<template>
  <a-modal
    :open="open"
    :title="`网页导入图片 · ${albumName || ''}`"
    :width="900"
    :footer="null"
    :mask-closable="!importing"
    :closable="!importing"
    destroy-on-close
    @cancel="handleClose"
  >
    <!-- 步骤 1：输入网页地址 -->
    <div class="wi-input-row">
      <a-input
        v-model:value="url"
        placeholder="输入网页地址，例如 https://example.com/photo-page"
        allow-clear
        :disabled="fetching || importing"
        @press-enter="fetchPage"
      />
      <a-button type="primary" :loading="fetching" :disabled="importing" @click="fetchPage">
        抓取图片
      </a-button>
    </div>
    <div v-if="pageInfo" class="wi-title-bar">
      <span class="wi-page-title">{{ pageInfo.title || '(无标题)' }}</span>
      <span class="wi-count">共 {{ images.length }} 张</span>
    </div>

    <!-- 步骤 2：选图 -->
    <template v-if="step === 'select' && pageInfo">
      <div class="wi-toolbar">
        <a-button size="small" @click="selectAll(true)">全选</a-button>
        <a-button size="small" @click="invertSelection">反选</a-button>
        <a-button size="small" @click="selectAll(false)">清空</a-button>
        <span class="wi-selected">已选 {{ selectedCount }} / {{ images.length }} 张</span>
        <a-switch
          v-model:checked="publicFlag"
          checked-children="公开"
          un-checked-children="私密"
          :disabled="importing"
        />
        <a-checkbox v-model:checked="showShot" :disabled="importing">页面截图</a-checkbox>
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
            <img :src="img.src" loading="lazy" alt="" @error="img.loadError = true" />
          </template>
          <div v-else class="wi-placeholder">预览失败<br />仍可导入</div>
          <span class="wi-dim">{{ img.width || '?' }}x{{ img.height || '?' }}</span>
          <span class="wi-check">
            <CheckOutlined v-if="img.checked" />
          </span>
        </div>
      </div>

      <div class="wi-footer">
        <template v-if="step === 'select'">
          <a-button type="primary" :loading="importing" :disabled="selectedCount === 0" @click="startImport">
            导入所选 {{ selectedCount }} 张到相册
          </a-button>
          <span v-if="importing" class="wi-progress">
            处理中 {{ progress.done }} / {{ progress.total }}
            <a-progress :percent="progressPercent" size="small" style="width: 160px" />
          </span>
        </template>
        <template v-else>
          <a-button @click="resetToInput">再导入一批</a-button>
          <a-button type="primary" @click="handleClose">完成</a-button>
        </template>
      </div>
    </template>

    <!-- 步骤 3：结果明细 -->
    <div v-if="step === 'done' && result" class="wi-result">
      <div class="wi-result-summary">
        <span class="ok">成功 {{ result.succeeded.length }}</span>
        <span class="skip">已存在跳过 {{ result.skipped.length }}</span>
        <span class="fail">失败 {{ result.failed.length }}</span>
      </div>
      <div v-if="result.failed.length" class="wi-result-list">
        <div v-for="(f, i) in result.failed" :key="i" class="wi-result-item fail">
          <span class="wi-url">{{ f.url }}</span>
          <span class="wi-reason">{{ f.error }}</span>
        </div>
      </div>
      <div v-if="result.skipped.length" class="wi-result-list">
        <div v-for="(s, i) in result.skipped" :key="i" class="wi-result-item skip">
          <span class="wi-url">{{ s.url }}</span>
          <span class="wi-reason">已存在相同图片</span>
        </div>
      </div>
    </div>
  </a-modal>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { message } from 'ant-design-vue'
import { CheckOutlined } from '@ant-design/icons-vue'
import { useUserStore } from '@/stores/user'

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
const fetching = ref(false)
const importing = ref(false)
const pageInfo = ref(null)
const images = ref([])
const step = ref('select')
const publicFlag = ref(true)
const showShot = ref(false)
const progress = ref({ done: 0, total: 0 })
const result = ref(null)

const selectedCount = computed(() => images.value.filter((i) => i.checked).length)
const progressPercent = computed(() =>
  progress.value.total ? Math.round((progress.value.done / progress.value.total) * 100) : 0
)

watch(() => props.open, (val) => {
  if (val) resetState()
})

const resetState = () => {
  url.value = props.initialUrl || ''
  fetching.value = false
  importing.value = false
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
    images.value = props.initialData.images.map((img) => ({ ...img, checked: true, loadError: false }))
    if (!images.value.length) {
      message.warning('该网页未提取到图片')
    }
    return
  }
  // 填了网页地址但没抓过：打开即自动抓取
  if (url.value) fetchPage()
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
    const resp = await fetch('/api/parse/browser', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
      },
      body: JSON.stringify({ url: u, screenshot: true, extractImages: true })
    })
    const data = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      message.error(data.error || '抓取失败')
      return
    }
    pageInfo.value = { title: data.title || '', screenshot: data.screenshot || '' }
    images.value = (data.images || []).map((img) => ({ ...img, checked: true, loadError: false }))
    if (!images.value.length) {
      message.warning('该网页未提取到图片')
    }
  } catch (e) {
    message.error(e.message || '抓取失败')
  } finally {
    fetching.value = false
  }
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

const startImport = async () => {
  const selected = images.value.filter(i => i.checked).map(i => ({ url: i.src, alt: i.alt || '' }))
  if (!selected.length || importing.value) return
  importing.value = true
  result.value = { succeeded: [], skipped: [], failed: [] }
  progress.value = { done: 0, total: selected.length }

  const BATCH = 5
  for (let i = 0; i < selected.length; i += BATCH) {
    const batch = selected.slice(i, i + BATCH)
    try {
      const resp = await fetch('/api/parse/store-urls', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
        },
        body: JSON.stringify({
          url: url.value.trim(),
          pageTitle: pageInfo.value?.title || '',
          imageUrls: batch,
          albumId: props.albumId,
          isPublic: publicFlag.value ? 'true' : 'false'
        })
      })
      const data = await resp.json().catch(() => ({}))
      if (!resp.ok) {
        result.value.failed.push(...batch.map((b) => ({ url: b.url, error: data.error || '请求失败' })))
        progress.value.done += batch.length
        break
      }
      result.value.succeeded.push(...(data.succeeded || []))
      result.value.skipped.push(...(data.skipped || []))
      result.value.failed.push(...(data.failed || []))
      progress.value.done += batch.length
      await nextTick()
    } catch (e) {
      result.value.failed.push(...batch.map((b) => ({ url: b.url, error: e.message || '网络错误' })))
      progress.value.done += batch.length
      break
    }
  }

  importing.value = false
  step.value = 'done'
  if (result.value.succeeded.length) emit('imported')
}

const resetToInput = () => {
  pageInfo.value = null
  images.value = []
  result.value = null
  step.value = 'select'
}

const handleClose = () => {
  if (importing.value) return
  emit('update:open', false)
}
</script>

<style scoped>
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
  color: #8b93a3;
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
  color: #8b93a3;
  margin-right: auto;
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
  color: #8b93a3;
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
  color: #8b93a3;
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
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
  padding: 3px 0;
  border-bottom: 1px dashed rgba(5, 0, 0, 0.06);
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
</style>
