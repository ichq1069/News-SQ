<template>
  <div class="links-container">
    <NCard class="collect-card" title="收集列表页链接" size="small">
      <div class="collect-form">
        <NInput
          v-model:value="collect.url"
          class="collect-url"
          clearable
          placeholder="列表页地址，如 https://example.com/category/magazine/"
        />
        <span class="collect-label">页码</span>
        <NInputNumber v-model:value="collect.pageFrom" :min="1" :max="1000" class="page-input" />
        <span class="collect-sep">至</span>
        <NInputNumber v-model:value="collect.pageTo" :min="1" :max="1000" class="page-input" />
        <NInput
          v-model:value="collect.selector"
          class="collect-selector"
          clearable
          placeholder="CSS 选择器（可选，默认自动识别条目）"
        />
        <NCheckbox v-model:checked="collect.earlyStop">无新增提前结束</NCheckbox>
        <NButton type="primary" :loading="collecting" @click="submitCollect">开始收集</NButton>
      </div>
      <div class="collect-hint">
        按页码逐页抓取条目链接入库（第 1 页用原地址，后续页拼 /page/N/，也可用含 {page} 的模板）；「无新增提前结束」适用于最新内容排第一页的站点，进度与结果在「日志 - 导入任务」查看
      </div>
    </NCard>

    <NCard class="collect-card" title="定时收集" size="small">
      <div class="collect-form">
        <NInput
          v-model:value="scheduleForm.url"
          class="collect-url"
          clearable
          placeholder="列表页地址，如 https://example.com/category/magazine/"
        />
        <span class="collect-label">页码</span>
        <NInputNumber v-model:value="scheduleForm.pageFrom" :min="1" :max="1000" class="page-input" />
        <span class="collect-sep">至</span>
        <NInputNumber v-model:value="scheduleForm.pageTo" :min="1" :max="1000" class="page-input" />
        <NSelect v-model:value="scheduleForm.intervalMinutes" class="interval-select" :options="intervalOptions" />
        <NCheckbox v-model:checked="scheduleForm.earlyStop">无新增提前结束</NCheckbox>
        <NButton type="primary" :loading="schedCreating" @click="createSchedule">添加计划</NButton>
      </div>
      <div class="collect-hint">
        适合会不定期更新、最新内容排第一页的站点：到点自动抓取指定页码，某页无新增即提前结束；首次建议先手动全量收集再添加计划
      </div>
      <div v-if="schedules.length" class="sched-list">
        <div v-for="s in schedules" :key="s._id" class="sched-row">
          <NSwitch v-model:value="s.enabled" size="small" @update:value="() => toggleSchedule(s)" />
          <span class="sched-url" :title="s.url">{{ s.url }}</span>
          <span class="sched-meta">
            第 {{ s.pageFrom }}-{{ s.pageTo }} 页 · {{ intervalLabel(s.intervalMinutes) }}{{ s.earlyStop ? ' · 无新增提前结束' : '' }}
          </span>
          <span class="sched-meta">上次 {{ s.lastRunAt ? formatDate(s.lastRunAt) : '未运行' }}</span>
          <NButton size="tiny" @click="openScheduleEdit(s)">查看/编辑</NButton>
          <NButton size="tiny" @click="runSchedule(s)">立即运行</NButton>
          <NButton size="tiny" type="error" ghost @click="removeSchedule(s)">删除</NButton>
        </div>
      </div>
    </NCard>

    <NModal v-model:show="schedEditOpen" preset="card" title="定时收集计划" style="width: 560px">
      <NForm label-placement="top">
        <NFormItem label="列表页地址">
          <NInput v-model:value="schedEdit.url" clearable placeholder="https://example.com/category/magazine/" />
        </NFormItem>
        <div class="edit-inline">
          <NFormItem label="起始页" class="edit-inline-item">
            <NInputNumber v-model:value="schedEdit.pageFrom" :min="1" :max="1000" class="page-input" />
          </NFormItem>
          <NFormItem label="结束页" class="edit-inline-item">
            <NInputNumber v-model:value="schedEdit.pageTo" :min="1" :max="1000" class="page-input" />
          </NFormItem>
          <NFormItem label="执行间隔" class="edit-inline-item">
            <NSelect v-model:value="schedEdit.intervalMinutes" class="interval-select" :options="intervalOptions" />
          </NFormItem>
        </div>
        <NFormItem label="页码模板（可选，需含 {page} 占位符）">
          <NInput v-model:value="schedEdit.pageUrlPattern" clearable placeholder="如 https://example.com/category/magazine/page/{page}/" />
        </NFormItem>
        <NFormItem label="CSS 选择器（可选，默认自动识别条目）">
          <NInput v-model:value="schedEdit.selector" clearable placeholder="如 article .entry-title a" />
        </NFormItem>
        <div class="edit-inline">
          <NFormItem label="无新增提前结束" class="edit-inline-item">
            <NSwitch v-model:value="schedEdit.earlyStop" />
          </NFormItem>
          <NFormItem label="启用计划" class="edit-inline-item">
            <NSwitch v-model:value="schedEdit.enabled" />
          </NFormItem>
        </div>
        <div class="sched-detail">
          <div>上次运行：{{ schedEdit.lastRunAt ? formatDate(schedEdit.lastRunAt) : '未运行' }}</div>
          <div v-if="schedLastTask">
            上次任务：{{ taskStatusLabel(schedLastTask.status) }} · {{ schedLastTask.progress?.processed || 0 }}/{{ schedLastTask.progress?.total || 0 }} 页
            · {{ schedLastTask.updatedAt ? formatDate(schedLastTask.updatedAt) : '-' }}
          </div>
          <div>创建时间：{{ schedEdit.createdAt ? formatDate(schedEdit.createdAt) : '-' }}</div>
        </div>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="schedEditOpen = false">取消</NButton>
          <NButton type="primary" :loading="schedSaving" @click="saveSchedule">保存</NButton>
        </NSpace>
      </template>
    </NModal>

    <div class="toolbar">
      <NSelect v-model:value="statusFilter" class="status-select" :options="statusOptions" @update:value="handleFilterChange" />
      <NInput
        v-model:value="searchText"
        class="search-input"
        clearable
        placeholder="搜索标题或链接"
        @press-enter="handleSearch"
      />
      <NButton @click="handleSearch">搜索</NButton>
      <NButton @click="refresh">刷新</NButton>
      <span class="total-text">共 {{ total }} 条</span>
    </div>

    <NSpin :show="loading">
      <NDataTable
        :columns="entryColumns"
        :data="entries"
        :loading="loading"
        :row-key="(row: EntryRow) => row._id"
        :scroll-x="1050"
        size="small"
      />
      <div class="pagination">
        <NPagination
          v-model:page="page"
          :page-size="pageSize"
          :item-count="total"
          show-size-picker
          :page-sizes="[20, 50, 100]"
          @update:page="fetchEntries"
        />
      </div>
    </NSpin>

    <NModal v-model:show="albumModalOpen" preset="card" title="选择目标相册" style="width: 420px">
      <div class="album-pick">
        <NSelect
          v-model:value="targetAlbumId"
          class="album-select"
          clearable
          filterable
          placeholder="不选则按条目标题自动创建私密相册"
          :options="albumOptions"
        />
        <NButton type="primary" :loading="albumConfirming" @click="confirmImport">
          {{ targetAlbumId ? '打开导入' : '自动创建并导入' }}
        </NButton>
      </div>
      <div class="collect-hint">上次选择的相册会自动带入；不选相册时将以条目标题新建私密相册</div>
    </NModal>

    <AlbumWebImport
      v-model:open="webImport.open"
      :album-id="webImport.albumId"
      :album-name="webImport.albumName"
      :initial-url="webImport.initialUrl"
      @imported="handleImported"
    />
  </div>
</template>

<script setup lang="ts">
import { h, reactive, ref, computed, onMounted } from 'vue';
import { NButton, NTag, NSpace } from 'naive-ui';
import type { DataTableColumns } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate } from '@/stores/formatDate';
import { useUserStore } from '@/stores/user';
import AlbumWebImport from '@/components/AlbumWebImport.vue';
import qs from 'qs';

interface EntryRow {
  _id: string;
  title: string;
  url: string;
  status: string;
  importedAt?: string;
  createdAt?: string;
}

interface ScheduleRow {
  _id: string;
  url: string;
  pageFrom: number;
  pageTo: number;
  pageUrlPattern?: string;
  selector?: string;
  intervalMinutes: number;
  earlyStop: boolean;
  enabled: boolean;
  lastRunAt?: string | null;
  createdAt?: string;
  lastTaskId?: string;
}

interface AlbumRow {
  _id: string;
  name: string;
  imageCount?: number;
}

interface TaskRow {
  status: string;
  progress?: { processed?: number; total?: number };
  updatedAt?: string;
}

const userStore = useUserStore();
const message = useMessage();
const dialog = useDialog();

const entries = ref<EntryRow[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const statusFilter = ref<string | null>(null);
const searchText = ref('');

const collect = reactive({ url: '', pageFrom: 1, pageTo: 1, selector: '', earlyStop: true });
const collecting = ref(false);

const scheduleForm = reactive({ url: '', pageFrom: 1, pageTo: 1, intervalMinutes: 1440, earlyStop: true });
const schedules = ref<ScheduleRow[]>([]);
const schedCreating = ref(false);

const albumModalOpen = ref(false);
const albumConfirming = ref(false);
const albums = ref<AlbumRow[]>([]);
const targetAlbumId = ref<string | null>(null);
const pendingEntry = ref<EntryRow | null>(null);
const webImport = reactive({ open: false, albumId: '', albumName: '', initialUrl: '' });

const intervalOptions = [
  { label: '每小时', value: 60 },
  { label: '每 3 小时', value: 180 },
  { label: '每 6 小时', value: 360 },
  { label: '每 12 小时', value: 720 },
  { label: '每天', value: 1440 },
  { label: '每周', value: 10080 }
];

const statusOptions = [
  { label: '全部状态', value: '' },
  { label: '已创建（未导入）', value: 'unimported' },
  { label: '已导入', value: 'imported' },
  { label: '已部分导入', value: 'partial' }
];

const albumOptions = computed(() =>
  albums.value.map(al => ({
    label: `${al.name}（${al.imageCount || 0} 张）`,
    value: al._id
  }))
);

const entryColumns = computed<DataTableColumns<EntryRow>>(() => [
  { title: '标题', key: 'title', minWidth: 220, ellipsis: { tooltip: true } },
  {
    title: '链接',
    key: 'url',
    minWidth: 280,
    ellipsis: { tooltip: true },
    render: row => h('a', { href: row.url, target: '_blank', rel: 'noopener', style: 'color:#1677ff;text-decoration:none' }, () => row.url)
  },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row => {
      const label = row.status === 'imported' ? '已导入' : row.status === 'partial' ? '已部分导入' : '已创建'
      const type = row.status === 'imported' ? 'success' : row.status === 'partial' ? 'warning' : 'default'
      return h(NTag, { size: 'small', bordered: false, type }, () => label)
    }
  },
  { title: '导入时间', key: 'importedAt', width: 170, render: row => (row.importedAt ? formatDate(row.importedAt) : '-') },
  { title: '收集时间', key: 'createdAt', width: 170, render: row => formatDate(row.createdAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 140,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => openImport(row) }, () => '导入'),
        h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => removeEntry(row) }, () => '删除')
      ])
  }
]);

const fetchEntries = async () => {
  loading.value = true;
  try {
    const { data } = await axios.get('/api/admin/link-entries', {
      params: {
        page: page.value,
        limit: pageSize.value,
        status: statusFilter.value || '',
        q: searchText.value.trim()
      }
    });
    entries.value = data.entries || [];
    total.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载链接库失败');
  } finally {
    loading.value = false;
  }
};

const refresh = () => fetchEntries();

const handleFilterChange = () => {
  page.value = 1;
  fetchEntries();
};

const handleSearch = () => {
  page.value = 1;
  fetchEntries();
};

const submitCollect = async () => {
  const url = collect.url.trim();
  if (!url) {
    message.warning('请输入列表页地址');
    return;
  }
  if (collect.pageTo < collect.pageFrom) {
    message.warning('结束页不能小于起始页');
    return;
  }
  collecting.value = true;
  try {
    const { data } = await axios.post('/api/parse/collect-links', {
      url,
      pageFrom: collect.pageFrom,
      pageTo: collect.pageTo,
      selector: collect.selector.trim(),
      earlyStop: collect.earlyStop
    });
    if (data.taskId) {
      message.success(`收集任务已创建，共 ${data.total} 页，进度可在「日志 - 导入任务」查看`);
    }
  } catch (error: any) {
    message.error(error?.response?.data?.error || '提交失败');
  } finally {
    collecting.value = false;
  }
};

const fetchAlbums = async () => {
  try {
    const { data } = await axios.post('/api/auth/albums/my', qs.stringify({}));
    albums.value = data.albums || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载相册失败');
  }
};

const openImport = (row: EntryRow) => {
  pendingEntry.value = row;
  if (!albums.value.length) fetchAlbums();
  const saved = localStorage.getItem('linkImportAlbumId');
  const exists = albums.value.some(al => al._id === saved);
  targetAlbumId.value = exists ? saved : null;
  albumModalOpen.value = true;
};

const confirmImport = async () => {
  const entry = pendingEntry.value;
  if (!entry) return;
  albumConfirming.value = true;
  try {
    let albumId = targetAlbumId.value;
    let albumName = '';
    if (albumId) {
      const album = albums.value.find(al => al._id === albumId);
      albumName = album?.name || '';
      localStorage.setItem('linkImportAlbumId', albumId);
    } else {
      const title = (entry.title || '').trim().slice(0, 60);
      const fallback = `链接导入 ${new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '')}`;
      const { data } = await axios.post('/api/admin/albums/new', {
        userId: (userStore.user as any)?._id,
        name: title || fallback,
        permission: 'private'
      });
      albumId = data?.album?._id;
      albumName = data?.album?.name || title || fallback;
      if (!albumId) {
        message.error(data?.error || '自动创建相册失败');
        return;
      }
      message.success(`已自动创建私密相册「${albumName}」`);
    }
    albumModalOpen.value = false;
    webImport.albumId = albumId;
    webImport.albumName = albumName;
    webImport.initialUrl = entry.url;
    webImport.open = true;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '自动创建相册失败');
  } finally {
    albumConfirming.value = false;
  }
};

const handleImported = async () => {
  message.success('导入完成，条目已标记为已导入');
  await fetchEntries();
};

const removeEntry = (row: EntryRow) => {
  dialog.error({
    title: '删除链接库条目',
    content: `将删除「${row.title || row.url}」，已导入的图片保留，确认删除？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/admin/link-entries/${row._id}`);
        message.success('已删除');
        await fetchEntries();
      } catch (error: any) {
        message.error(error?.response?.data?.error || '删除失败');
      }
    }
  });
};

const fetchSchedules = async () => {
  try {
    const { data } = await axios.get('/api/admin/link-schedules');
    schedules.value = data.schedules || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载定时计划失败');
  }
};

const intervalLabel = (m: number) => {
  if (m % 10080 === 0) return `每 ${m / 10080} 周`;
  if (m % 1440 === 0) return `每 ${m / 1440} 天`;
  if (m % 60 === 0) return `每 ${m / 60} 小时`;
  return `每 ${m} 分钟`;
};

const createSchedule = async () => {
  const url = scheduleForm.url.trim();
  if (!url) {
    message.warning('请输入列表页地址');
    return;
  }
  if (scheduleForm.pageTo < scheduleForm.pageFrom) {
    message.warning('结束页不能小于起始页');
    return;
  }
  schedCreating.value = true;
  try {
    await axios.post('/api/admin/link-schedules', {
      url,
      pageFrom: scheduleForm.pageFrom,
      pageTo: scheduleForm.pageTo,
      intervalMinutes: scheduleForm.intervalMinutes,
      earlyStop: scheduleForm.earlyStop
    });
    message.success('定时收集计划已添加');
    scheduleForm.url = '';
    await fetchSchedules();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '添加计划失败');
  } finally {
    schedCreating.value = false;
  }
};

const toggleSchedule = async (s: ScheduleRow) => {
  try {
    await axios.patch(`/api/admin/link-schedules/${s._id}`, { enabled: s.enabled });
    message.success(s.enabled ? '计划已启用' : '计划已暂停');
  } catch (error: any) {
    s.enabled = !s.enabled;
    message.error(error?.response?.data?.error || '操作失败');
  }
};

const runSchedule = async (s: ScheduleRow) => {
  try {
    const { data } = await axios.post(`/api/admin/link-schedules/${s._id}/run`);
    if (data?.taskId) {
      message.success('已启动收集，进度在「日志 - 导入任务」查看');
      await fetchSchedules();
    }
  } catch (error: any) {
    message.error(error?.response?.data?.error || '启动失败');
  }
};

const removeSchedule = (s: ScheduleRow) => {
  dialog.error({
    title: '删除定时计划',
    content: `将删除「${s.url}」的定时收集计划，已收集的链接保留，确认删除？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/admin/link-schedules/${s._id}`);
        message.success('已删除');
        await fetchSchedules();
      } catch (error: any) {
        message.error(error?.response?.data?.error || '删除失败');
      }
    }
  });
};

const schedEditOpen = ref(false);
const schedSaving = ref(false);
const schedLastTask = ref<TaskRow | null>(null);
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
  lastRunAt: null as string | null,
  createdAt: null as string | null
});

const taskStatusLabel = (status: string) =>
  ({ pending: '等待中', running: '运行中', completed: '已完成', failed: '失败', cancelled: '已取消' } as Record<string, string>)[status] || status || '-';

const openScheduleEdit = async (s: ScheduleRow) => {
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
  });
  schedLastTask.value = null;
  schedEditOpen.value = true;
  if (s.lastTaskId) {
    try {
      const { data } = await axios.get(`/api/admin/import-batch/${s.lastTaskId}`);
      schedLastTask.value = data;
    } catch {
      /* 上次任务可能已软删，忽略 */
    }
  }
};

const saveSchedule = async () => {
  const url = schedEdit.url.trim();
  if (!url) {
    message.warning('请输入列表页地址');
    return;
  }
  if (schedEdit.pageTo < schedEdit.pageFrom) {
    message.warning('结束页不能小于起始页');
    return;
  }
  schedSaving.value = true;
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
    });
    message.success('计划已保存');
    schedEditOpen.value = false;
    await fetchSchedules();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '保存失败');
  } finally {
    schedSaving.value = false;
  }
};

onMounted(() => {
  fetchEntries();
  fetchAlbums();
  fetchSchedules();
});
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
  border-top: 1px solid rgba(0, 0, 0, 0.06);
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
}

.sched-meta {
  color: rgba(0, 0, 0, 0.45);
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
  background: rgba(0, 0, 0, 0.04);
  border-radius: 6px;
  font-size: 13px;
  color: rgba(0, 0, 0, 0.65);
  line-height: 22px;
}

.collect-sep {
  color: rgba(0, 0, 0, 0.45);
}

.collect-selector {
  width: 240px;
}

.collect-hint {
  margin-top: 10px;
  font-size: 12px;
  color: rgba(0, 0, 0, 0.45);
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.status-select {
  width: 130px;
}

.search-input {
  width: 220px;
}

.total-text {
  font-size: 13px;
  color: rgba(0, 0, 0, 0.45);
}

.pagination {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}

.album-pick {
  display: flex;
  gap: 8px;
}

.album-select {
  flex: 1;
}
</style>
