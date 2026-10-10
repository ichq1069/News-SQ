<template>
  <div class="storage-groups">
    <div class="header">
      <NButton type="primary" @click="showCreateModal">新建存储组</NButton>
    </div>
    <NSpin :show="loading">
      <NDataTable remote :columns="columns" :data="groups" :row-key="(row: GroupRow) => row._id" :scroll-x="980" size="small" />
    </NSpin>
    <p class="tips">
      存储组与权限相互独立：组只决定用户上传时使用的存储源，一组绑定一个启用中的存储源。游客、未分组用户与源失效时使用站点默认存储源；删除存储组后组内用户自动回到默认存储源。
    </p>

    <NModal v-model:show="modalVisible" preset="card" :title="editingId ? '编辑存储组' : '新建存储组'" class="w-520px">
      <NForm ref="formRef" :model="form" :rules="rules" label-placement="top">
        <NFormItem label="组名" path="name">
          <NInput v-model:value="form.name" placeholder="请输入存储组名称" />
        </NFormItem>
        <NFormItem label="绑定存储源" path="storageSourceId">
          <NSelect v-model:value="form.storageSourceId" placeholder="选择存储源" :options="sourceOptions" />
        </NFormItem>
        <NFormItem label="状态" path="enabled">
          <NSwitch v-model:value="form.enabled">
            <template #checked>启用</template>
            <template #unchecked>停用</template>
          </NSwitch>
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="modalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleSubmit">确定</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="tsx">
import { computed, h, onMounted, ref } from 'vue';
import { NButton, NTag } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate, imageStoreType } from '@/stores/formatDate';

interface GroupRow {
  _id: string;
  name: string;
  storageSourceId?: string;
  storageSourceName?: string;
  storageSourceType?: string;
  storageSourceEnabled?: boolean;
  enabled?: boolean;
  isDefault?: boolean;
  createdAt?: string;
}

interface StorageSource {
  id: string;
  name: string;
  type: string;
  enabled: boolean;
}

const groups = ref<GroupRow[]>([]);
const sources = ref<StorageSource[]>([]);
const loading = ref(false);
const saving = ref(false);
const modalVisible = ref(false);
const editingId = ref('');
const formRef = ref<FormInst | null>(null);
const form = ref({
  name: '',
  storageSourceId: '',
  enabled: true
});

const rules: FormRules = {
  name: [{ required: true, message: '请输入存储组名称', trigger: ['blur', 'input'] }],
  storageSourceId: [{ required: true, message: '请选择绑定存储源', trigger: ['change'] }]
};

const storageTypeLabel = (type?: string) => (type ? imageStoreType[type] || type : '');

const sourceOptions = computed(() =>
  sources.value.map(s => ({
    label: `${s.name}（${storageTypeLabel(s.type)}${s.enabled ? '' : '，已停用'}）`,
    value: s.id,
    disabled: !s.enabled
  }))
);

const columns: DataTableColumns<GroupRow> = [
  { key: 'name', title: '组名', width: 140 },
  {
    key: 'storageSourceName',
    title: '绑定存储源',
    width: 200,
    render: row =>
      h('span', `${row.storageSourceName || ''}${row.storageSourceType ? `（${storageTypeLabel(row.storageSourceType)}）` : ''}`)
  },
  {
    key: 'storageSourceEnabled',
    title: '存储源状态',
    width: 110,
    render: row =>
      !row.storageSourceType
        ? h(NTag, { type: 'error', size: 'small' }, { default: () => '源已删除' })
        : !row.storageSourceEnabled
          ? h(NTag, { type: 'warning', size: 'small' }, { default: () => '源已停用' })
          : h(NTag, { type: 'success', size: 'small' }, { default: () => '正常' })
  },
  {
    key: 'enabled',
    title: '状态',
    width: 80,
    render: row =>
      h(
        NTag,
        { type: row.enabled ? 'success' : 'error', size: 'small' },
        { default: () => (row.enabled ? '启用' : '停用') }
      )
  },
  {
    key: 'isDefault',
    title: '默认',
    width: 90,
    render: row =>
      row.isDefault ? h(NTag, { type: 'info', size: 'small' }, { default: () => '站点默认' }) : h('span', '-')
  },
  {
    key: 'createdAt',
    title: '创建时间',
    width: 150,
    sorter: true,
    render: row => h('span', formatDate(row.createdAt))
  },
  {
    key: 'actions',
    title: '操作',
    fixed: 'right',
    width: 200,
    render: row =>
      h('div', { class: 'flex gap-4px' }, [
        h(NButton, { text: true, type: 'primary', onClick: () => showEditModal(row) }, { default: () => '编辑' }),
        h(NButton, { text: true, type: row.enabled ? 'warning' : 'success', onClick: () => handleToggle(row) }, {
          default: () => (row.enabled ? '停用' : '启用')
        }),
        h(NButton, { text: true, type: 'error', onClick: () => handleDelete(row) }, { default: () => '删除' })
      ])
  }
];

const fetchGroups = async () => {
  loading.value = true;
  try {
    const { data } = await axios.get('/api/admin/storage-groups');
    groups.value = data;
  } catch {
    window.$message?.error('获取存储组列表失败');
  } finally {
    loading.value = false;
  }
};

const fetchSources = async () => {
  try {
    const { data } = await axios.post('/api/admin/config');
    sources.value = data.storage?.sources || [];
  } catch {
    window.$message?.error('获取存储源列表失败');
  }
};

const showCreateModal = () => {
  editingId.value = '';
  form.value = { name: '', storageSourceId: '', enabled: true };
  modalVisible.value = true;
  formRef.value?.restoreValidation();
};

const showEditModal = (row: GroupRow) => {
  editingId.value = row._id;
  form.value = {
    name: row.name,
    storageSourceId: row.storageSourceId || '',
    enabled: !!row.enabled
  };
  modalVisible.value = true;
  formRef.value?.restoreValidation();
};

const handleSubmit = async () => {
  try {
    await formRef.value?.validate();
  } catch {
    return;
  }

  saving.value = true;
  try {
    if (editingId.value) {
      const { data } = await axios.patch(`/api/admin/storage-groups/${editingId.value}`, form.value);
      window.$message?.success(data.message);
    } else {
      const { data } = await axios.post('/api/admin/storage-groups', form.value);
      window.$message?.success(data.message);
    }
    modalVisible.value = false;
    fetchGroups();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '保存存储组失败');
  } finally {
    saving.value = false;
  }
};

const handleToggle = async (row: GroupRow) => {
  try {
    const { data } = await axios.patch(`/api/admin/storage-groups/${row._id}`, { enabled: !row.enabled });
    window.$message?.success(data.message);
    fetchGroups();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const handleDelete = (row: GroupRow) => {
  window.$dialog?.warning({
    title: '确认删除',
    content: `确定要删除存储组 "${row.name}" 吗？组内用户将回到站点默认存储源。`,
    positiveText: '确定',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        const { data } = await axios.delete(`/api/admin/storage-groups/${row._id}`);
        window.$message?.success(data.message);
        fetchGroups();
      } catch (error: any) {
        window.$message?.error(error.response?.data?.error || '删除存储组失败');
      }
    }
  });
};

onMounted(() => {
  fetchGroups();
  fetchSources();
});
</script>

<style scoped>
.storage-groups {
  padding: 20px;
  margin-bottom: 100px;
}

.header {
  margin-bottom: 20px;
  display: flex;
  justify-content: flex-end;
}

.tips {
  margin-top: 16px;
  color: rgba(0, 0, 0, 0.45);
}

@media (min-width: 768px) and (max-width: 1199.98px) {
  .storage-groups {
    padding: 16px;
  }
}

@media (max-width: 767.98px) {
  .storage-groups {
    padding: 12px 10px;
  }

  .header {
    justify-content: stretch;
  }

  .header .n-button {
    width: 100%;
    min-height: 40px;
  }
}
</style>
