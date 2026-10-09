<template>
  <div class="logs-container">
    <a-tabs v-model:activeKey="activeTab" @change="handleTabChange">
      <a-tab-pane key="logs" tab="上传日志">
        <!-- 搜索和过滤 -->
        <div class="search-bar">
          <a-form layout="inline">
            <a-form-item label="日期范围" class="range-picker">
              <a-range-picker v-model:value="dateRange" :locale="locale" />
            </a-form-item>
            <a-form-item label="用户名">
              <a-input v-model:value="username" placeholder="请输入用户名" />
            </a-form-item>
            <a-form-item label="IP地址">
              <a-input v-model:value="ip" placeholder="请输入IP地址" />
            </a-form-item>
            <a-form-item class="search-button">
              <a-button type="primary" :disabled="!dateRange.length && !username && !ip" @click="handleSearch">搜索</a-button>
              <a-button style="margin-left: 8px" :disabled="!dateRange.length" @click="handleReset">重置</a-button>
              <a-button type="primary" danger style="margin-left: 8px" @click="handleClearAll">清空日志</a-button>
            </a-form-item>
          </a-form>
        </div>
        <a-spin :spinning="loading">
          <el-table :data="logs" :scrollbar-always-on="true" fit :scroll="{ x: true }">
            <el-table-column label="用户名" fixed>
              <template #default="{ row }">
                {{ row?.user?.username || '游客' }}
              </template>
            </el-table-column>
            <el-table-column prop="ip" label="IP地址" />
            <el-table-column prop="createdAt" label="上传时间">
              <template #default="{ row }">
                {{ formatDate(row.createdAt) }}
              </template>
            </el-table-column>
            <el-table-column prop="originalName" label="文件名" />
            <el-table-column label="文件大小">
              <template #default="{ row }">
                {{ formatFileSize(row.size) }}
              </template>
            </el-table-column>
            <el-table-column label="图片尺寸">
              <template #default="{ row }">
                {{ row.width }}x{{ row.height }}
              </template>
            </el-table-column>
            <el-table-column prop="format" label="图片格式" />
            <el-table-column label="操作" fixed="right">
              <template #default="{ row }">
                <a-button type="link" danger @click="handleDelete(row._id)">删除</a-button>
              </template>
            </el-table-column>
          </el-table>
        </a-spin>
        <a-pagination v-model:current="current" v-model:page-size="pageSize" :total="total" show-size-changer @change="fetchLogs" />
      </a-tab-pane>

      <a-tab-pane key="tasks" tab="导入任务">
        <div class="task-toolbar">
          <a-radio-group v-model:value="taskType" button-style="solid" size="small" @change="handleTaskFilter">
            <a-radio-button value="">全部</a-radio-button>
            <a-radio-button value="web">网页导入</a-radio-button>
            <a-radio-button value="link">链接导入</a-radio-button>
            <a-radio-button value="collect">链接收集</a-radio-button>
          </a-radio-group>
          <a-button size="small" @click="fetchTasks()">刷新</a-button>
        </div>
        <a-spin :spinning="tasksLoading">
          <el-table :data="tasks" fit>
            <el-table-column prop="name" label="任务名称" min-width="220" show-overflow-tooltip />
            <el-table-column label="类型" width="90">
              <template #default="{ row }">{{ taskTypeLabel(row.type) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <a-tag :color="taskStatusColor(row.status)">{{ taskStatusLabel(row.status) }}</a-tag>
              </template>
            </el-table-column>
            <el-table-column label="进度" width="180">
              <template #default="{ row }">
                <span class="task-progress-text">{{ row.progress?.processed || 0 }} / {{ row.progress?.total || 0 }}</span>
                <a-progress
                  :percent="row.progress?.total ? Math.round(((row.progress.processed || 0) / row.progress.total) * 100) : 0"
                  size="small"
                  :status="row.status === 'failed' ? 'exception' : undefined"
                />
              </template>
            </el-table-column>
            <el-table-column label="创建时间" width="170">
              <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ row.updatedAt ? formatDate(row.updatedAt) : '-' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="160" fixed="right">
              <template #default="{ row }">
                <a-button type="link" size="small" @click="openTaskDetail(row._id)">查看进度</a-button>
                <a-button
                  v-if="['pending', 'running'].includes(row.status)"
                  type="link"
                  size="small"
                  danger
                  @click="cancelTask(row._id)"
                >取消</a-button>
              </template>
            </el-table-column>
          </el-table>
        </a-spin>
        <a-pagination
          v-model:current="taskPage"
          :page-size="taskPageSize"
          :total="taskTotal"
          show-size-changer
          @change="fetchTasks"
        />
      </a-tab-pane>
    </a-tabs>

    <!-- 任务详情：进度与逐项日志 -->
    <a-modal v-model:open="detailOpen" title="任务进度与日志" :footer="null" width="760" @cancel="closeTaskDetail">
      <template v-if="detailTask">
        <div class="detail-head">
          <span class="detail-name">{{ detailTask.name }}</span>
          <a-tag :color="taskStatusColor(detailTask.status)">{{ taskStatusLabel(detailTask.status) }}</a-tag>
          <span v-if="detailTask.type === 'web' && detailTask.meta?.sourceUrl" class="detail-source">
            来源：{{ detailTask.meta.sourceUrl }}
          </span>
          <span v-if="detailTask.type === 'collect' && detailTask.meta?.listUrl" class="detail-source">
            列表页：{{ detailTask.meta.listUrl }}
            <template v-if="detailTask.meta?.added != null">
              · 新增 {{ detailTask.meta.added }} 条
            </template>
            <template v-if="detailTask.meta?.stoppedEarly">
              · 无新增提前结束
            </template>
          </span>
        </div>
        <a-progress
          :percent="detailTask.progress?.total
            ? Math.round(((detailTask.progress.processed || 0) / detailTask.progress.total) * 100)
            : 0"
          :status="detailTask.status === 'failed' ? 'exception' : undefined"
        />
        <div class="detail-counts">
          已处理 {{ detailTask.progress?.processed || 0 }} / {{ detailTask.progress?.total || 0 }}
          · 成功 {{ detailTask.progress?.succeeded || 0 }}
          · 失败 {{ detailTask.progress?.failed || 0 }}
        </div>
        <div v-if="detailTask.meta?.error" class="detail-error">{{ detailTask.meta.error }}</div>
        <div class="detail-list">
          <div
            v-for="(r, i) in detailTask.results || []"
            :key="i"
            class="detail-item"
            :class="r.status"
          >
            <span class="detail-url" :title="r.link">{{ r.link }}</span>
            <span class="detail-alt">{{ r.alt || '' }}</span>
            <a-tag :color="resultStatusColor(r.status)">{{ resultStatusLabel(r.status) }}</a-tag>
            <span v-if="r.error" class="detail-error-text">{{ r.error }}</span>
          </div>
        </div>
      </template>
    </a-modal>
  </div>
  <div class="stats-card">
    <a-card title="每日上传统计">
      <div ref="dailyChartRef" style="height: 300px"></div>
    </a-card>
    <a-card title="IP分布统计">
      <div ref="ipChartRef" style="height: 300px"></div>
    </a-card>
    <a-card title="用户上传统计">
      <div ref="userChartRef" style="height: 300px"></div>
    </a-card>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { message, Modal } from 'ant-design-vue'
import axios from '@/stores/axios'
import { formatDate, formatFileSize } from '@/stores/formatDate'
import locale from 'ant-design-vue/es/date-picker/locale/zh_CN'
import * as echarts from 'echarts'
import qs from 'qs'

// 状态变量
const loading = ref(false)
const logs = ref([])
const dateRange = ref([])

// 导入任务状态
const activeTab = ref('logs')
const tasksLoading = ref(false)
const tasks = ref([])
const taskType = ref('')
const taskPage = ref(1)
const taskPageSize = ref(10)
const taskTotal = ref(0)
const detailOpen = ref(false)
const detailTask = ref(null)
let detailTimer = null

// 分页配置
const current = ref(1)
const pageSize = ref(10)
const total = ref(0)

// 搜索条件
const username = ref('')
const ip = ref('')

// 图表引用
const dailyChartRef = ref(null)
const ipChartRef = ref(null)
const userChartRef = ref(null)

// 添加图表实例变量
const dailyChart = ref(null)
const ipChart = ref(null)
const userChart = ref(null)

// 获取日志列表
const fetchLogs = async () => {
  loading.value = true
  try {
    const { data } = await axios.post('/api/admin/logs', qs.stringify({
      page: current.value,
      limit: pageSize.value,
      startDate: dateRange.value[0]?.format('YYYY-MM-DD'),
      endDate: dateRange.value[1]?.format('YYYY-MM-DD'),
      ip: ip.value,
      username: username.value
    }))
    logs.value = data.logs
    total.value = data.total
  } catch (error) {
    message.error('获取日志列表失败')
  } finally {
    loading.value = false
  }
}

// 获取统计信息
const fetchStats = async () => {
  try {
    const { data } = await axios.post('/api/admin/logs/stats', qs.stringify({
      startDate: dateRange.value[0]?.format('YYYY-MM-DD'),
      endDate: dateRange.value[1]?.format('YYYY-MM-DD')
    }))
    initCharts(data)
  } catch (error) {
    message.error('获取统计信息失败')
  }
}

// 初始化图表
const initCharts = (data) => {
  // 销毁旧的图表实例
  if (dailyChart.value) {
    dailyChart.value.dispose()
  }
  if (ipChart.value) {
    ipChart.value.dispose()
  }
  if (userChart.value) {
    userChart.value.dispose()
  }
  // 创建新的图表实例
  dailyChart.value = echarts.init(dailyChartRef.value)
  ipChart.value = echarts.init(ipChartRef.value)
  userChart.value = echarts.init(userChartRef.value)
  // 设置图表配置
  dailyChart.value.setOption({
    tooltip: {
      trigger: 'item',
      formatter: (params) => {
        return `${params.seriesName}: ${params.value}`
      }
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: data.dailyStats.map(item => `${item._id.year}-${item._id.month}-${item._id.day}`),
      axisLabel: {
        rotate: 45
      }
    },
    yAxis: {
      type: 'value',
      name: '上传数量'
    },
    series: [{
      data: data.dailyStats.map(item => item.count),
      type: 'line',
      smooth: true,
      name: '上传数量',
      itemStyle: {
        color: '#1890ff'
      }
    }]
  })
  ipChart.value.setOption({
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c} ({d}%)'
    },
    series: [{
      type: 'pie',
      radius: '50%',
      data: data.ipStats.map(item => ({
        name: item._id || '未知IP',
        value: item.count
      })),
      emphasis: {
        itemStyle: {
          shadowBlur: 10,
          shadowOffsetX: 0,
          shadowColor: 'rgba(0, 0, 0, 0.5)'
        }
      }
    }]
  })
  userChart.value.setOption({
    tooltip: {
      trigger: 'item',
      formatter: function (params) {
        return `上传数量: ${params.value}`
      }
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: data.userStats.map(item => item.username || '未知用户'),
      axisLabel: {
        rotate: 45
      }
    },
    yAxis: {
      type: 'value',
      name: '上传数量'
    },
    series: [{
      data: data.userStats.map(item => item.count),
      type: 'bar',
      name: '上传数量',
      itemStyle: {
        color: '#1890ff'
      },
      emphasis: {
        itemStyle: {
          color: '#40a9ff'
        }
      }
    }]
  })
}
// 组件挂载时添加事件监听
onMounted(() => {
  fetchLogs()
  fetchStats()
})

onUnmounted(() => stopDetailPoll())

const taskStatusMap = {
  pending: { label: '等待中', color: 'default' },
  running: { label: '进行中', color: 'processing' },
  completed: { label: '已完成', color: 'success' },
  failed: { label: '失败', color: 'error' },
  cancelled: { label: '已取消', color: 'warning' }
}

const resultStatusMap = {
  pending: { label: '待处理', color: 'default' },
  parsing: { label: '解析中', color: 'processing' },
  storing: { label: '存储中', color: 'processing' },
  success: { label: '成功', color: 'success' },
  failed: { label: '失败', color: 'error' },
  skipped: { label: '跳过', color: 'warning' }
}

const taskStatusLabel = (s) => taskStatusMap[s]?.label || s
const taskStatusColor = (s) => taskStatusMap[s]?.color || 'default'
const taskTypeLabel = (t) => (t === 'web' ? '网页导入' : t === 'collect' ? '链接收集' : '链接导入')
const resultStatusLabel = (s) => resultStatusMap[s]?.label || s
const resultStatusColor = (s) => resultStatusMap[s]?.color || 'default'

const fetchTasks = async (page) => {
  if (page) taskPage.value = page
  tasksLoading.value = true
  try {
    const { data } = await axios.get('/api/admin/import-batch', {
      params: { page: taskPage.value, limit: taskPageSize.value, type: taskType.value || undefined }
    })
    tasks.value = data.tasks || []
    taskTotal.value = data.total || 0
  } catch (error) {
    message.error('获取导入任务失败')
  } finally {
    tasksLoading.value = false
  }
}

const handleTaskFilter = () => fetchTasks(1)

const handleTabChange = (key) => {
  if (key === 'tasks') fetchTasks()
}

const stopDetailPoll = () => {
  if (detailTimer) {
    clearInterval(detailTimer)
    detailTimer = null
  }
}

const refreshDetail = async () => {
  if (!detailTask.value || !detailOpen.value) return
  try {
    const { data } = await axios.get(`/api/admin/import-batch/${detailTask.value._id}`)
    detailTask.value = data
    if (!['pending', 'running'].includes(data.status)) stopDetailPoll()
  } catch (error) {
    stopDetailPoll()
  }
}

const openTaskDetail = async (id) => {
  try {
    const { data } = await axios.get(`/api/admin/import-batch/${id}`)
    detailTask.value = data
    detailOpen.value = true
    stopDetailPoll()
    if (['pending', 'running'].includes(data.status)) {
      detailTimer = setInterval(refreshDetail, 1500)
    }
  } catch (error) {
    message.error('获取任务详情失败')
  }
}

const closeTaskDetail = () => {
  stopDetailPoll()
  detailOpen.value = false
  detailTask.value = null
  if (activeTab.value === 'tasks') fetchTasks()
}

const cancelTask = async (id) => {
  try {
    await axios.post(`/api/admin/import-batch/${id}/cancel`)
    message.success('已请求取消任务')
    fetchTasks()
    if (detailTask.value?._id === id) refreshDetail()
  } catch (error) {
    message.error(error.response?.data?.error || '取消失败')
  }
}

// 搜索
const handleSearch = () => {
  current.value = 1
  fetchLogs()
  if (dateRange.value.length) {
    fetchStats()
  }
}

// 重置
const handleReset = () => {
  if (dateRange.value.length) {
    handleSearch()
  }
  dateRange.value = []
  username.value = ''
  ip.value = ''
}

// 删除指定日志
const handleDelete = async (id) => {
  try {
    await axios.delete(`/api/admin/logs/${id}`)
    message.success('删除成功')
    // 刷新列表
    fetchLogs()
  } catch (error) {
    message.error('删除失败')
  }
}

// 清空所有日志
const handleClearAll = async () => {
  try {
    Modal.confirm({
      title: '确认清空',
      content: '确定要清空所有日志吗？此操作不可恢复！',
      okText: '确定',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        await axios.delete('/api/admin/logs')
        message.success('所有日志已清空')
        // 刷新列表
        fetchLogs()
      }
    })
  } catch (error) {
    message.error('清空失败')
  }
}
</script>

<style scoped>
.logs-container {
  padding: 24px;
}

.search-bar {
  margin-bottom: 24px;
}

.task-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.task-progress-text {
  font-size: 12px;
  color: #8b93a3;
  margin-right: 6px;
}

.detail-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.detail-name {
  font-weight: 600;
}

.detail-source {
  font-size: 12px;
  color: #8b93a3;
  word-break: break-all;
}

.detail-counts {
  margin: 8px 0 12px;
  font-size: 13px;
  color: #5f6673;
}

.detail-error {
  color: #ff4d4f;
  font-size: 13px;
  margin-bottom: 8px;
  word-break: break-all;
}

.detail-list {
  max-height: 360px;
  overflow-y: auto;
  border: 1px solid #eef0f4;
  border-radius: 6px;
}

.detail-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-bottom: 1px solid #f4f5f8;
  font-size: 12px;
}

.detail-item:last-child {
  border-bottom: none;
}

.detail-url {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #333;
}

.detail-alt {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #8b93a3;
}

.detail-error-text {
  color: #ff4d4f;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stats-card {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  padding: 0 10px;
}

.ant-card {
  width: calc(33.333% - 15px);
  margin-right: 15px;
}

.ant-pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

.ant-card:last-child {
  margin-right: 0;
}

@media (min-width: 768px) and (max-width: 1199.98px) {
  .logs-container {
    padding: 16px;
  }
}

@media (max-width: 767.98px) {
  .logs-container {
    padding: 12px 10px;
  }

  .ant-card {
    width: 100%;
    margin-top: 10px;
    margin-right: 0;
  }

  .ant-form {
    justify-content: flex-start;
  }

  .ant-form-item {
    width: 100%;
    margin-right: 0;
  }

  .search-button {
    margin-top: 10px;
  }

  .search-button .ant-btn {
    min-height: 40px;
    margin-bottom: 8px;
  }

  .ant-pagination {
    justify-content: center;
  }
}
</style>