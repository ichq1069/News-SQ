<template>
  <div class="links-container">
    <!-- 收集链接 -->
    <a-card class="collect-card" title="收集列表页链接">
      <div class="collect-form">
        <a-input
          v-model:value="collect.url"
          class="collect-url"
          placeholder="列表页地址，如 https://example.com/category/magazine/"
          allow-clear
        />
        <span class="collect-label">页码</span>
        <a-input-number v-model:value="collect.pageFrom" :min="1" :max="1000" class="page-input" />
        <span class="collect-sep">至</span>
        <a-input-number v-model:value="collect.pageTo" :min="1" :max="1000" class="page-input" />
        <a-input
          v-model:value="collect.selector"
          class="collect-selector"
          placeholder="CSS 选择器（可选，默认自动识别条目）"
          allow-clear
        />
        <a-checkbox v-model:checked="collect.earlyStop">无新增提前结束</a-checkbox>
        <a-button type="primary" :loading="collecting" @click="submitCollect">开始收集</a-button>
      </div>
      <div class="collect-hint">
        按页码逐页抓取条目链接入库（第 1 页用原地址，后续页拼 /page/N/，也可用含 {page} 的模板）；「无新增提前结束」适用于最新内容排第一页的站点，进度与结果在「日志 - 导入任务」查看
      </div>
    </a-card>

    <!-- 定时收集 -->
    <a-card class="collect-card" title="定时收集">
      <div class="collect-form">
        <a-input
          v-model:value="scheduleForm.url"
          class="collect-url"
          placeholder="列表页地址，如 https://example.com/category/magazine/"
          allow-clear
        />
        <span class="collect-label">页码</span>
        <a-input-number v-model:value="scheduleForm.pageFrom" :min="1" :max="1000" class="page-input" />
        <span class="collect-sep">至</span>
        <a-input-number v-model:value="scheduleForm.pageTo" :min="1" :max="1000" class="page-input" />
        <a-select v-model:value="scheduleForm.intervalMinutes" class="interval-select">
          <a-select-option :value="60">每小时</a-select-option>
          <a-select-option :value="180">每 3 小时</a-select-option>
          <a-select-option :value="360">每 6 小时</a-select-option>
          <a-select-option :value="720">每 12 小时</a-select-option>
          <a-select-option :value="1440">每天</a-select-option>
          <a-select-option :value="10080">每周</a-select-option>
        </a-select>
        <a-checkbox v-model:checked="scheduleForm.earlyStop">无新增提前结束</a-checkbox>
        <a-button type="primary" :loading="schedCreating" @click="createSchedule">添加计划</a-button>
      </div>
      <div class="collect-hint">
        适合会不定期更新、最新内容排第一页的站点：到点自动抓取指定页码，某页无新增即提前结束；首次建议先手动全量收集再添加计划
      </div>
      <div v-if="schedules.length" class="sched-list">
        <div v-for="s in schedules" :key="s._id" class="sched-row">
          <a-switch v-model:checked="s.enabled" size="small" @change="toggleSchedule(s)" />
          <span class="sched-url" :title="s.url">{{ s.url }}</span>
          <span class="sched-meta">
            第 {{ s.pageFrom }}-{{ s.pageTo }} 页 · {{ intervalLabel(s.intervalMinutes) }}{{ s.earlyStop ? ' · 无新增提前结束' : '' }}
          </span>
          <span class="sched-meta">上次 {{ s.lastRunAt ? formatDate(s.lastRunAt) : '未运行' }}</span>
          <a-button size="small" @click="openScheduleEdit(s)">查看/编辑</a-button>
          <a-button size="small" @click="runSchedule(s)">立即运行</a-button>
          <a-button size="small" danger @click="removeSchedule(s)">删除</a-button>
        </div>
      </div>
    </a-card>

    <!-- 编辑/查看定时计划 -->
    <a-modal
      v-model:open="schedEditOpen"
      title="定时收集计划"
      :confirm-loading="schedSaving"
      ok-text="保存"
      cancel-text="取消"
      @ok="saveSchedule"
    >
      <a-form layout="vertical">
        <a-form-item label="列表页地址">
          <a-input v-model:value="schedEdit.url" placeholder="https://example.com/category/magazine/" allow-clear />
        </a-form-item>
        <div class="edit-inline">
          <a-form-item label="起始页" class="edit-inline-item">
            <a-input-number v-model:value="schedEdit.pageFrom" :min="1" :max="1000" class="page-input" />
          </a-form-item>
          <a-form-item label="结束页" class="edit-inline-item">
            <a-input-number v-model:value="schedEdit.pageTo" :min="1" :max="1000" class="page-input" />
          </a-form-item>
          <a-form-item label="执行间隔" class="edit-inline-item">
            <a-select v-model:value="schedEdit.intervalMinutes" class="interval-select">
              <a-select-option :value="60">每小时</a-select-option>
              <a-select-option :value="180">每 3 小时</a-select-option>
              <a-select-option :value="360">每 6 小时</a-select-option>
              <a-select-option :value="720">每 12 小时</a-select-option>
              <a-select-option :value="1440">每天</a-select-option>
              <a-select-option :value="10080">每周</a-select-option>
            </a-select>
          </a-form-item>
        </div>
        <a-form-item label="页码模板（可选，需含 {page} 占位符）">
          <a-input v-model:value="schedEdit.pageUrlPattern" placeholder="如 https://example.com/category/magazine/page/{page}/" allow-clear />
        </a-form-item>
        <a-form-item label="CSS 选择器（可选，默认自动识别条目）">
          <a-input v-model:value="schedEdit.selector" placeholder="如 article .entry-title a" allow-clear />
        </a-form-item>
        <div class="edit-inline">
          <a-form-item label="无新增提前结束" class="edit-inline-item">
            <a-switch v-model:checked="schedEdit.earlyStop" />
          </a-form-item>
          <a-form-item label="启用计划" class="edit-inline-item">
            <a-switch v-model:checked="schedEdit.enabled" />
          </a-form-item>
        </div>
        <div class="sched-detail">
          <div>上次运行：{{ schedEdit.lastRunAt ? formatDate(schedEdit.lastRunAt) : '未运行' }}</div>
          <div v-if="schedLastTask">
            上次任务：{{ taskStatusLabel(schedLastTask.status) }} · {{ schedLastTask.progress?.processed || 0 }}/{{ schedLastTask.progress?.total || 0 }} 页
            · {{ schedLastTask.updatedAt ? formatDate(schedLastTask.updatedAt) : '-' }}
          </div>
          <div>创建时间：{{ schedEdit.createdAt ? formatDate(schedEdit.createdAt) : '-' }}</div>
        </div>
      </a-form>
    </a-modal>

    <!-- 链接列表 -->
    <div class="toolbar">
      <a-select v-model:value="statusFilter" class="status-select" @change="handleFilterChange">
        <a-select-option value="">全部状态</a-select-option>
        <a-select-option value="unimported">未导入</a-select-option>
        <a-select-option value="imported">已导入</a-select-option>
      </a-select>
      <a-input
        v-model:value="searchText"
        class="search-input"
        placeholder="搜索标题或链接"
        allow-clear
        @press-enter="handleSearch"
      />
      <a-button @click="handleSearch">搜索</a-button>
      <a-button @click="refresh">刷新</a-button>
      <span class="total-text">共 {{ total }} 条</span>
    </div>

    <a-spin :spinning="loading">
      <el-table :data="entries" fit :scroll="{ x: true }">
        <el-table-column prop="title" label="标题" min-width="220" show-overflow-tooltip />
        <el-table-column label="链接" min-width="280" show-overflow-tooltip>
          <template #default="{ row }">
            <a :href="row.url" target="_blank" rel="noopener">{{ row.url }}</a>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <a-tag :color="row.status === 'imported' ? 'green' : 'default'">
              {{ row.status === 'imported' ? '已导入' : '未导入' }}
            </a-tag>
          </template>
        </el-table-column>
        <el-table-column label="导入时间" width="170">
          <template #default="{ row }">{{ row.importedAt ? formatDate(row.importedAt) : '-' }}</template>
        </el-table-column>
        <el-table-column label="收集时间" width="170">
          <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <a-button type="link" size="small" @click="openImport(row)">导入</a-button>
            <a-button type="link" size="small" danger @click="removeEntry(row)">删除</a-button>
          </template>
        </el-table-column>
      </el-table>
    </a-spin>
    <a-pagination
      v-model:current="page"
      :page-size="pageSize"
      :total="total"
      show-size-changer
      :show-total="(t) => `共 ${t} 条`"
      @change="fetchEntries"
    />

    <!-- 选择目标相册 -->
    <a-modal
      v-model:open="albumModalOpen"
      title="选择目标相册"
      :footer="null"
      width="420px"
      @confirm="albumModalOpen = false"
    >
      <div class="album-pick">
        <a-select
          v-model:value="targetAlbumId"
          class="album-select"
          placeholder="不选则按条目标题自动创建私密相册"
          allow-clear
          show-search
          :filter-option="filterAlbumOption"
        >
          <a-select-option v-for="al in albums" :key="al._id" :value="al._id" :label="al.name">
            {{ al.name }}
            <span class="album-count">{{ al.imageCount || 0 }} 张</span>
          </a-select-option>
        </a-select>
        <a-button type="primary" :loading="albumConfirming" @click="confirmImport">
          {{ targetAlbumId ? '打开导入' : '自动创建并导入' }}
        </a-button>
      </div>
      <div class="collect-hint">上次选择的相册会自动带入；不选相册时将以条目标题新建私密相册</div>
    </a-modal>

    <!-- 网页导入弹窗（复用现有组件） -->
    <AlbumWebImport
      v-model:open="webImport.open"
      :album-id="webImport.albumId"
      :album-name="webImport.albumName"
      :initial-url="webImport.initialUrl"
      @imported="handleImported"
    />
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { message, Modal } from 'ant-design-vue'
import axios from '@/stores/axios'
import { formatDate } from '@/stores/formatDate'
import { useUserStore } from '@/stores/user'
import AlbumWebImport from '@/components/AlbumWebImport.vue'
import qs from 'qs'

const userStore = useUserStore()

const entries = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const statusFilter = ref('')
const searchText = ref('')

const collect = reactive({ url: '', pageFrom: 1, pageTo: 1, selector: '', earlyStop: true })
const collecting = ref(false)

const scheduleForm = reactive({ url: '', pageFrom: 1, pageTo: 1, intervalMinutes: 1440, earlyStop: true })
const schedules = ref([])
const schedCreating = ref(false)

const albumModalOpen = ref(false)
const albumConfirming = ref(false)
const albums = ref([])
const targetAlbumId = ref(undefined)
const pendingEntry = ref(null)
const webImport = reactive({ open: false, albumId: '', albumName: '', initialUrl: '' })

const fetchEntries = async () => {
  loading.value = true
  try {
    const { data } = await axios.get('/api/admin/link-entries', {
      params: {
        page: page.value,
        limit: pageSize.value,
        status: statusFilter.value,
        q: searchText.value.trim()
      }
    })
    entries.value = data.entries
    total.value = data.total
  } catch ({ response }) {
    message.error(response?.data?.error || '加载链接库失败')
  } finally {
    loading.value = false
  }
}

const refresh = () => fetchEntries()

const handleFilterChange = () => {
  page.value = 1
  fetchEntries()
}

const handleSearch = () => {
  page.value = 1
  fetchEntries()
}

const submitCollect = async () => {
  const url = collect.url.trim()
  if (!url) {
    message.warning('请输入列表页地址')
    return
  }
  if (collect.pageTo < collect.pageFrom) {
    message.warning('结束页不能小于起始页')
    return
  }
  collecting.value = true
  try {
    const { data } = await axios.post('/api/parse/collect-links', {
      url,
      pageFrom: collect.pageFrom,
      pageTo: collect.pageTo,
      selector: collect.selector.trim(),
      earlyStop: collect.earlyStop
    })
    if (data.taskId) {
      message.success(`收集任务已创建，共 ${data.total} 页，进度可在「日志 - 导入任务」查看`)
    }
  } catch ({ response }) {
    message.error(response?.data?.error || '提交失败')
  } finally {
    collecting.value = false
  }
}

const fetchAlbums = async () => {
  try {
    const { data } = await axios.post('/api/auth/albums/my', qs.stringify({}))
    albums.value = data.albums || []
  } catch ({ response }) {
    message.error(response?.data?.error || '加载相册失败')
  }
}

const filterAlbumOption = (input, option) => {
  return String(option?.label || '').toLowerCase().includes(input.toLowerCase())
}

const openImport = (row) => {
  pendingEntry.value = row
  if (!albums.value.length) fetchAlbums()
  const saved = localStorage.getItem('linkImportAlbumId')
  const exists = albums.value.some((al) => al._id === saved)
  targetAlbumId.value = exists ? saved : undefined
  albumModalOpen.value = true
}

const confirmImport = async () => {
  const entry = pendingEntry.value
  if (!entry) return
  albumConfirming.value = true
  try {
    let albumId = targetAlbumId.value
    let albumName = ''
    if (albumId) {
      const album = albums.value.find((al) => al._id === albumId)
      albumName = album?.name || ''
      localStorage.setItem('linkImportAlbumId', albumId)
    } else {
      // 未选相册：按条目标题自动创建私密相册
      const title = (entry.title || '').trim().slice(0, 60)
      const fallback = `链接导入 ${new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '')}`
      const { data } = await axios.post('/api/admin/albums/new', {
        userId: userStore.user?._id,
        name: title || fallback,
        permission: 'private'
      })
      albumId = data?.album?._id
      albumName = data?.album?.name || (title || fallback)
      if (!albumId) {
        message.error(data?.error || '自动创建相册失败')
        return
      }
      message.success(`已自动创建私密相册「${albumName}」`)
    }
    albumModalOpen.value = false
    webImport.albumId = albumId
    webImport.albumName = albumName
    webImport.initialUrl = entry.url
    webImport.open = true
  } catch ({ response }) {
    message.error(response?.data?.error || '自动创建相册失败')
  } finally {
    albumConfirming.value = false
  }
}

const handleImported = async () => {
  message.success('导入完成，条目已标记为已导入')
  await fetchEntries()
}

const removeEntry = (row) => {
  Modal.confirm({
    title: '删除链接库条目',
    content: `将删除「${row.title || row.url}」，已导入的图片保留，确认删除？`,
    okText: '删除',
    okType: 'danger',
    cancelText: '取消',
    async onOk() {
      try {
        await axios.delete(`/api/admin/link-entries/${row._id}`)
        message.success('已删除')
        await fetchEntries()
      } catch ({ response }) {
        message.error(response?.data?.error || '删除失败')
      }
    }
  })
}

const fetchSchedules = async () => {
  try {
    const { data } = await axios.get('/api/admin/link-schedules')
    schedules.value = data.schedules || []
  } catch ({ response }) {
    message.error(response?.data?.error || '加载定时计划失败')
  }
}

const intervalLabel = (m) => {
  if (m % 10080 === 0) return `每 ${m / 10080} 周`
  if (m % 1440 === 0) return `每 ${m / 1440} 天`
  if (m % 60 === 0) return `每 ${m / 60} 小时`
  return `每 ${m} 分钟`
}

const createSchedule = async () => {
  const url = scheduleForm.url.trim()
  if (!url) {
    message.warning('请输入列表页地址')
    return
  }
  if (scheduleForm.pageTo < scheduleForm.pageFrom) {
    message.warning('结束页不能小于起始页')
    return
  }
  schedCreating.value = true
  try {
    await axios.post('/api/admin/link-schedules', {
      url,
      pageFrom: scheduleForm.pageFrom,
      pageTo: scheduleForm.pageTo,
      intervalMinutes: scheduleForm.intervalMinutes,
      earlyStop: scheduleForm.earlyStop
    })
    message.success('定时收集计划已添加')
    scheduleForm.url = ''
    await fetchSchedules()
  } catch ({ response }) {
    message.error(response?.data?.error || '添加计划失败')
  } finally {
    schedCreating.value = false
  }
}

const toggleSchedule = async (s) => {
  try {
    await axios.patch(`/api/admin/link-schedules/${s._id}`, { enabled: s.enabled })
    message.success(s.enabled ? '计划已启用' : '计划已暂停')
  } catch ({ response }) {
    s.enabled = !s.enabled
    message.error(response?.data?.error || '操作失败')
  }
}

const runSchedule = async (s) => {
  try {
    const { data } = await axios.post(`/api/admin/link-schedules/${s._id}/run`)
    if (data?.taskId) {
      message.success('已启动收集，进度在「日志 - 导入任务」查看')
      await fetchSchedules()
    }
  } catch ({ response }) {
    message.error(response?.data?.error || '启动失败')
  }
}

const removeSchedule = (s) => {
  Modal.confirm({
    title: '删除定时计划',
    content: `将删除「${s.url}」的定时收集计划，已收集的链接保留，确认删除？`,
    okText: '删除',
    okType: 'danger',
    cancelText: '取消',
    async onOk() {
      try {
        await axios.delete(`/api/admin/link-schedules/${s._id}`)
        message.success('已删除')
        await fetchSchedules()
      } catch ({ response }) {
        message.error(response?.data?.error || '删除失败')
      }
    }
  })
}

const schedEditOpen = ref(false)
const schedSaving = ref(false)
const schedLastTask = ref(null)
const schedEdit = reactive({
  _id: '',
  url: '',
  pageFrom: 1,
  pageTo: 1,
  pageUrlPattern: '',
  selector: '',
  intervalMinutes: 1440,
  earlyStop: true,
  enabled: true,
  lastRunAt: null,
  createdAt: null
})

const taskStatusLabel = (status) =>
  ({ pending: '等待中', running: '运行中', completed: '已完成', failed: '失败', cancelled: '已取消' }[status] || status || '-')

const openScheduleEdit = async (s) => {
  Object.assign(schedEdit, {
    _id: s._id,
    url: s.url,
    pageFrom: s.pageFrom,
    pageTo: s.pageTo,
    pageUrlPattern: s.pageUrlPattern || '',
    selector: s.selector || '',
    intervalMinutes: s.intervalMinutes,
    earlyStop: s.earlyStop !== false,
    enabled: s.enabled !== false,
    lastRunAt: s.lastRunAt || null,
    createdAt: s.createdAt || null
  })
  schedLastTask.value = null
  schedEditOpen.value = true
  if (s.lastTaskId) {
    try {
      const { data } = await axios.get(`/api/admin/import-batch/${s.lastTaskId}`)
      schedLastTask.value = data
    } catch { /* 上次任务可能已软删，忽略 */ }
  }
}

const saveSchedule = async () => {
  const url = schedEdit.url.trim()
  if (!url) {
    message.warning('请输入列表页地址')
    return
  }
  if (schedEdit.pageTo < schedEdit.pageFrom) {
    message.warning('结束页不能小于起始页')
    return
  }
  schedSaving.value = true
  try {
    await axios.patch(`/api/admin/link-schedules/${schedEdit._id}`, {
      url,
      pageFrom: schedEdit.pageFrom,
      pageTo: schedEdit.pageTo,
      pageUrlPattern: schedEdit.pageUrlPattern.trim(),
      selector: schedEdit.selector.trim(),
      intervalMinutes: schedEdit.intervalMinutes,
      earlyStop: schedEdit.earlyStop,
      enabled: schedEdit.enabled
    })
    message.success('计划已保存')
    schedEditOpen.value = false
    await fetchSchedules()
  } catch ({ response }) {
    message.error(response?.data?.error || '保存失败')
  } finally {
    schedSaving.value = false
  }
}

onMounted(() => {
  fetchEntries()
  fetchAlbums()
  fetchSchedules()
})
</script>

<style scoped>
.links-container {
  padding: 4px 0 24px;
}

.collect-card {
  margin-bottom: 16px;
}

.collect-form {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.collect-url {
  width: 380px;
}

.collect-label {
  color: rgba(255, 255, 255, 0.65);
  font-size: 13px;
}

.page-input {
  width: 90px;
}

.interval-select {
  width: 120px;
}

.sched-list {
  margin-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  padding-top: 8px;
}

.sched-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  font-size: 13px;
  flex-wrap: wrap;
}

.sched-url {
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba(255, 255, 255, 0.85);
}

.sched-meta {
  color: rgba(255, 255, 255, 0.45);
}

.edit-inline {
  display: flex;
  gap: 12px;
}

.edit-inline-item {
  flex: 1;
}

.sched-detail {
  margin-top: 8px;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.04);
  border-radius: 6px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.65);
  line-height: 22px;
}

.collect-sep {
  color: rgba(255, 255, 255, 0.45);
}

.collect-selector {
  width: 240px;
}

.collect-hint {
  margin-top: 10px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.45);
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.status-select {
  width: 120px;
}

.search-input {
  width: 220px;
}

.total-text {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.45);
}

.album-pick {
  display: flex;
  gap: 8px;
}

.album-select {
  flex: 1;
}

.album-count {
  margin-left: 8px;
  font-size: 12px;
  opacity: 0.55;
}

:deep(.el-table) {
  margin-bottom: 12px;
}

.links-container a {
  color: #1677ff;
  text-decoration: none;
}
</style>
