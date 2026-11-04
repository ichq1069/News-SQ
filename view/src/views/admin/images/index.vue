<template>
  <div class="images">
    <AdminPageHeader
      eyebrow="LIBRARY"
      title="图片管理"
      description="全站图片、标签与存储分布"
    />
    <div class="header">
      <NInput v-model:value="searchQuery" clearable class="filter search" placeholder="关键词：文件名/MD5/SHA-1/备注/IP/标签" @update:value="handleSearch" />
      <NSelect v-model:value="filterType" clearable class="filter" placeholder="存储类型" :options="typeOptions" @update:value="handleFilterChange" />
      <NSelect v-model:value="filterMedia" clearable class="filter media" placeholder="媒体类型" :options="mediaOptions" @update:value="handleFilterChange" />
      <NSelect
        v-model:value="filterTags"
        multiple
        clearable
        class="filter tags"
        placeholder="标签"
        :max-tag-count="2"
        :options="tagOptions"
        @update:value="handleFilterChange"
      />
      <NSelect
        v-model:value="filterAlbum"
        clearable
        class="filter album"
        placeholder="相册"
        :options="albumOptions"
        @update:value="handleFilterChange"
      />
      <NInput v-model:value="filterUsername" clearable class="filter username" placeholder="上传者用户名" @update:value="handleUsernameChange" @keyup.enter="handleFilterChange" />
      <NDatePicker v-model:formatted-value="filterRange" type="daterange" class="filter range" value-format="yyyy-MM-dd" @update:formatted-value="handleFilterChange" />
      <NButton @click="handleResetFilters">重置</NButton>
    </div>

    <div class="batch-bar">
      <NButton type="primary" :loading="batchPushing" @click="handleBatchPush(false)">批量推送当前筛选到 Notion</NButton>
      <NButton :loading="batchPushing" @click="handleBatchPush(true)">重试失败项</NButton>
      <NButton @click="importBatchOpen = true">批量导入链接</NButton>
      <NButton :loading="exportingLinks" @click="handleExportLinks">导出链接</NButton>
      <NButton :loading="exportingZip" @click="handleExportZip">导出文件包</NButton>
      <span class="batch-hint">按上方筛选条件推送（单次最多 500 张），重复推送自动更新既有行；导出按筛选与勾选项，文件包单次最多 300 张</span>
      <ImportBatchModal v-model:open="importBatchOpen" @done="fetchImages" />
    </div>

    <NModal v-model:show="batchResultOpen" preset="card" title="批量推送结果" class="w-560px">
      <p>
        成功 {{ batchResult?.succeeded ?? 0 }} 张，失败 {{ batchResult?.failed ?? 0 }} 张<template v-if="batchResult?.skipped"
          >，跳过已同步 {{ batchResult.skipped }} 张</template
        >
      </p>
      <p v-if="(batchResult?.pending ?? 0) > 0" class="batch-hint">当前筛选还有 {{ batchResult.pending }} 张未推送，可再次点击继续推送</p>
      <NDataTable
        v-if="batchResult?.failures?.length"
        size="small"
        :columns="failureColumns"
        :data="batchResult.failures"
        :row-key="(row: any) => row.id"
        :bordered="false"
      />
    </NModal>

    <NSpin :show="loading">
      <NTabs v-model:value="activeTab" type="line" class="tabs">
        <NTabPane name="images" tab="图片列表">
          <div class="view-bar">
            <NRadioGroup v-model:value="viewMode" size="small">
              <NRadioButton value="table" label="表格" />
              <NRadioButton value="grid" label="网格" />
            </NRadioGroup>
            <span v-if="viewMode === 'grid'" class="batch-hint">已选 {{ checkedRowKeys.length }} 张</span>
          </div>
          <NDataTable
            v-if="viewMode === 'table'"
            remote
            :columns="columns"
            :data="images"
            :row-key="(row: ImageRow) => row._id"
            v-model:checked-row-keys="checkedRowKeys"
            :scroll-x="2400"
            size="small"
          />
          <div v-else class="image-grid">
            <div
              v-for="row in images"
              :key="row._id"
              class="grid-card card-hover"
              :class="{ selected: checkedRowKeys.includes(row._id) }"
              @click="toggleRowChecked(row._id)"
            >
              <div class="grid-thumb">
                <img :src="gridImageSrc(row)" loading="lazy" referrerpolicy="no-referrer" alt="" />
                <NCheckbox
                  class="grid-check"
                  :checked="checkedRowKeys.includes(row._id)"
                  @update:checked="toggleRowChecked(row._id)"
                  @click.stop
                />
              </div>
              <div class="grid-meta" :title="row.name">
                <span class="grid-name">{{ row.name }}</span>
              </div>
            </div>
          </div>
          <div class="pagination">
            <NPagination
              v-model:page="current"
              :page-count="totalPages"
              :page-size="pageSize"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchImages"
              @update:page-size="handlePageSizeChange"
            />
          </div>
        </NTabPane>
        <NTabPane name="notion-gallery" tab="Notion 画廊">
          <NotionGallery />
        </NTabPane>
      </NTabs>
    </NSpin>

    <NModal v-model:show="editModalVisible" preset="card" title="编辑图片" class="w-520px">
      <NForm ref="editFormRef" :model="editForm" :rules="editRules" label-placement="top">
        <NFormItem label="备注" path="remarks">
          <NInput v-model:value="editForm.remarks" type="textarea" :rows="4" placeholder="添加图片备注" />
        </NFormItem>
        <NFormItem label="标签" path="tags">
          <NSelect
            v-model:value="editForm.tags"
            multiple
            filterable
            tag
            class="w-full"
            placeholder="输入后回车添加标签，最多20个"
            :options="tagOptions"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="editModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleUpdateImage">确定</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="tsx">
import { computed, h, onMounted, ref } from 'vue';
import { NButton, NTag, NImage, NDropdown, NCheckbox, NRadioButton, NRadioGroup } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns } from 'naive-ui';
import { Image as AImage } from 'ant-design-vue';
import axios from '@/stores/axios';
import NotionGallery from '@/components/NotionGallery.vue';
import ImportBatchModal from '@/components/ImportBatchModal.vue';
import AdminPageHeader from '@/components/common/admin-page-header.vue';
import { useUserStore } from '@/stores/user';
import {
  formatDate,
  imageStoreType,
  formatFileSize,
  imageHealthStatus,
  imageCheckResult,
  resolveImageUrl
} from '@/stores/formatDate';
import qs from 'qs';
import { displayImageUrl, thumbWidth } from '@/stores/url';
import { buildImageChain, storageBadges } from '@/stores/imageFallback';

interface ImageRow {
  _id: string;
  name: string;
  md5?: string;
  sha1?: string;
  size?: number;
  url?: string;
  thumb?: string;
  mediaType?: string;
  album?: { name?: string } | null;
  tags?: string[];
  remarks?: string;
  filePath?: string;
  user?: { username?: string } | null;
  ip?: string;
  date?: string;
  safe?: string;
  label?: string;
  originUrl?: string;
  originalUrl?: string;
  telegramUrl?: string;
  r2Url?: string;
  type?: string;
  sourcePageUrl?: string;
  [key: string]: unknown;
}

interface Facets {
  tags: string[];
  albums: { _id: string; name: string }[];
  types: string[];
}

const userStore = useUserStore();
const activeTab = ref('images');
const importBatchOpen = ref(false);
const images = ref<ImageRow[]>([]);
const loading = ref(false);
const saving = ref(false);
const current = ref(1);
const pageSize = ref(10);
const total = ref(0);

const searchQuery = ref('');
const filterType = ref<string | null>(null);
const filterMedia = ref<string | null>(null);
const filterTags = ref<string[]>([]);
const filterAlbum = ref<string | null>(null);
const filterUsername = ref('');
const filterRange = ref<[string, string] | null>(null);
const facets = ref<Facets>({ tags: [], albums: [], types: [] });

const typeOptions = computed(() => {
  const keys = facets.value.types?.length
    ? facets.value.types
    : Object.keys(imageStoreType).filter(k => k !== 'get');
  return keys.map(k => ({ label: imageStoreType[k] || k, value: k }));
});

const mediaOptions = [
  { label: '图片', value: 'image' },
  { label: '视频', value: 'video' }
];

const tagOptions = computed(() => facets.value.tags.map(t => ({ label: t, value: t })));

const albumOptions = computed(() => [
  { label: '无相册', value: 'none' },
  ...facets.value.albums.map(a => ({ label: a.name, value: a._id }))
]);

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)));

const editModalVisible = ref(false);
const editFormRef = ref<FormInst | null>(null);
const editForm = ref({
  _id: '',
  remarks: '',
  tags: [] as string[]
});

const editRules: FormRules = {
  remarks: [
    {
      validator: (_rule, value: string) => (!value || value.length <= 500) || new Error('备注不能超过500个字符'),
      trigger: ['blur', 'input']
    }
  ],
  tags: [
    {
      validator: (_rule, value: string[]) => (!value || value.length <= 20) || new Error('标签数量不能超过 20 个'),
      trigger: ['change']
    }
  ]
};

const pushNotionBusyId = ref<string | null>(null);
const exportingLinks = ref(false);
const exportingZip = ref(false);
const checkedRowKeys = ref<string[]>([]);
const viewMode = ref<'table' | 'grid'>('table');

const toggleRowChecked = (id: string) => {
  const index = checkedRowKeys.value.indexOf(id);
  if (index >= 0) {
    checkedRowKeys.value.splice(index, 1);
  } else {
    checkedRowKeys.value.push(id);
  }
};

const gridImageSrc = (row: ImageRow) => displayImageUrl(userStore.config?.site?.url, row.thumb || row.url, thumbWidth('list')) || '';
const batchPushing = ref(false);
const batchResult = ref<any>(null);
const batchResultOpen = ref(false);

const fetchFacets = async () => {
  try {
    const { data } = await axios.post('/api/admin/images/facets');
    facets.value = { tags: data.tags || [], albums: data.albums || [], types: data.types || [] };
  } catch {
    // 面板数据获取失败时下拉降级为空，筛选仍可用
  }
};

const buildFilterParams = () => {
  const params: Record<string, unknown> = { searchQuery: searchQuery.value };
  if (filterType.value) params.type = filterType.value;
  if (filterMedia.value) params.mediaType = filterMedia.value;
  if (filterTags.value?.length) params.tags = filterTags.value;
  if (filterAlbum.value) params.albumId = filterAlbum.value;
  if (filterUsername.value.trim()) params.username = filterUsername.value.trim();
  if (filterRange.value && filterRange.value.length === 2) {
    params.dateFrom = filterRange.value[0];
    params.dateTo = filterRange.value[1];
  }
  return params;
};

const fetchImages = async () => {
  loading.value = true;
  images.value = [];
  try {
    const params = {
      ...buildFilterParams(),
      page: current.value,
      limit: pageSize.value
    };
    const { data } = await axios.post('/api/admin/images', qs.stringify(params));
    total.value = data.total;
    images.value.push(...data.images);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取图片列表失败');
  } finally {
    loading.value = false;
  }
};

const handlePushNotion = async (row: ImageRow) => {
  if (pushNotionBusyId.value) return;
  pushNotionBusyId.value = row._id;
  try {
    const { data } = await axios.post(`/api/admin/images/${row._id}/push-notion`);
    window.$message?.success(data.message);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '推送失败');
  } finally {
    pushNotionBusyId.value = null;
  }
};

const handleBatchPush = async (retryOnlyFailed: boolean) => {
  if (batchPushing.value) return;
  batchPushing.value = true;
  try {
    const { data } = await axios.post(
      '/api/admin/images/push-notion-batch',
      { ...buildFilterParams(), retryOnlyFailed },
      { timeout: 300000 }
    );
    batchResult.value = data;
    batchResultOpen.value = true;
    const pendingHint = data.pending > 0 ? `，还有 ${data.pending} 张未推送` : '';
    if (data.failed === 0 && data.succeeded > 0) {
      window.$message?.success(`推送完成：成功 ${data.succeeded} 张${data.skipped ? `，跳过已同步 ${data.skipped} 张` : ''}${pendingHint}`);
    } else if (data.failed > 0) {
      window.$message?.warning(`推送完成：成功 ${data.succeeded} 张，失败 ${data.failed} 张${data.skipped ? `，跳过已同步 ${data.skipped} 张` : ''}${pendingHint}`);
    } else if (data.pending > 0) {
      window.$message?.info(`本批已推送，还有 ${data.pending} 张未推送，可再次点击继续`);
    } else {
      window.$message?.info(retryOnlyFailed ? '没有需要重试的失败项' : '当前筛选没有可推送的图片');
    }
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '批量推送失败');
  } finally {
    batchPushing.value = false;
  }
};

const buildExportParams = () => {
  const params: Record<string, unknown> = { ...buildFilterParams() };
  if (checkedRowKeys.value.length) params.imageIds = checkedRowKeys.value;
  return params;
};

const saveBlob = (blob: Blob, filename: string) => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
};

const filenameFromDisposition = (value: unknown, fallback: string) => {
  const match = /filename="?([^";]+)"?/i.exec(String(value || ''));
  return match?.[1] || fallback;
};

const readExportError = async (error: any) => {
  try {
    const payload = error?.response?.data;
    const text = payload instanceof Blob ? await payload.text() : String(payload || '');
    return JSON.parse(text)?.error || '导出失败';
  } catch {
    return '导出失败';
  }
};

const handleExportLinks = async () => {
  if (exportingLinks.value) return;
  exportingLinks.value = true;
  try {
    const resp = await axios.post('/api/admin/images/export-links', buildExportParams(), {
      responseType: 'blob',
      timeout: 0
    });
    const text = await resp.data.text();
    if (text.replace(/^\uFEFF/, '').trim().split(/\r?\n/).length <= 1) {
      window.$message?.info('当前筛选没有可导出的图片');
      return;
    }
    if (resp.headers['x-export-warning']) {
      window.$message?.warning('未配置网站 URL，清单内相对路径未转为绝对地址');
    }
    saveBlob(resp.data, filenameFromDisposition(resp.headers['content-disposition'], `images-export-${Date.now()}.csv`));
    window.$message?.success('链接清单已开始下载');
  } catch (error: any) {
    window.$message?.error(await readExportError(error));
  } finally {
    exportingLinks.value = false;
  }
};

const handleExportZip = async () => {
  if (exportingZip.value) return;
  exportingZip.value = true;
  try {
    const resp = await axios.post('/api/admin/images/export-zip', buildExportParams(), {
      responseType: 'blob',
      timeout: 0
    });
    const skipped = Number(resp.headers['x-export-skipped'] || 0);
    saveBlob(resp.data, filenameFromDisposition(resp.headers['content-disposition'], `images-export-${Date.now()}.zip`));
    if (skipped > 0) {
      window.$message?.warning(`文件包已开始下载，${skipped} 张文件不可读取已跳过`);
    } else {
      window.$message?.success('文件包已开始下载');
    }
  } catch (error: any) {
    window.$message?.error(await readExportError(error));
  } finally {
    exportingZip.value = false;
  }
};

// 容灾回退链：原图副本 → 原始地址 → Tele → R2 → 主存储
const previewChain = (row: ImageRow) => buildImageChain(row, userStore.config?.site?.url);

const handleSearch = () => {
  current.value = 1;
  fetchImages();
};

const handleFilterChange = () => {
  current.value = 1;
  fetchImages();
};

const handleUsernameChange = (value: string) => {
  if (!value) handleFilterChange();
};

const handleResetFilters = () => {
  searchQuery.value = '';
  filterType.value = null;
  filterMedia.value = null;
  filterTags.value = [];
  filterAlbum.value = null;
  filterUsername.value = '';
  filterRange.value = null;
  current.value = 1;
  fetchImages();
};

const handlePageSizeChange = (size: number) => {
  pageSize.value = size;
  current.value = 1;
  fetchImages();
};

const handleDelete = (id: string) => {
  window.$dialog?.warning({
    title: '确认删除',
    content: '确定要删除这张图片吗？',
    positiveText: '确定',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        await axios.delete(`/api/admin/images/${id}`);
        window.$message?.success('删除成功');
        fetchImages();
      } catch (error: any) {
        window.$message?.error(error.response?.data?.error || '删除失败');
      }
    }
  });
};

const showEditModal = (record: ImageRow) => {
  editForm.value = {
    _id: record._id,
    remarks: record.remarks || '',
    tags: [...(record.tags || [])]
  };
  editModalVisible.value = true;
  editFormRef.value?.restoreValidation();
};

const handleUpdateImage = async () => {
  try {
    await editFormRef.value?.validate();
  } catch {
    return;
  }

  saving.value = true;
  try {
    await axios.patch(`/api/admin/images/${editForm.value._id}`, {
      remarks: editForm.value.remarks,
      tags: editForm.value.tags || []
    });
    window.$message?.success('图片数据更新成功');
    editModalVisible.value = false;
    fetchImages();
  } catch (error: any) {
    if (error?.response) {
      window.$message?.error(error.response.data?.error || '图片更新失败');
    }
  } finally {
    saving.value = false;
  }
};

const failureColumns: DataTableColumns<any> = [
  { key: 'name', title: '文件名', width: 200 },
  { key: 'error', title: '失败原因' }
];

const showHealth = computed(() => !!(userStore.config as any)?.ai?.enabled);

// 复制下拉：按非空副本动态提供各存储链接（绝对地址）
const copyFieldDefs: Array<{ key: string; label: string; get: (row: ImageRow) => string | undefined }> = [
  { key: 'main', label: '主文件', get: row => row.url },
  { key: 'original', label: '原图副本', get: row => row.originalUrl },
  { key: 'r2', label: 'R2 副本', get: row => row.r2Url },
  { key: 'telegram', label: 'Telegram 直链', get: row => row.telegramUrl },
  // 网页/链接导入的图片才会带 originUrl，上传图片无此字段，按非空自动隐藏
  { key: 'origin', label: '图片原始链接', get: row => row.originUrl },
  { key: 'sourcePage', label: '来源网页链接', get: row => row.sourcePageUrl }
];

const copyOptionsFor = (row: ImageRow) =>
  copyFieldDefs
    .filter(def => def.get(row))
    .map(def => ({ key: def.key, label: def.label }));

async function copyAbsolute(value?: string) {
  const text = resolveImageUrl(userStore.config?.site?.url, value);
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    window.$message?.success('链接已复制到剪贴板');
  } catch {
    window.$message?.error('复制失败, 请检查当前浏览器是否支持Clipboard.js');
  }
}

const handleCopySelect = (key: string, row: ImageRow) => {
  const def = copyFieldDefs.find(item => item.key === key);
  if (def) void copyAbsolute(def.get(row));
};

const columns = computed<DataTableColumns<ImageRow>>(() => {
  const cols: DataTableColumns<ImageRow> = [
    { type: 'selection', fixed: 'left' },
    {
      key: 'preview',
      title: '预览',
      fixed: 'left',
      width: 100,
      render: row =>
        row.mediaType === 'video'
          ? h('video', {
              class: 'preview-video',
              src: resolveImageUrl(userStore.config?.site?.url, row.url),
              preload: 'metadata',
              muted: true,
              playsinline: true
            })
          : h(AImage, {
              src: displayImageUrl(userStore.config?.site?.url, row.thumb || row.url, thumbWidth('small')) || previewChain(row)[0],
              fallback: previewChain(row)[0],
              preview: { src: previewChain(row)[0] },
              width: 72,
              height: 54,
              class: 'preview-img'
            })
    },
    { key: 'name', title: '文件名', width: 170 },
    { key: 'md5', title: 'MD5', width: 140 },
    { key: 'sha1', title: 'SHA-1', width: 140 },
    {
      key: 'size',
      title: '大小',
      width: 90,
      sorter: true,
      render: row => h('span', formatFileSize(row.size || 0))
    },
    {
      key: 'album',
      title: '相册',
      width: 130,
      render: row => h('span', row.album?.name || '独立图片')
    },
    {
      key: 'tags',
      title: '标签',
      minWidth: 140,
      render: row =>
        row.tags?.length
          ? h('div', { class: 'flex flex-wrap gap-4px' }, row.tags.map((tag: string) => h(NTag, { key: tag, size: 'small' }, { default: () => tag })))
          : h('span', { class: 'dim-text' }, '—')
    },
    {
      key: 'remarks',
      title: '备注',
      width: 150,
      render: row => h('span', row.remarks || '暂无备注')
    },
    {
      key: 'storage',
      title: '存储',
      minWidth: 150,
      render: row => {
        const badges = storageBadges(row);
        return badges.length
          ? h('div', { class: 'flex flex-wrap gap-4px' }, badges.map(b => h(NTag, { key: b.key, size: 'small', type: b.color === 'success' ? 'success' : b.color === 'error' ? 'error' : 'info' }, { default: () => b.label })))
          : h('span', { class: 'dim-text' }, '—');
      }
    },
    {
      key: 'mediaType',
      title: '媒体类型',
      width: 90,
      render: row =>
        h(
          NTag,
          { size: 'small', type: row.mediaType === 'video' ? 'warning' : 'info' },
          { default: () => (row.mediaType === 'video' ? '视频' : '图片') }
        )
    }
  ];

  if (showHealth.value) {
    cols.push(
      {
        key: 'safe',
        title: '健康状态',
        width: 110,
        render: row =>
          h(NTag, { size: 'small', type: tagTypeOf(imageHealthStatus[row.safe || '']?.color) }, {
            default: () => imageHealthStatus[row.safe || '']?.text
          })
      },
      {
        key: 'label',
        title: '检测结果',
        width: 110,
        render: row => {
          const check = imageCheckResult[row.label || ''];
          const text = check ? check.text : row.label;
          const color = check ? check.color : imageHealthStatus[row.safe || '']?.color;
          return h(NTag, { size: 'small', type: tagTypeOf(color) }, { default: () => text });
        }
      }
    );
  }

  cols.push(
    { key: 'filePath', title: '存储目录', width: 170, render: row => h('span', row.filePath || '') },
    {
      key: 'user',
      title: '上传者',
      width: 100,
      render: row => h('span', !row.user ? '游客' : row.user.username)
    },
    { key: 'ip', title: 'IP地址', width: 130 },
    {
      key: 'date',
      title: '上传时间',
      width: 150,
      sorter: true,
      render: row => h('span', formatDate(row.date))
    },
    {
      key: 'actions',
      title: '操作',
      fixed: 'right',
      width: 230,
      render: row =>
        h('div', { class: 'flex gap-4px' }, [
          h(
            NDropdown,
            {
              options: copyOptionsFor(row),
              trigger: 'click',
              onSelect: (key: string) => handleCopySelect(key, row)
            },
            { default: () => h(NButton, { text: true, type: 'primary' }, { default: () => '复制' }) }
          ),
          h(NButton, { text: true, type: 'primary', onClick: () => showEditModal(row) }, { default: () => '编辑' }),
          h(
            NButton,
            {
              text: true,
              type: 'primary',
              loading: pushNotionBusyId.value === row._id,
              onClick: () => handlePushNotion(row)
            },
            { default: () => '推Notion' }
          ),
          h(NButton, { text: true, type: 'error', onClick: () => handleDelete(row._id) }, { default: () => '删除' })
        ])
    }
  );

  return cols;
});

function tagTypeOf(color?: string): 'success' | 'error' | 'warning' | 'info' | 'default' {
  if (color === 'green') return 'success';
  if (color === 'red') return 'error';
  if (color === 'orange') return 'warning';
  return 'info';
}

onMounted(() => {
  fetchImages();
  fetchFacets();
});
</script>

<style scoped>
.images {
  padding: 20px;
  margin-bottom: 100px;
}

.header {
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0 10px;
}

.filter {
  margin-bottom: 10px;
}

.filter.search {
  width: 250px;
}

.filter.media {
  width: 130px;
}

.filter.tags {
  width: 200px;
}

.filter.album {
  width: 170px;
}

.filter.username {
  width: 150px;
}

.filter.range {
  width: 240px;
}

.batch-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.batch-hint {
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
}

.tabs {
  margin-bottom: 16px;
}

.view-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 12px;
}

.grid-card {
  border: 1px solid rgba(128, 128, 128, 0.25);
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  background: rgb(var(--container-bg-color));
}

.grid-card.selected {
  border-color: rgb(var(--primary-color));
}

.grid-thumb {
  position: relative;
  aspect-ratio: 1;
  background: rgba(128, 128, 128, 0.12);
}

.grid-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.grid-check {
  position: absolute;
  top: 6px;
  left: 6px;
  padding: 2px 4px;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.45);
}

.grid-meta {
  padding: 6px 8px;
}

.grid-name {
  display: block;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

.preview-img {
  border-radius: 4px;
  object-fit: cover;
}

.preview-video {
  width: 72px;
  height: 54px;
  object-fit: cover;
  border-radius: 4px;
  background: #000;
}

.dim-text {
  color: rgba(0, 0, 0, 0.25);
}

@media (min-width: 768px) and (max-width: 1199.98px) {
  .images {
    padding: 16px;
  }
}

@media (max-width: 767.98px) {
  .images {
    padding: 12px 10px;
  }

  .header .filter {
    width: 100%;
  }

  .pagination {
    justify-content: center;
    flex-wrap: wrap;
  }
}
</style>
