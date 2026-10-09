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
        <a-button type="primary" :loading="collecting" @click="submitCollect">开始收集</a-button>
      </div>
      <div class="collect-hint">
        按页码逐页抓取条目链接入库（第 1 页用原地址，后续页拼 /page/N/，也可用含 {page} 的模板）；进度与结果在「日志 - 导入任务」查看
      </div>
    </a-card>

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
          placeholder="选择相册"
          show-search
          :filter-option="filterAlbumOption"
        >
          <a-select-option v-for="al in albums" :key="al._id" :value="al._id" :label="al.name">
            {{ al.name }}
            <span class="album-count">{{ al.imageCount || 0 }} 张</span>
          </a-select-option>
        </a-select>
        <a-button type="primary" :disabled="!targetAlbumId" @click="confirmImport">打开导入</a-button>
      </div>
      <div class="collect-hint">上次选择的相册会自动带入</div>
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
import AlbumWebImport from '@/components/AlbumWebImport.vue'
import qs from 'qs'

const entries = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const statusFilter = ref('')
const searchText = ref('')

const collect = reactive({ url: '', pageFrom: 1, pageTo: 1, selector: '' })
const collecting = ref(false)

const albumModalOpen = ref(false)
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
      selector: collect.selector.trim()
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

const confirmImport = () => {
  const entry = pendingEntry.value
  const album = albums.value.find((al) => al._id === targetAlbumId.value)
  if (!entry || !album) return
  localStorage.setItem('linkImportAlbumId', album._id)
  albumModalOpen.value = false
  webImport.albumId = album._id
  webImport.albumName = album.name
  webImport.initialUrl = entry.url
  webImport.open = true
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

onMounted(() => {
  fetchEntries()
  fetchAlbums()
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
