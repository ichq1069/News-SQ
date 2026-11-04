<template>
  <div class="invite-codes">
    <AdminPageHeader
      eyebrow="ACCESS"
      title="邀请码管理"
      description="注册邀请码的生成、导出与使用记录"
    />
    <div class="header">
      <NButton type="primary" @click="showGenerateModal">生成邀请码</NButton>
      <NButton :disabled="!codes.length" @click="handleExport">导出邀请码</NButton>
    </div>
    <NDataTable
      :columns="columns"
      :data="codes"
      :loading="loading"
      :row-key="(row: CodeRow) => row._id"
      :scroll-x="760"
      size="small"
    />
    <div class="pagination">
      <NPagination
        v-model:page="current"
        v-model:page-size="pageSize"
        :item-count="total"
        show-size-picker
        :page-sizes="[10, 20, 50]"
        @update:page="fetchCodes"
        @update:page-size="onPageSizeChange"
      />
    </div>

    <NModal v-model:show="generateModalVisible" preset="card" title="生成邀请码" style="width: 420px">
      <NForm ref="generateFormRef" :model="generateForm" :rules="formRules" label-placement="top">
        <NFormItem label="生成数量" path="count">
          <NInputNumber v-model:value="generateForm.count" :min="1" :max="100" placeholder="请输入生成数量" style="width: 100%" />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="generateModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="generating" @click="handleGenerate">确定</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { h, ref, computed, onMounted } from 'vue';
import { NButton, NTag, NSpace } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import axios from '@/stores/axios';
import AdminPageHeader from '@/components/common/admin-page-header.vue';
import { formatDate } from '@/stores/formatDate';
import qs from 'qs';

interface CodeRow {
  _id: string;
  code: string;
  status: string;
  usedBy?: { username?: string } | null;
  usedAt?: string | null;
  createdAt?: string;
}

const message = useMessage();
const dialog = useDialog();

const codes = ref<CodeRow[]>([]);
const loading = ref(false);
const current = ref(1);
const pageSize = ref(10);
const total = ref(0);

const generateModalVisible = ref(false);
const generating = ref(false);
const generateFormRef = ref<FormInst | null>(null);
const generateForm = ref({ count: 1 });

const formRules: FormRules = {
  count: [
    { required: true, type: 'number', message: '请输入生成数量', trigger: ['blur', 'input'] },
    {
      validator: (_rule, value: number) => (value >= 1 && value <= 100) || new Error('数量应在1-100之间'),
      trigger: ['blur', 'change']
    }
  ]
};

const columns = computed<DataTableColumns<CodeRow>>(() => [
  { title: '邀请码', key: 'code', minWidth: 180 },
  {
    title: '状态',
    key: 'status',
    width: 100,
    render: row =>
      h(
        NTag,
        { size: 'small', bordered: false, type: row.status === 'unused' ? 'success' : 'info' },
        () => (row.status === 'unused' ? '未使用' : '已使用')
      )
  },
  { title: '使用人', key: 'usedBy', width: 130, render: row => row.usedBy?.username || '-' },
  { title: '使用时间', key: 'usedAt', width: 170, render: row => (row.usedAt ? formatDate(row.usedAt) : '-') },
  { title: '生成时间', key: 'createdAt', width: 170, render: row => formatDate(row.createdAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 90,
    render: row =>
      h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => handleDeleteCode(row) }, () => '删除')
  }
]);

const fetchCodes = async () => {
  loading.value = true;
  try {
    const { data } = await axios.post('/api/admin/invite-codes', qs.stringify({
      page: current.value,
      limit: pageSize.value
    }));
    total.value = data.total || 0;
    codes.value = data.codes || [];
  } catch {
    message.error('获取邀请码列表失败');
  } finally {
    loading.value = false;
  }
};

const onPageSizeChange = () => {
  current.value = 1;
  fetchCodes();
};

const showGenerateModal = () => {
  generateForm.value = { count: 1 };
  generateModalVisible.value = true;
};

const handleGenerate = async () => {
  try {
    await generateFormRef.value?.validate();
  } catch {
    return;
  }
  generating.value = true;
  try {
    await axios.post('/api/admin/invite-codes/generate', generateForm.value);
    message.success('邀请码生成成功');
    generateModalVisible.value = false;
    fetchCodes();
  } catch (error: any) {
    if (error.response?.data?.error) {
      message.error(error.response.data.error);
    } else {
      message.error('生成邀请码失败');
    }
  } finally {
    generating.value = false;
  }
};

const handleExport = async () => {
  try {
    const response = await axios.get('/api/admin/invite-codes/export', { responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'invite-codes.csv');
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  } catch {
    message.error('导出邀请码失败');
  }
};

const handleDeleteCode = (record: CodeRow) => {
  dialog.warning({
    title: '确认删除',
    content: `确定要删除邀请码 "${record.code}" 吗？`,
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/admin/invite-codes/${record._id}`);
        message.success('邀请码已删除');
        fetchCodes();
      } catch (error: any) {
        message.error(error?.response?.data?.error || '删除失败');
      }
    }
  });
};

onMounted(fetchCodes);
</script>

<style scoped>
.invite-codes {
  padding: 20px;
}

.header {
  margin-bottom: 20px;
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}
</style>
