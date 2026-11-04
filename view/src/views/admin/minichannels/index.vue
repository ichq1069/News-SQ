<template>
  <div class="mc-page">
    <NCard class="mc-card" size="small" title="新增小程序渠道码">
      <div class="mc-form">
        <NInput v-model:value="form.name" class="mc-name" clearable placeholder="渠道名称，如 抖音主页" />
        <NInput v-model:value="form.channel" class="mc-code" clearable placeholder="渠道标识（字母/数字/_/-）" />
        <NSelect v-model:value="form.code_type" class="mc-type" :options="typeOptions" />
        <NSelect
          v-if="form.code_type !== 'official'"
          v-model:value="form.page"
          class="mc-page-path"
          :options="pageOptions"
          filterable
          tag
          clearable
          placeholder="落地页面，默认 pages/index/index"
        />
        <NButton type="primary" :loading="creating" @click="createChannel">创建渠道码</NButton>
      </div>
      <div class="mc-hint">
        自动：优先创建公众号带参二维码，公众号无接口权限时自动回退为小程序码。小程序码会携带渠道标识，用户扫码进入小程序后可继续完成相册解锁。
      </div>
    </NCard>

    <NCard class="mc-card" size="small" title="渠道码列表">
      <NDataTable :columns="columns" :data="rows" :loading="loading" :pagination="false" size="small" />
    </NCard>

    <NModal v-model:show="editOpen" preset="card" title="编辑渠道码" class="mc-modal">
      <NForm label-placement="top">
        <NFormItem label="名称">
          <NInput v-model:value="edit.name" maxlength="64" />
        </NFormItem>
        <NFormItem label="二维码图">
          <NInput v-model:value="edit.qr_url" maxlength="2048" placeholder="留空自动生成，可替换为自定义图片链接" />
        </NFormItem>
        <NFormItem label="启用状态">
          <NSwitch v-model:value="edit.enabled" />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="editOpen = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="saveEdit">保存</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { h, onMounted, reactive, ref } from 'vue';
import { NButton, NCard, NDataTable, NForm, NFormItem, NImage, NInput, NModal, NSelect, NSpace, NSwitch, NTag, useMessage } from 'naive-ui';
import type { DataTableColumns } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate } from '@/stores/formatDate';

interface ChannelRow {
  id: number;
  name: string;
  channel: string;
  accountName: string;
  enabled: boolean;
  scanCount: number;
  subscribeCount: number;
  todayScan: number;
  qrUrl: string;
  codeType: string;
  page: string;
  createdAt: string;
}

const message = useMessage();
const loading = ref(false);
const creating = ref(false);
const saving = ref(false);
const rows = ref<ChannelRow[]>([]);
const editOpen = ref(false);

const form = reactive({
  name: '',
  channel: '',
  code_type: 'auto',
  page: ''
});

const edit = reactive({
  id: 0,
  name: '',
  qr_url: '',
  enabled: true
});

const typeOptions = [
  { label: '自动', value: 'auto' },
  { label: '公众号码', value: 'official' },
  { label: '小程序码', value: 'miniprogram' }
];

const pageOptions = [
  { label: '首页', value: 'pages/index/index' },
  { label: '相册列表', value: 'pages/albums/albums' },
  { label: '积分商城', value: 'pages/point-shop/point-shop' },
  { label: '任务中心', value: 'pages/tasks/tasks' },
  { label: '我的', value: 'pages/mine/mine' }
];

const typeLabel = (value: string) => {
  if (value === 'miniprogram') return '小程序码';
  if (value === 'manual') return '自定义图片';
  return '公众号码';
};

const typeTag = (value: string) => (value === 'miniprogram' ? 'info' : value === 'manual' ? 'warning' : 'success');

const loadChannels = async () => {
  loading.value = true;
  try {
    const { data } = await axios.get('/api/admin/mini-channels');
    rows.value = data.qrcodes || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载渠道码失败');
  } finally {
    loading.value = false;
  }
};

const createChannel = async () => {
  if (!form.channel.trim()) {
    message.warning('请填写渠道标识');
    return;
  }
  creating.value = true;
  try {
    await axios.post('/api/admin/mini-channels', {
      name: form.name.trim(),
      channel: form.channel.trim(),
      code_type: form.code_type,
      page: form.page.trim()
    });
    message.success('渠道码已创建');
    form.name = '';
    form.channel = '';
    form.page = '';
    await loadChannels();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '创建渠道码失败');
  } finally {
    creating.value = false;
  }
};

const openEdit = (row: ChannelRow) => {
  edit.id = row.id;
  edit.name = row.name;
  edit.qr_url = row.qrUrl;
  edit.enabled = row.enabled;
  editOpen.value = true;
};

const saveEdit = async () => {
  saving.value = true;
  try {
    await axios.put(`/api/admin/mini-channels/${edit.id}`, {
      name: edit.name,
      qr_url: edit.qr_url,
      enabled: edit.enabled
    });
    message.success('已保存');
    editOpen.value = false;
    await loadChannels();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '保存失败');
  } finally {
    saving.value = false;
  }
};

const toggleEnabled = async (row: ChannelRow, enabled: boolean) => {
  row.enabled = enabled;
  try {
    await axios.put(`/api/admin/mini-channels/${row.id}`, { enabled });
    message.success(enabled ? '已启用' : '已停用');
  } catch (error: any) {
    row.enabled = !enabled;
    message.error(error?.response?.data?.error || '操作失败');
  }
};

const columns: DataTableColumns<ChannelRow> = [
  {
    title: '二维码',
    key: 'qrUrl',
    width: 84,
    render: row =>
      row.qrUrl
        ? h(NImage, { src: row.qrUrl, width: 56, height: 56, objectFit: 'contain', previewDisabled: false })
        : h('span', { class: 'mc-muted' }, '-')
  },
  { title: '名称', key: 'name', minWidth: 130 },
  { title: '渠道标识', key: 'channel', minWidth: 120 },
  {
    title: '类型',
    key: 'codeType',
    width: 110,
    render: row => h(NTag, { size: 'small', type: typeTag(row.codeType) }, { default: () => typeLabel(row.codeType) })
  },
  { title: '公众号', key: 'accountName', minWidth: 120, render: row => row.accountName || '-' },
  { title: '落地页面', key: 'page', minWidth: 160, render: row => row.page || 'pages/index/index' },
  {
    title: '扫码 / 关注 / 今日',
    key: 'scanCount',
    width: 160,
    render: row => `${row.scanCount || 0} / ${row.subscribeCount || 0} / ${row.todayScan || 0}`
  },
  {
    title: '状态',
    key: 'enabled',
    width: 90,
    render: row =>
      h(NSwitch, {
        size: 'small',
        value: row.enabled,
        'onUpdate:value': (value: boolean) => toggleEnabled(row, value)
      })
  },
  { title: '创建时间', key: 'createdAt', width: 160, render: row => (row.createdAt ? formatDate(row.createdAt) : '-') },
  {
    title: '操作',
    key: 'actions',
    width: 90,
    render: row => h(NButton, { size: 'tiny', onClick: () => openEdit(row) }, { default: () => '编辑' })
  }
];

onMounted(loadChannels);
</script>

<style scoped>
.mc-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.mc-form {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.mc-name {
  width: 180px;
}

.mc-code {
  width: 220px;
}

.mc-type {
  width: 150px;
}

.mc-page-path {
  width: 240px;
}

.mc-hint {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--stb-text-3);
}

.mc-muted {
  color: var(--stb-text-3);
}
</style>
