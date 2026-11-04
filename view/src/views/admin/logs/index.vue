<template>
  <div>
    <div class="logs-container">
      <NTabs v-model:value="activeTab" type="line" @update:value="handleTabChange">
        <NTabPane name="logs" tab="上传日志">
          <div class="search-bar">
            <NSpace align="center">
              <span class="field-label">日期范围</span>
              <NDatePicker
                v-model:formatted-value="dateRange"
                type="daterange"
                clearable
                value-format="yyyy-MM-dd"
                style="width: 260px"
              />
              <span class="field-label">用户名</span>
              <NInput v-model:value="username" clearable placeholder="请输入用户名" style="width: 160px" />
              <span class="field-label">IP地址</span>
              <NInput v-model:value="ip" clearable placeholder="请输入IP地址" style="width: 170px" />
              <NButton type="primary" :disabled="!dateRange?.length && !username && !ip" @click="handleSearch">
                搜索
              </NButton>
              <NButton :disabled="!dateRange?.length" @click="handleReset">重置</NButton>
              <NButton type="error" ghost @click="handleClearAll">清空日志</NButton>
            </NSpace>
          </div>
          <NSpin :show="loading">
            <NDataTable
              :columns="logColumns"
              :data="logs"
              :loading="loading"
              :row-key="(row: LogRow) => row._id"
              :scroll-x="900"
              size="small"
            />
            <div class="pagination">
              <NPagination
                v-model:page="current"
                v-model:page-size="pageSize"
                :item-count="total"
                show-size-picker
                :page-sizes="[10, 20, 50]"
                @update:page="fetchLogs"
                @update:page-size="onLogPageSizeChange"
              />
            </div>
          </NSpin>
        </NTabPane>

        <NTabPane name="tasks" tab="导入任务">
          <div class="task-toolbar">
            <NRadioGroup v-model:value="taskType" size="small" @update:value="handleTaskFilter">
              <NRadioButton value="">全部</NRadioButton>
              <NRadioButton value="web">网页导入</NRadioButton>
              <NRadioButton value="link">链接导入</NRadioButton>
              <NRadioButton value="collect">链接收集</NRadioButton>
              <NRadioButton value="cloud">云端</NRadioButton>
            </NRadioGroup>
            <NButton size="small" @click="fetchTasks()">刷新</NButton>
          </div>
          <div class="cloud-tick-panel">
            <NSpace align="center" size="small" wrap>
              <span class="cloud-tick-title">云端入库触发</span>
              <NTag size="small" :bordered="false" :type="cloudTickInfo?.cloudEnabled ? 'success' : 'warning'">
                云端密钥 {{ cloudTickInfo ? (cloudTickInfo.cloudEnabled ? '已配置' : '未配置') : '未知' }}
              </NTag>
              <span v-if="cloudTickInfo" class="cloud-tick-text">
                等待 {{ cloudTickInfo.waiting }} · 补录 {{ cloudTickInfo.rechecking || 0 }} · 本轮启动 {{ cloudTickInfo.triggered }}
              </span>
              <span v-if="cloudTickInfo?.at" class="cloud-tick-text">最近触发 {{ cloudTickInfo.at }}</span>
              <NButton size="small" type="primary" :loading="cloudTickLoading" @click="triggerCloudTick">立即触发</NButton>
            </NSpace>
            <div v-if="cloudTickError" class="cloud-tick-warn">{{ cloudTickError }}</div>
            <div v-else-if="cloudTickInfo && !cloudTickInfo.cloudEnabled" class="cloud-tick-warn">
              服务端未配置 CLOUD_IMPORT_SECRET，触发不会推进任务
            </div>
            <div class="cloud-tick-hint">外部 cron：GET /api/parse/cloud-import/tick?secret=&lt;CLOUD_IMPORT_TICK_SECRET&gt;（服务器每分钟调用）</div>
          </div>
          <NSpin :show="tasksLoading">
            <NDataTable
              :columns="taskColumns"
              :data="tasks"
              :loading="tasksLoading"
              :row-key="(row: TaskRow) => row._id"
              :scroll-x="1000"
              size="small"
            />
            <div class="pagination">
              <NPagination
                v-model:page="taskPage"
                :page-size="taskPageSize"
                :item-count="taskTotal"
                show-size-picker
                :page-sizes="[10, 20, 50]"
                @update:page="fetchTasks"
              />
            </div>
          </NSpin>
        </NTabPane>
        <NTabPane name="zip" tab="压缩包导入">
          <div class="task-toolbar">
            <NRadioGroup v-model:value="zipStatusFilter" size="small" @update:value="handleZipFilter">
              <NRadioButton value="">全部</NRadioButton>
              <NRadioButton value="done">已完成</NRadioButton>
              <NRadioButton value="failed">失败</NRadioButton>
              <NRadioButton value="processing">进行中</NRadioButton>
            </NRadioGroup>
            <NButton size="small" @click="fetchZipImports()">刷新</NButton>
          </div>
          <NSpin :show="zipLoading">
            <NDataTable
              :columns="zipImportColumns"
              :data="zipImports"
              :loading="zipLoading"
              :row-key="(row: ZipImportRow) => row.token"
              :scroll-x="1000"
              size="small"
            />
            <div class="pagination">
              <NPagination
                v-model:page="zipPage"
                :page-size="zipPageSize"
                :item-count="zipTotal"
                show-size-picker
                :page-sizes="[10, 20, 50]"
                @update:page="fetchZipImports"
              />
            </div>
          </NSpin>
        </NTabPane>
      </NTabs>

      <NModal
        v-model:show="detailOpen"
        preset="card"
        title="任务进度与日志"
        style="width: 760px"
        @update:show="onDetailShowChange"
      >
        <template v-if="detailTask">
          <div class="detail-head">
            <span class="detail-name">{{ detailTask.name }}</span>
            <NTag size="small" :type="taskStatusType(detailTask.status)">
              {{ taskStatusLabel(detailTask.status) }}
            </NTag>
            <span v-if="detailTask.type === 'web' && detailTask.meta?.sourceUrl" class="detail-source">
              来源：{{ detailTask.meta.sourceUrl }}
              <template v-if="detailTask.meta?.albumName"> · 相册：{{ detailTask.meta.albumName }}</template>
            </span>
            <span v-if="detailTask.type === 'collect' && detailTask.meta?.listUrl" class="detail-source">
              列表页：{{ detailTask.meta.listUrl }}
              <template v-if="detailTask.meta?.added != null"> · 新增 {{ detailTask.meta.added }} 条</template>
              <template v-if="detailTask.meta?.stoppedEarly"> · 无新增提前结束</template>
            </span>
          </div>
          <NProgress
            type="line"
            :percentage="taskPercent(detailTask)"
            :status="detailTask.status === 'failed' ? 'error' : undefined"
          />
          <div class="detail-counts">
            已处理 {{ detailTask.progress?.processed || 0 }} / {{ detailTask.progress?.total || 0 }}
            · 成功 {{ detailTask.progress?.succeeded || 0 }}
            · 失败 {{ detailTask.progress?.failed || 0 }}
            · 已忽略 {{ detailTask.progress?.ignored || 0 }}
            <NButton
              v-if="canRetryWebTask"
              class="detail-retry-btn"
              size="tiny"
              type="primary"
              ghost
              :loading="retryingDetail"
              @click="retryWebTaskInDetail"
            >
              重试失败 {{ detailFailedCount }} 张
            </NButton>
          </div>
          <div v-if="detailTask.meta?.error" class="detail-error">{{ detailTask.meta.error }}</div>
          <div class="detail-list">
            <div v-for="(r, i) in detailTask.results || []" :key="i" class="detail-item" :class="r.status">
              <img
                v-if="r.status === 'skipped' && r.existingThumb"
                :src="r.existingThumb"
                class="detail-thumb"
                loading="lazy"
                referrerpolicy="no-referrer"
                alt=""
              />
              <span class="detail-url" :title="r.link">
                {{ r.link }}
                <span v-if="r.existingName" class="detail-existing-name">· 已有：{{ r.existingName }}</span>
              </span>
              <span class="detail-alt">{{ r.alt || '' }}</span>
              <NTag size="small" :type="resultStatusType(r.status)">{{ resultStatusLabel(r.status) }}</NTag>
              <span v-if="r.error" class="detail-error-text">{{ r.error }}</span>
              <a
                v-if="r.status === 'skipped' && r.existingThumb"
                :href="r.existingThumb"
                target="_blank"
                rel="noopener noreferrer"
                class="detail-link"
              >查看已有图片</a>
              <NButton
                v-if="detailTask.type === 'web' && r.status === 'skipped' && !['pending', 'running'].includes(detailTask.status)"
                size="tiny"
                :loading="forcingDetailIndex === i"
                @click="forceReimportInDetail(i)"
              >
                判定不同，重新下载
              </NButton>
            </div>
          </div>
        </template>
      </NModal>

      <NModal
        v-model:show="zipDetailOpen"
        preset="card"
        title="压缩包导入详情"
        style="width: 760px"
        @update:show="onZipDetailShowChange"
      >
        <template v-if="zipDetail">
          <div class="detail-head">
            <span class="detail-name">{{ zipDetail.fileName || zipDetail.token }}</span>
            <NTag size="small" :type="zipJobStatusType(zipDetail.status)">{{ zipJobStatusLabel(zipDetail.status) }}</NTag>
            <span class="detail-source">共 {{ zipDetail.total || 0 }} 项 · 已处理 {{ zipDetail.processed || 0 }}</span>
          </div>
          <div class="detail-counts">
            上传者 {{ zipOwnerText }}
            · R2 备份 {{ zipBackupLabel(zipDetail.backup?.status) }}
            <a
              v-if="zipDetail.backup?.status === 'done' && zipDetail.backup?.url"
              :href="zipDetail.backup.url"
              target="_blank"
              rel="noopener noreferrer"
              class="detail-link"
            >查看备份</a>
            <span v-if="zipDetail.backup?.error" class="detail-error-text">{{ zipDetail.backup.error }}</span>
          </div>
          <div class="detail-counts">
            入库 {{ zipDetail.counts?.imported || 0 }}
            · 秒传 {{ zipDetail.counts?.md5Hits || 0 }}（已关联 {{ zipDetail.counts?.md5Linked || 0 }} / 未关联 {{ zipDetail.counts?.md5Unlinked || 0 }}）
            · 去重 {{ zipDetail.counts?.phashHits || 0 }}
            · 跳过 {{ zipSkipTotal }}
            · 失败 {{ zipDetail.counts?.failed || 0 }}
          </div>
          <div v-if="zipDetail.failureReason" class="detail-error">{{ zipDetail.failureReason }}</div>
          <div class="detail-list">
            <div v-for="(log, i) in zipDetail.logs || []" :key="i" class="detail-item">
              <NTag size="small" :type="zipLogTagType(log.action)">{{ zipLogActionText(log.action) }}</NTag>
              <span class="detail-url" :title="log.name">{{ log.name || '-' }}</span>
              <span class="zip-log-detail-reason">{{ log.reason }}</span>
            </div>
            <div v-if="!zipDetail.logs?.length" class="detail-empty">暂无条目日志</div>
          </div>
        </template>
      </NModal>
    </div>
    <div class="stats-card">
      <NCard title="每日上传统计" size="small">
        <div ref="dailyChartRef" class="chart-box"></div>
      </NCard>
      <NCard title="IP分布统计" size="small">
        <div ref="ipChartRef" class="chart-box"></div>
      </NCard>
      <NCard title="用户上传统计" size="small">
        <div ref="userChartRef" class="chart-box"></div>
      </NCard>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, h, ref, onMounted, onUnmounted, nextTick } from 'vue';
import { NButton, NTag, NSpace, NProgress } from 'naive-ui';
import type { DataTableColumns, DatePickerProps } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import * as echarts from 'echarts';
import axios from '@/stores/axios';
import { formatDate, formatFileSize } from '@/stores/formatDate';
import qs from 'qs';

interface LogRow {
  _id: string;
  user?: { username?: string };
  ip: string;
  createdAt?: string;
  originalName: string;
  size: number;
  width?: number;
  height?: number;
  format?: string;
}

interface TaskProgress {
  processed?: number;
  total?: number;
  succeeded?: number;
  failed?: number;
  ignored?: number;
}

interface TaskResult {
  link: string;
  alt?: string;
  status: string;
  error?: string;
  imageId?: string;
  existingThumb?: string;
  existingName?: string;
}

interface TaskRow {
  _id: string;
  name: string;
  type: string;
  status: string;
  progress?: TaskProgress;
  createdAt?: string;
  updatedAt?: string;
  meta?: {
    sourceUrl?: string;
    listUrl?: string;
    added?: number;
    stoppedEarly?: boolean;
    error?: string;
    albumName?: string;
  };
  results?: TaskResult[];
}

const message = useMessage();
const dialog = useDialog();

const loading = ref(false);
const logs = ref<LogRow[]>([]);
const dateRange = ref<DatePickerProps['formattedValue']>(null);

const activeTab = ref<'logs' | 'tasks' | 'zip'>('logs');
const tasksLoading = ref(false);
const tasks = ref<TaskRow[]>([]);
const taskType = ref('');
const taskPage = ref(1);
const taskPageSize = ref(10);
const taskTotal = ref(0);
const detailOpen = ref(false);
const detailTask = ref<TaskRow | null>(null);
const retryingId = ref('');
const retryingDetail = ref(false);
const forcingDetailIndex = ref(-1);
let detailTimer: ReturnType<typeof setInterval> | null = null;

const detailFailedCount = computed(() => detailTask.value?.progress?.failed || 0);
const canRetryWebTask = computed(() => {
  const task = detailTask.value;
  if (!task || task.type !== 'web') return false;
  if (['pending', 'running'].includes(task.status)) return false;
  return detailFailedCount.value > 0;
});

type CloudTickResult = { cloudEnabled: boolean; waiting: number; rechecking?: number; triggered: number; at?: string };
const cloudTickInfo = ref<CloudTickResult | null>(null);
const cloudTickError = ref('');
const cloudTickLoading = ref(false);

const current = ref(1);
const pageSize = ref(10);
const total = ref(0);

const username = ref('');
const ip = ref('');

const dailyChartRef = ref<HTMLDivElement | null>(null);
const ipChartRef = ref<HTMLDivElement | null>(null);
const userChartRef = ref<HTMLDivElement | null>(null);
let dailyChart: echarts.ECharts | null = null;
let ipChart: echarts.ECharts | null = null;
let userChart: echarts.ECharts | null = null;

const taskStatusType = (s: string): 'default' | 'info' | 'success' | 'error' | 'warning' =>
  ({ pending: 'default', waiting_cloud: 'warning', running: 'info', completed: 'success', failed: 'error', cancelled: 'warning' } as Record<string, any>)[s] || 'default';

const resultStatusType = (s: string): 'default' | 'info' | 'success' | 'error' | 'warning' =>
  ({ pending: 'default', parsing: 'info', storing: 'info', success: 'success', failed: 'error', skipped: 'warning', ignored: 'default' } as Record<string, any>)[s] || 'default';

const taskStatusLabel = (s: string) =>
  ({ pending: '等待中', waiting_cloud: '等待云端', running: '进行中', completed: '已完成', failed: '失败', cancelled: '已取消' } as Record<string, string>)[s] || s;

const taskTypeLabel = (t: string) => (t === 'web' ? '网页导入' : t === 'collect' ? '链接收集' : t === 'cloud' ? '云端导入' : '链接导入');

const resultStatusLabel = (s: string) =>
  ({ pending: '待处理', parsing: '解析中', storing: '存储中', success: '成功', failed: '失败', skipped: '跳过', ignored: '已忽略' } as Record<string, string>)[s] || s;

const taskPercent = (task: TaskRow) =>
  task.progress?.total ? Math.round(((task.progress.processed || 0) / task.progress.total) * 100) : 0;

// ===== 压缩包导入历史 =====
type ZipLogEntry = { name: string; action: string; reason: string };
interface ZipBackup {
  status?: string;
  key?: string;
  url?: string;
  error?: string;
}
interface ZipImportRow {
  token: string;
  fileName?: string;
  status: string;
  total: number;
  processed: number;
  counts: Record<string, number>;
  failureReason?: string;
  backup?: ZipBackup;
  user?: { username?: string; email?: string } | string | null;
  tourist?: boolean;
  email?: string;
  ip?: string;
  createdAt: string;
  updatedAt?: string;
  logs?: ZipLogEntry[];
}
const zipLoading = ref(false);
const zipImports = ref<ZipImportRow[]>([]);
const zipStatusFilter = ref('');
const zipPage = ref(1);
const zipPageSize = ref(10);
const zipTotal = ref(0);
const zipDetailOpen = ref(false);
const zipDetail = ref<ZipImportRow | null>(null);
let zipListTimer: ReturnType<typeof setTimeout> | null = null;
let zipDetailTimer: ReturnType<typeof setInterval> | null = null;

const zipOwnerText = computed(() => {
  const user = zipDetail.value?.user;
  if (user && typeof user === 'object') return user.username || user.email || '-';
  if (zipDetail.value?.tourist) return `游客 ${zipDetail.value.email || zipDetail.value.ip || ''}`.trim();
  return typeof user === 'string' ? user : '-';
});

const zipSkipTotal = computed(() => {
  const c = zipDetail.value?.counts || {};
  return (c.skippedNonImage || 0) + (c.skippedTooLarge || 0) + (c.skippedUnsafe || 0);
});

const zipJobStatusType = (s: string): 'default' | 'info' | 'success' | 'error' =>
  ({ pending: 'default', processing: 'info', done: 'success', failed: 'error' } as Record<string, any>)[s] || 'default';

const zipJobStatusLabel = (s: string) =>
  ({ pending: '等待中', processing: '处理中', done: '已完成', failed: '失败' } as Record<string, string>)[s] || s;

const zipBackupLabel = (s?: string) =>
  ({ pending: '等待中', uploading: '上传中', done: '已完成', failed: '失败', skipped: '已跳过' } as Record<string, string>)[s || ''] || '未开始';

const ZIP_LOG_ACTION_TEXT: Record<string, string> = {
  imported: '入库',
  md5: '秒传',
  phash: '去重',
  skip: '跳过',
  fail: '失败',
  backup: '备份',
  truncated: '提示'
};
const zipLogActionText = (action: string) => ZIP_LOG_ACTION_TEXT[action] || action;
const zipLogTagType = (action: string): 'default' | 'success' | 'warning' | 'error' | 'info' => {
  if (action === 'imported') return 'success';
  if (action === 'md5') return 'info';
  if (action === 'phash') return 'warning';
  if (action === 'fail') return 'error';
  if (action === 'backup') return 'info';
  return 'default';
};

const stopZipDetailPoll = () => {
  if (zipDetailTimer) {
    clearInterval(zipDetailTimer);
    zipDetailTimer = null;
  }
};

const refreshZipDetail = async () => {
  if (!zipDetail.value || !zipDetailOpen.value) return;
  try {
    const { data } = await axios.get(`/api/admin/zip-imports/${zipDetail.value.token}`);
    zipDetail.value = data;
    if (!['pending', 'processing'].includes(data.status) && data.backup?.status !== 'uploading') {
      stopZipDetailPoll();
    }
  } catch {
    stopZipDetailPoll();
  }
};

const openZipDetail = async (token: string) => {
  try {
    const { data } = await axios.get(`/api/admin/zip-imports/${token}`);
    zipDetail.value = data;
    zipDetailOpen.value = true;
    stopZipDetailPoll();
    if (['pending', 'processing'].includes(data.status) || data.backup?.status === 'uploading') {
      zipDetailTimer = setInterval(refreshZipDetail, 2000);
    }
  } catch {
    message.error('获取导入详情失败');
  }
};

const onZipDetailShowChange = (show: boolean) => {
  if (!show) {
    stopZipDetailPoll();
    zipDetail.value = null;
  }
};

const zipImportColumns = computed<DataTableColumns<ZipImportRow>>(() => [
  {
    title: '压缩包',
    key: 'fileName',
    minWidth: 200,
    ellipsis: { tooltip: true },
    render: row => row.fileName || row.token
  },
  {
    title: '来源',
    key: 'owner',
    width: 150,
    ellipsis: { tooltip: true },
    render: row => {
      const user = row.user;
      if (user && typeof user === 'object') return user.username || user.email || '-';
      if (row.tourist) return `游客 ${row.email || row.ip || ''}`.trim();
      return typeof user === 'string' ? user : '-';
    }
  },
  {
    title: '状态',
    key: 'status',
    width: 100,
    render: row =>
      h(NTag, { size: 'small', bordered: false, type: zipJobStatusType(row.status) }, () => zipJobStatusLabel(row.status))
  },
  { title: '进度', key: 'progress', width: 120, render: row => `${row.processed || 0} / ${row.total || 0}` },
  {
    title: '汇总',
    key: 'counts',
    width: 260,
    render: row => {
      const c = row.counts || {};
      const parts: string[] = [];
      if (c.imported) parts.push(`入库 ${c.imported}`);
      if (c.md5Hits) parts.push(`秒传 ${c.md5Hits}`);
      if (c.phashHits) parts.push(`去重 ${c.phashHits}`);
      if (c.failed) parts.push(`失败 ${c.failed}`);
      return h('span', { class: 'task-counts-text' }, parts.join(' · ') || '-');
    }
  },
  {
    title: 'R2 备份',
    key: 'backup',
    width: 100,
    render: row => zipBackupLabel(row.backup?.status)
  },
  { title: '创建时间', key: 'createdAt', width: 160, render: row => formatDate(row.createdAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 80,
    render: row =>
      h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => openZipDetail(row.token) }, () => '详情')
  }
]);

const fetchZipImports = async (page?: number) => {
  if (page) zipPage.value = page;
  zipLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/zip-imports', {
      params: { page: zipPage.value, limit: zipPageSize.value, status: zipStatusFilter.value || undefined }
    });
    zipImports.value = data.tasks || [];
    zipTotal.value = data.total || 0;
    if (zipListTimer) {
      clearTimeout(zipListTimer);
      zipListTimer = null;
    }
    const active = (data.tasks || []).some(
      (row: ZipImportRow) => ['pending', 'processing'].includes(row.status) || row.backup?.status === 'uploading'
    );
    if (active) zipListTimer = setTimeout(() => fetchZipImports(), 5000);
  } catch {
    message.error('获取压缩包导入历史失败');
  } finally {
    zipLoading.value = false;
  }
};

const handleZipFilter = () => fetchZipImports(1);

const logColumns = computed<DataTableColumns<LogRow>>(() => [
  { title: '用户名', key: 'user', fixed: 'left', width: 110, render: row => row?.user?.username || '游客' },
  { title: 'IP地址', key: 'ip', width: 140 },
  { title: '上传时间', key: 'createdAt', width: 160, render: row => formatDate(row.createdAt) },
  { title: '文件名', key: 'originalName', minWidth: 160 },
  { title: '文件大小', key: 'size', width: 100, render: row => formatFileSize(row.size) },
  { title: '图片尺寸', key: 'dim', width: 110, render: row => `${row.width || 0}x${row.height || 0}` },
  { title: '图片格式', key: 'format', width: 90 },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 80,
    render: row =>
      h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => handleDelete(row._id) }, () => '删除')
  }
]);

const taskColumns = computed<DataTableColumns<TaskRow>>(() => [
  { title: '任务名称', key: 'name', minWidth: 220, ellipsis: { tooltip: true } },
  { title: '类型', key: 'type', width: 90, render: row => taskTypeLabel(row.type) },
  {
    title: '状态',
    key: 'status',
    width: 100,
    render: row => h(NTag, { size: 'small', bordered: false, type: taskStatusType(row.status) }, () => taskStatusLabel(row.status))
  },
  {
    title: '进度',
    key: 'progress',
    width: 180,
    render: row =>
      h(NSpace, { size: 4, align: 'center', wrap: false }, () => [
        h('span', { class: 'task-progress-text' }, `${row.progress?.processed || 0} / ${row.progress?.total || 0}`),
        h(NProgress, {
          type: 'line',
          percentage: taskPercent(row),
          status: row.status === 'failed' ? 'error' : undefined,
          style: 'width: 90px'
        })
      ])
  },
  {
    title: '导入条数',
    key: 'counts',
    width: 120,
    render: row => {
      const succeeded = row.progress?.succeeded || 0;
      const failed = row.progress?.failed || 0;
      if (!row.progress?.total) return '-';
      return h('span', { class: 'task-counts-text' }, `成功 ${succeeded} · 失败 ${failed}`);
    }
  },
  { title: '创建时间', key: 'createdAt', width: 160, render: row => formatDate(row.createdAt) },
  { title: '更新时间', key: 'updatedAt', width: 160, render: row => (row.updatedAt ? formatDate(row.updatedAt) : '-') },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 150,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => openTaskDetail(row._id) }, () => '详情'),
        row.type === 'cloud' && row.status === 'failed'
          ? h(NButton, {
              size: 'tiny',
              quaternary: true,
              type: 'warning',
              loading: retryingId.value === row._id,
              onClick: () => retryCloudTask(row._id)
            }, () => '补录重试')
          : null,
        ['pending', 'running'].includes(row.status)
          ? h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => cancelTask(row._id) }, () => '取消')
          : null
      ])
  }
]);

const fetchLogs = async () => {
  loading.value = true;
  try {
    const { data } = await axios.post('/api/admin/logs', qs.stringify({
      page: current.value,
      limit: pageSize.value,
      startDate: dateRange.value?.[0] || '',
      endDate: dateRange.value?.[1] || '',
      ip: ip.value,
      username: username.value
    }));
    logs.value = data.logs || [];
    total.value = data.total || 0;
  } catch {
    message.error('获取日志列表失败');
  } finally {
    loading.value = false;
  }
};

const onLogPageSizeChange = () => {
  current.value = 1;
  fetchLogs();
};

const fetchStats = async () => {
  try {
    const { data } = await axios.post('/api/admin/logs/stats', qs.stringify({
      startDate: dateRange.value?.[0] || '',
      endDate: dateRange.value?.[1] || ''
    }));
    await nextTick();
    initCharts(data);
  } catch {
    message.error('获取统计信息失败');
  }
};

const initCharts = (data: any) => {
  dailyChart?.dispose();
  ipChart?.dispose();
  userChart?.dispose();
  if (!dailyChartRef.value || !ipChartRef.value || !userChartRef.value) return;
  dailyChart = echarts.init(dailyChartRef.value);
  ipChart = echarts.init(ipChartRef.value);
  userChart = echarts.init(userChartRef.value);
  dailyChart.setOption({
    tooltip: { trigger: 'item', formatter: (params: any) => `${params.seriesName}: ${params.value}` },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: { type: 'category', data: (data.dailyStats || []).map((item: any) => `${item._id.year}-${item._id.month}-${item._id.day}`), axisLabel: { rotate: 45 } },
    yAxis: { type: 'value', name: '上传数量' },
    series: [{ data: (data.dailyStats || []).map((item: any) => item.count), type: 'line', smooth: true, name: '上传数量', itemStyle: { color: '#1890ff' } }]
  });
  ipChart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [{
      type: 'pie',
      radius: '50%',
      data: (data.ipStats || []).map((item: any) => ({ name: item._id || '未知IP', value: item.count })),
      emphasis: { itemStyle: { shadowBlur: 10, shadowOffsetX: 0, shadowColor: 'rgba(0, 0, 0, 0.5)' } }
    }]
  });
  userChart.setOption({
    tooltip: { trigger: 'item', formatter: (params: any) => `上传数量: ${params.value}` },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: { type: 'category', data: (data.userStats || []).map((item: any) => item.username || '未知用户'), axisLabel: { rotate: 45 } },
    yAxis: { type: 'value', name: '上传数量' },
    series: [{ data: (data.userStats || []).map((item: any) => item.count), type: 'bar', name: '上传数量', itemStyle: { color: '#1890ff' }, emphasis: { itemStyle: { color: '#40a9ff' } } }]
  });
};

const fetchTasks = async (page?: number) => {
  if (page) taskPage.value = page;
  tasksLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/import-batch', {
      params: { page: taskPage.value, limit: taskPageSize.value, type: taskType.value || undefined }
    });
    tasks.value = data.tasks || [];
    taskTotal.value = data.total || 0;
  } catch {
    message.error('获取导入任务失败');
  } finally {
    tasksLoading.value = false;
  }
};

const triggerCloudTick = async () => {
  cloudTickLoading.value = true;
  cloudTickError.value = '';
  try {
    const { data } = await axios.get('/api/parse/cloud-import/tick');
    cloudTickInfo.value = data;
    if (!data.cloudEnabled) message.warning('服务端未配置 CLOUD_IMPORT_SECRET');
  } catch (error: any) {
    cloudTickError.value = error.response?.data?.error || '触发失败';
    message.error(cloudTickError.value);
  } finally {
    cloudTickLoading.value = false;
  }
};

const handleTaskFilter = () => fetchTasks(1);

const handleTabChange = (key: string) => {
  if (key === 'tasks') {
    fetchTasks();
    triggerCloudTick();
  }
  if (key === 'zip') fetchZipImports();
};

const stopDetailPoll = () => {
  if (detailTimer) {
    clearInterval(detailTimer);
    detailTimer = null;
  }
};

const refreshDetail = async () => {
  if (!detailTask.value || !detailOpen.value) return;
  try {
    const { data } = await axios.get(`/api/admin/import-batch/${detailTask.value._id}`);
    detailTask.value = data;
    if (!['pending', 'running'].includes(data.status)) stopDetailPoll();
  } catch {
    stopDetailPoll();
  }
};

const openTaskDetail = async (id: string) => {
  try {
    const { data } = await axios.get(`/api/admin/import-batch/${id}`);
    detailTask.value = data;
    detailOpen.value = true;
    stopDetailPoll();
    if (['pending', 'running'].includes(data.status)) {
      detailTimer = setInterval(refreshDetail, 1500);
    }
  } catch {
    message.error('获取任务详情失败');
  }
};

const closeTaskDetail = () => {
  stopDetailPoll();
  detailOpen.value = false;
  detailTask.value = null;
  if (activeTab.value === 'tasks') fetchTasks();
};

const onDetailShowChange = (show: boolean) => {
  if (!show) closeTaskDetail();
};

const cancelTask = async (id: string) => {
  try {
    await axios.post(`/api/admin/import-batch/${id}/cancel`);
    message.success('已请求取消任务');
    fetchTasks();
    if (detailTask.value?._id === id) refreshDetail();
  } catch (error: any) {
    message.error(error.response?.data?.error || '取消失败');
  }
};

const retryWebTaskInDetail = async () => {
  const task = detailTask.value;
  if (!task || retryingDetail.value) return;
  retryingDetail.value = true;
  try {
    const { data } = await axios.post(`/api/parse/web-import/${task._id}/retry`);
    const retried = data?.retried || 0;
    if (retried > 0) {
      message.success(`已提交重试：${retried} 张`);
      await refreshDetail();
      if (detailTask.value && ['pending', 'running'].includes(detailTask.value.status)) {
        stopDetailPoll();
        detailTimer = setInterval(refreshDetail, 1500);
      }
      fetchTasks();
    } else {
      message.info(data?.message || '没有可重试的失败条目');
    }
  } catch (error: any) {
    message.error(error.response?.data?.error || '重试失败');
  } finally {
    retryingDetail.value = false;
  }
};

const forceReimportInDetail = async (index: number) => {
  const task = detailTask.value;
  if (!task || forcingDetailIndex.value >= 0) return;
  forcingDetailIndex.value = index;
  try {
    await axios.post(`/api/parse/web-import/${task._id}/force/${index}`);
    message.success('已提交强制重新下载');
    await refreshDetail();
    if (detailTask.value && ['pending', 'running'].includes(detailTask.value.status)) {
      stopDetailPoll();
      detailTimer = setInterval(refreshDetail, 1500);
    }
    fetchTasks();
  } catch (error: any) {
    message.error(error.response?.data?.error || '强制重新下载失败');
  } finally {
    forcingDetailIndex.value = -1;
  }
};

const retryCloudTask = async (id: string) => {
  if (retryingId.value) return;
  retryingId.value = id;
  try {
    // 409=补录一轮正在后台执行（调度轮询或上一次点击未返回），自动等待后重试
    let data: any = null;
    let waited = false;
    for (let i = 0; i < 24; i += 1) {
      try {
        ({ data } = await axios.post(`/api/parse/cloud-import/${id}/retry-recheck`));
        break;
      } catch (error: any) {
        if (error.response?.status !== 409 || i === 23) throw error;
        if (!waited) {
          message.info('补录正在后台执行，自动等待结果…');
          waited = true;
        }
        await new Promise((r) => setTimeout(r, 2500));
      }
    }
    const p = data?.progress || {};
    if (data?.status === 'completed') {
      message.success(`补录完成：成功 ${p.succeeded || 0} 张`);
    } else {
      message.warning(`补录一轮结束：成功 ${p.succeeded || 0} 张，仍有失败 ${p.failed || 0} 张，窗口内将自动继续`);
    }
    fetchTasks();
    if (detailTask.value?._id === id) refreshDetail();
  } catch (error: any) {
    message.error(error.response?.data?.error || '补录重试失败');
  } finally {
    retryingId.value = '';
  }
};

const handleSearch = () => {
  current.value = 1;
  fetchLogs();
  if (dateRange.value?.length) {
    fetchStats();
  }
};

const handleReset = () => {
  if (dateRange.value?.length) {
    handleSearch();
  }
  dateRange.value = null;
  username.value = '';
  ip.value = '';
};

const handleDelete = async (id: string) => {
  try {
    await axios.delete(`/api/admin/logs/${id}`);
    message.success('删除成功');
    fetchLogs();
  } catch {
    message.error('删除失败');
  }
};

const handleClearAll = () => {
  dialog.error({
    title: '确认清空',
    content: '确定要清空所有日志吗？此操作不可恢复！',
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete('/api/admin/logs');
        message.success('所有日志已清空');
        fetchLogs();
      } catch {
        message.error('清空失败');
      }
    }
  });
};

const onResize = () => {
  dailyChart?.resize();
  ipChart?.resize();
  userChart?.resize();
};

onMounted(() => {
  fetchLogs();
  fetchStats();
  window.addEventListener('resize', onResize);
});

onUnmounted(() => {
  stopDetailPoll();
  stopZipDetailPoll();
  if (zipListTimer) clearTimeout(zipListTimer);
  window.removeEventListener('resize', onResize);
  dailyChart?.dispose();
  ipChart?.dispose();
  userChart?.dispose();
});
</script>

<style scoped>
.logs-container {
  padding: 24px;
}

.search-bar {
  margin-bottom: 24px;
}

.field-label {
  color: var(--stb-text-2);
  font-size: 13px;
}

.task-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.cloud-tick-panel {
  background: rgba(24, 160, 88, 0.06);
  border: 1px solid rgba(24, 160, 88, 0.25);
  border-radius: 6px;
  padding: 10px 12px;
  margin-bottom: 16px;
}

.cloud-tick-title {
  font-weight: 600;
  font-size: 13px;
}

.cloud-tick-text {
  font-size: 12px;
  color: var(--stb-text-3);
}

.cloud-tick-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--stb-text-3);
  word-break: break-all;
}

.cloud-tick-warn {
  margin-top: 6px;
  font-size: 12px;
  color: #d03050;
}

.task-progress-text {
  font-size: 12px;
  color: var(--stb-text-3);
}

.task-counts-text {
  font-size: 12px;
  color: var(--stb-text-3);
}

.pagination {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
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
  color: var(--stb-text-3);
  word-break: break-all;
}

.detail-counts {
  margin: 8px 0 12px;
  font-size: 13px;
  color: var(--stb-text-2);
}

.detail-retry-btn {
  margin-left: 10px;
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
  color: var(--stb-text-3);
}

.detail-thumb {
  width: 36px;
  height: 36px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid var(--stb-border-soft);
  flex: none;
}

.detail-existing-name {
  color: var(--stb-text-3);
}

.detail-link {
  flex: none;
  font-size: 12px;
}

.detail-error-text {
  color: #ff4d4f;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.zip-log-detail-reason {
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--stb-text-3);
}

.detail-empty {
  padding: 20px;
  text-align: center;
  color: var(--stb-text-3);
  font-size: 12px;
}

.stats-card {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  padding: 0 10px;
  gap: 15px;
}

.stats-card .n-card {
  width: calc(33.333% - 10px);
}

.chart-box {
  height: 300px;
}
</style>
