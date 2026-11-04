<template>
  <div class="users">
    <AdminPageHeader
      eyebrow="ACCOUNTS"
      title="用户管理"
      description="注册用户、权限与存储配额"
    />
    <div class="header">
      <NInput v-model:value="userName" clearable placeholder="输入用户名搜索" class="search-input" @update:value="fetchUsers" />
      <NButton type="primary" @click="showCreateModal">创建用户</NButton>
    </div>
    <NSpin :show="loading">
      <NDataTable
        remote
        :columns="columns"
        :data="users"
        :row-key="(row: UserRow) => row._id"
        :scroll-x="1100"
        size="small"
      />
    </NSpin>
    <div class="pagination">
      <NPagination
        v-model:page="current"
        :page-count="totalPages"
        :page-size="pageSize"
        show-size-picker
        :page-sizes="[10, 20, 50]"
        @update:page="fetchUsers"
        @update:page-size="handlePageSizeChange"
      />
    </div>

    <NModal v-model:show="createModalVisible" preset="card" title="创建用户" class="w-520px">
      <NForm ref="createFormRef" :model="createForm" :rules="createRules" label-placement="top">
        <NFormItem label="用户名" path="username">
          <NInput v-model:value="createForm.username" placeholder="请输入用户名" />
        </NFormItem>
        <NFormItem label="邮箱" path="email">
          <NInput v-model:value="createForm.email" placeholder="请输入邮箱" />
        </NFormItem>
        <NFormItem label="密码" path="password">
          <NInput v-model:value="createForm.password" type="password" show-password-on="click" placeholder="请输入密码" />
        </NFormItem>
        <NFormItem label="权限" path="role">
          <NSelect v-model:value="createForm.role" :options="roleOptions" />
        </NFormItem>
        <NFormItem label="存储组" path="storageGroupId">
          <NSelect
            v-model:value="createForm.storageGroupId"
            clearable
            placeholder="不分配则使用默认存储源"
            :options="storageGroupOptions"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="createModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleCreate">确定</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="editModalVisible" preset="card" title="编辑用户" class="w-520px">
      <NForm ref="editFormRef" :model="editForm" :rules="editRules" label-placement="top">
        <NFormItem label="用户名" path="username">
          <NInput v-model:value="editForm.username" placeholder="请输入用户名" />
        </NFormItem>
        <NFormItem label="邮箱" path="email">
          <NInput v-model:value="editForm.email" placeholder="请输入邮箱" />
        </NFormItem>
        <NFormItem label="权限" path="role">
          <NSelect v-model:value="editForm.role" :disabled="editForm.founder" :options="roleOptions" />
        </NFormItem>
        <NFormItem label="状态" path="status">
          <NSelect v-model:value="editForm.status" :disabled="editForm.founder" :options="statusOptions" />
        </NFormItem>
        <NFormItem label="存储组" path="storageGroupId">
          <NSelect
            v-model:value="editForm.storageGroupId"
            clearable
            placeholder="不分配则使用默认存储源"
            :options="storageGroupOptions"
          />
        </NFormItem>
        <NFormItem label="新密码" path="password">
          <NInput
            v-model:value="editForm.password"
            type="password"
            show-password-on="click"
            placeholder="留空则不修改密码"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="editModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleUpdate">确定</NButton>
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
import AdminPageHeader from '@/components/common/admin-page-header.vue';
import { formatDate } from '@/stores/formatDate';
import qs from 'qs';

interface UserRow {
  _id: string;
  username: string;
  email?: string;
  role: string;
  status?: string;
  founder?: boolean;
  storageGroupId?: string;
  ip?: { ipv4?: string; ipv6?: string };
  createdAt?: string;
  lastLogin?: string;
}

interface StorageGroupRow {
  _id: string;
  name: string;
}

const users = ref<UserRow[]>([]);
const loading = ref(false);
const saving = ref(false);
const current = ref(1);
const pageSize = ref(10);
const total = ref(0);

const userName = ref('');
const storageGroups = ref<StorageGroupRow[]>([]);

const createModalVisible = ref(false);
const createFormRef = ref<FormInst | null>(null);
const createForm = ref({
  username: '',
  email: '',
  password: '',
  role: 'user',
  storageGroupId: ''
});

const editModalVisible = ref(false);
const editFormRef = ref<FormInst | null>(null);
const editForm = ref({
  _id: '',
  username: '',
  email: '',
  role: '',
  status: '',
  storageGroupId: '',
  founder: false,
  password: ''
});

const roleOptions = [
  { label: '用户', value: 'user' },
  { label: '管理员', value: 'admin' }
];

const statusOptions = [
  { label: '正常', value: 'active' },
  { label: '封号', value: 'disabled' }
];

const storageGroupOptions = computed(() =>
  storageGroups.value.map(g => ({ label: g.name, value: g._id }))
);

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)));

const usernameValidator = (_rule: unknown, value: string) => {
  if (!value) return new Error('请输入用户名');
  if (value.length < 3 || value.length > 20) return new Error('用户名长度应在3-20个字符之间');
  return true;
};

const emailValidator = (_rule: unknown, value: string) => {
  if (!value) return new Error('请输入邮箱');
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return new Error('请输入正确的邮箱格式');
  return true;
};

const createRules: FormRules = {
  username: [{ required: true, validator: usernameValidator, trigger: ['blur', 'input'] }],
  email: [{ required: true, validator: emailValidator, trigger: ['blur', 'input'] }],
  password: [
    { required: true, message: '请输入密码', trigger: ['blur', 'input'] },
    {
      validator: (_rule, value: string) => (value && value.length >= 6) || new Error('密码长度不能小于6个字符'),
      trigger: ['blur', 'input']
    }
  ],
  role: [{ required: true, message: '请选择角色', trigger: ['change'] }]
};

const editRules: FormRules = {
  username: [{ required: true, validator: usernameValidator, trigger: ['blur', 'input'] }],
  email: [{ required: true, validator: emailValidator, trigger: ['blur', 'input'] }],
  role: [{ required: true, message: '请选择角色', trigger: ['change'] }],
  status: [{ required: true, message: '请选择状态', trigger: ['change'] }],
  password: [
    {
      validator: (_rule, value: string) => (!value || value.length >= 6) || new Error('密码长度不能小于6个字符'),
      trigger: ['blur', 'input']
    }
  ]
};

const storageGroupName = (id?: string) => {
  if (!id) return '默认';
  return storageGroups.value.find(g => g._id === id)?.name || '（存储组已删除）';
};

const columns = computed<DataTableColumns<UserRow>>(() => [
  { key: 'username', title: '用户名', fixed: 'left', width: 120 },
  {
    key: 'ip',
    title: 'IP地址',
    width: 130,
    render: row => h('span', row.ip?.ipv4 || row.ip?.ipv6 || '')
  },
  { key: 'email', title: '注册邮箱', width: 170 },
  {
    key: 'role',
    title: '角色',
    width: 90,
    render: row => h('span', row.role === 'admin' ? '管理员' : '注册用户')
  },
  {
    key: 'storageGroupId',
    title: '存储组',
    width: 120,
    render: row => h('span', storageGroupName(row.storageGroupId))
  },
  {
    key: 'status',
    title: '状态',
    width: 80,
    render: row =>
      h(
        NTag,
        { type: row.status === 'active' ? 'success' : 'error', size: 'small' },
        { default: () => (row.status === 'active' ? '正常' : '封号') }
      )
  },
  {
    key: 'createdAt',
    title: '注册时间',
    width: 150,
    sorter: true,
    render: row => h('span', formatDate(row.createdAt))
  },
  {
    key: 'lastLogin',
    title: '最后登录',
    width: 150,
    sorter: true,
    render: row => h('span', formatDate(row.lastLogin))
  },
  {
    key: 'actions',
    title: '操作',
    fixed: 'right',
    width: 130,
    render: row =>
      h('div', { class: 'flex gap-4px' }, [
        h(
          NButton,
          { text: true, type: 'primary', onClick: () => showEditModal(row) },
          { default: () => '编辑' }
        ),
        h(
          NButton,
          {
            text: true,
            type: 'error',
            disabled: !!row.founder,
            onClick: () => handleDeleteOne(row)
          },
          { default: () => '删除' }
        )
      ])
  }
]);

const fetchUsers = async () => {
  loading.value = true;
  users.value = [];
  try {
    const { data } = await axios.post(
      '/api/admin/users',
      qs.stringify({
        page: current.value,
        limit: pageSize.value,
        username: userName.value
      })
    );
    total.value = data.total;
    users.value.push(...data.users);
  } catch {
    window.$message?.error('获取用户列表失败');
  } finally {
    loading.value = false;
  }
};

const fetchStorageGroups = async () => {
  try {
    const { data } = await axios.get('/api/admin/storage-groups');
    storageGroups.value = data;
  } catch {
    window.$message?.error('获取存储组列表失败');
  }
};

const handlePageSizeChange = (size: number) => {
  pageSize.value = size;
  current.value = 1;
  fetchUsers();
};

const handleDeleteOne = async (record: UserRow) => {
  if (record.founder) {
    window.$message?.error('无法删除创始人账号');
    return;
  }
  window.$dialog?.warning({
    title: '确认删除',
    content: `确定要删除用户 "${record.username}" 的账号吗？`,
    positiveText: '确定',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        await axios.delete(`/api/admin/users/${record._id}`);
        window.$message?.success('该账号已删除');
        fetchUsers();
      } catch (error: any) {
        window.$message?.error(error?.response?.data?.error || '删除失败');
      }
    }
  });
};

const showCreateModal = () => {
  createForm.value = {
    username: '',
    email: '',
    password: '',
    role: 'user',
    storageGroupId: ''
  };
  createModalVisible.value = true;
  createFormRef.value?.restoreValidation();
};

const handleCreate = async () => {
  try {
    await createFormRef.value?.validate();
  } catch {
    return;
  }

  saving.value = true;
  try {
    await axios.post('/api/admin/users/create', createForm.value);
    window.$message?.success('用户创建成功');
    createModalVisible.value = false;
    fetchUsers();
  } catch (error: any) {
    window.$message?.error(error?.response?.data?.error || '创建用户失败');
  } finally {
    saving.value = false;
  }
};

const showEditModal = (record: UserRow) => {
  editForm.value = {
    _id: record._id,
    username: record.username,
    email: record.email || '',
    role: record.role,
    status: record.status || 'active',
    storageGroupId: record.storageGroupId || '',
    founder: !!record.founder,
    password: ''
  };
  editModalVisible.value = true;
  editFormRef.value?.restoreValidation();
};

const handleUpdate = async () => {
  try {
    await editFormRef.value?.validate();
  } catch {
    return;
  }

  saving.value = true;
  try {
    const userId = editForm.value._id;
    const updates: Record<string, unknown> = {
      username: editForm.value.username,
      email: editForm.value.email,
      role: editForm.value.role,
      status: editForm.value.status,
      storageGroupId: editForm.value.storageGroupId
    };
    if (editForm.value.password) {
      updates.password = editForm.value.password;
    }
    if (editForm.value.founder) {
      delete updates.role;
      delete updates.status;
    }
    await axios.patch(`/api/admin/users/${userId}`, updates);
    window.$message?.success('用户数据更新成功');
    editModalVisible.value = false;
    fetchUsers();
  } catch (error: any) {
    window.$message?.error(error?.response?.data?.error || '用户数据更新失败');
  } finally {
    saving.value = false;
  }
};

onMounted(() => {
  fetchUsers();
  fetchStorageGroups();
});
</script>

<style scoped>
.users {
  padding: 20px;
  margin-bottom: 100px;
}

.header {
  margin-bottom: 20px;
  display: flex;
  justify-content: flex-end;
}

.search-input {
  width: 200px;
  margin-right: 10px;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

@media (min-width: 768px) and (max-width: 1199.98px) {
  .users {
    padding: 16px;
  }
}

@media (max-width: 767.98px) {
  .users {
    padding: 12px 10px;
  }

  .header {
    justify-content: stretch;
    flex-wrap: wrap;
    gap: 8px;
  }

  .header .search-input {
    width: 100%;
    margin-right: 0;
  }

  .header .n-button {
    width: 100%;
    min-height: 40px;
  }

  .pagination {
    justify-content: center;
    flex-wrap: wrap;
  }
}
</style>
