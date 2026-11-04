<template>
  <a-modal
    v-model:open="visible"
    title="批量导入链接"
    :width="680"
    :confirm-loading="submitting"
    @ok="submitImport"
    @cancel="close"
  >
    <a-form layout="vertical">
      <a-form-item label="任务名称">
        <a-input v-model:value="form.name" placeholder="可选，用于区分任务" />
      </a-form-item>
      <a-form-item label="链接列表（每行一个，最多 200 个）" required>
        <a-textarea
          v-model:value="form.links"
          :rows="10"
          placeholder="https://example.com/share/xxx"
          :show-count="true"
        />
      </a-form-item>
      <a-form-item v-if="form.links">
        <a-tag :color="linkCount > 200 ? 'red' : 'green'">
          {{ linkCount }} 个链接
        </a-tag>
        <span v-if="linkCount > 200" style="margin-left: 8px; color: #ff4d4f;">
          超过 200 个，将只导入前 200 个
        </span>
      </a-form-item>
    </a-form>

    <!-- 提交后显示进度 -->
    <div v-if="taskId" class="ibm-progress">
      <a-spin :spinning="polling">
        <a-progress
          :percent="progressPercent"
          :status="progressStatus"
          :stroke-color="{ '0%': '#1677ff', '100%': '#52c41a' }"
        />
        <div class="ibm-progress-detail">
          <span>已处理 {{ progress.processed || 0 }} / {{ progress.total || 0 }}</span>
          <span>成功 {{ progress.succeeded || 0 }}</span>
          <span>失败 {{ progress.failed || 0 }}</span>
        </div>
      </a-spin>
      <div v-if="taskStatus === 'completed'" class="ibm-result">
        <a-tag color="green">导入完成</a-tag>
        <span>成功 {{ progress.succeeded || 0 }} 张，失败 {{ progress.failed || 0 }} 张</span>
      </div>
      <div v-else-if="taskStatus === 'failed'" class="ibm-result">
        <a-tag color="orange">部分完成</a-tag>
      </div>
      <div v-else-if="taskStatus === 'cancelled'" class="ibm-result">
        <a-tag color="red">已取消</a-tag>
      </div>
      <div v-else class="ibm-result">
        <a-tag color="blue">导入中…</a-tag>
      </div>

      <div v-if="results.length > 0" class="ibm-results">
        <div class="ibm-results-title">明细</div>
        <div v-for="(r, i) in results" :key="i" class="ibm-result-row">
          <a-tag
            :color="r.status === 'success' ? 'green' : r.status === 'skipped' ? 'blue' : r.status === 'failed' ? 'red' : 'default'"
            size="small"
          >
            {{ statusLabel(r.status) }}
          </a-tag>
          <span class="ibm-result-link" :title="r.link">{{ truncateLink(r.link) }}</span>
          <span v-if="r.error" class="ibm-result-error">{{ r.error }}</span>
        </div>
      </div>
    </div>
  </a-modal>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { message } from 'ant-design-vue'
import axios from '@/stores/axios'

const props = defineProps({ open: Boolean })
const emit = defineEmits(['update:open', 'done'])

const visible = computed({
  get: () => props.open,
  set: (v) => emit('update:open', v)
})

const submitting = ref(false)
const polling = ref(false)
const form = ref({ name: '', links: '' })
const taskId = ref(null)
const taskStatus = ref('')
const progress = ref({ total: 0, processed: 0, succeeded: 0, failed: 0 })
const results = ref([])
let pollTimer = null

const linkCount = computed(() => {
  const links = (form.value.links || '').split('\n').map((s) => s.trim()).filter(Boolean)
  return links.length
})

const progressPercent = computed(() => {
  if (!progress.value.total) return 0
  return Math.round((progress.value.processed / progress.value.total) * 100)
})

const progressStatus = computed(() => {
  if (taskStatus.value === 'completed') return 'success'
  if (taskStatus.value === 'failed' || taskStatus.value === 'cancelled') return 'exception'
  return 'active'
})

const statusLabel = (s) => {
  const map = {
    pending: '待解析', parsing: '解析中', parsed: '已解析',
    storing: '转存中', success: '成功', failed: '失败', skipped: '已存在'
  }
  return map[s] || s
}

const truncateLink = (link) => {
  if (!link) return ''
  return link.length > 50 ? link.slice(0, 25) + '…' + link.slice(-20) : link
}

const close = () => {
  emit('update:open', false)
  stopPoll()
  taskId.value = null
  taskStatus.value = ''
  progress.value = { total: 0, processed: 0, succeeded: 0, failed: 0 }
  results.value = []
  submitting.value = false
}

const submitImport = async () => {
  const links = (form.value.links || '').split('\n').map((s) => s.trim()).filter(Boolean)
  if (links.length === 0) {
    message.error('请至少输入一个链接')
    return
  }
  const finalLinks = links.slice(0, 200)
  submitting.value = true
  try {
    const { data } = await axios.post('/api/admin/import-batch', {
      name: form.value.name || '导入任务',
      links: finalLinks
    })
    taskId.value = data.taskId
    taskStatus.value = data.status
    startPoll()
  } catch (e) {
    message.error(e.response?.data?.error || '提交失败')
    submitting.value = false
  }
}

const startPoll = () => {
  polling.value = true
  pollTimer = setInterval(async () => {
    if (!taskId.value) return
    try {
      const { data } = await axios.get(`/api/admin/import-batch/${taskId.value}`)
      taskStatus.value = data.status
      progress.value = data.progress
      results.value = data.results || []
      if (data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled') {
        stopPoll()
        polling.value = false
        submitting.value = false
        if (data.status === 'completed') {
          message.success(`导入完成，成功 ${data.progress.succeeded} 张`)
          emit('done')
        }
      }
    } catch {
      stopPoll()
      polling.value = false
    }
  }, 1500)
}

const stopPoll = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

watch(() => props.open, (val) => {
  if (!val) {
    stopPoll()
    taskId.value = null
    taskStatus.value = ''
    progress.value = { total: 0, processed: 0, succeeded: 0, failed: 0 }
    results.value = []
    submitting.value = false
    form.value = { name: '', links: '' }
  }
})
</script>

<style scoped>
.ibm-progress {
  margin-top: 16px;
  padding: 16px;
  background: var(--stb-surface-soft);
  border-radius: 8px;
}
.ibm-progress-detail {
  display: flex;
  justify-content: space-between;
  margin-top: 12px;
  font-size: 13px;
  color: var(--stb-text-3);
}
.ibm-result {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.ibm-results {
  margin-top: 12px;
  max-height: 200px;
  overflow-y: auto;
}
.ibm-results-title {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-bottom: 6px;
}
.ibm-result-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: 12px;
}
.ibm-result-link {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #1677ff;
}
.ibm-result-error {
  color: #ff4d4f;
}
</style>