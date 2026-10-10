<template>
  <div class="albums">
    <div class="search-area">
      <NInput
        v-model:value="userName"
        clearable
        placeholder="输入用户名搜索"
        class="search-input"
        @update:value="onSearchChange"
        @keyup.enter="fetchAlbums"
      />
      <div class="name-group">
        <NSelect
          v-model:value="permission"
          :options="searchPermissionOptions"
          class="permission-select"
          @update:value="fetchAlbums"
        />
        <NInput
          v-model:value="name"
          clearable
          placeholder="输入相册名称"
          @update:value="onSearchChange"
          @keyup.enter="fetchAlbums"
        />
      </div>
      <NButton type="primary" @click="showCreateModal">新建相册</NButton>
      <NButton @click="showWebCreateModal">网页创建相册</NButton>
    </div>

    <NDataTable
      :columns="columns"
      :data="albums"
      :loading="loading"
      :row-key="(row: AlbumRow) => row._id"
      :scroll-x="980"
      size="small"
    />
    <div class="pagination">
      <NPagination
        v-model:page="current"
        v-model:page-size="limit"
        :item-count="total"
        show-size-picker
        :page-sizes="[10, 20, 50]"
        @update:page="fetchAlbums"
        @update:page-size="onPageSizeChange"
      />
    </div>

    <NModal
      v-model:show="modalVisible"
      preset="card"
      :title="modalType === 'create' ? '新建相册' : '编辑相册'"
      class="album-modal"
    >
      <NForm ref="formRef" :model="albumForm" :rules="formRules" label-placement="top">
        <NFormItem v-if="modalType === 'create'" label="用户" path="userId">
          <NSelect
            v-model:value="albumForm.userId"
            filterable
            clearable
            placeholder="请选择用户"
            :options="userOptions"
            :loading="userSearchLoading"
            @search="searchUser"
          />
        </NFormItem>
        <NFormItem label="相册名称" path="name">
          <NInput v-model:value="albumForm.name" placeholder="请输入相册名称" />
        </NFormItem>
        <NFormItem v-if="modalType === 'create' && webCreate" label="从网页获取名称">
          <div class="web-create-row">
            <NInput v-model:value="webCreateUrl" placeholder="输入网页地址，抓取标题作为相册名称" clearable />
            <NButton :loading="webTitleLoading" @click="fetchWebTitle">抓取标题</NButton>
          </div>
        </NFormItem>
        <NFormItem label="权限" path="permission">
          <NSelect v-model:value="albumForm.permission" :options="permissionOptions" />
        </NFormItem>
        <NFormItem
          v-if="albumForm.permission === 'restricted'"
          :label="modalType === 'edit' ? '访问密码（留空保持不变）' : '访问密码'"
        >
          <NInput
            v-model:value="albumForm.accessPassword"
            type="password"
            show-password-on="click"
            :placeholder="modalType === 'edit' ? '设置或修改访问密码，留空保持不变' : '私域访问密码（可选）'"
          />
          <div class="form-hint">访客可凭密码解锁，也可由相册主审批或加入白名单</div>
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="modalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleModalOk">确定</NButton>
        </NSpace>
      </template>
    </NModal>

    <AlbumWebImport
      v-model:open="webImport.open"
      :album-id="webImport.id"
      :album-name="webImport.name"
      :initial-url="webImport.initialUrl"
      :initial-data="webImport.initialData"
      @imported="fetchAlbums"
    />
  </div>
</template>

<script setup lang="tsx">
import { computed, h, onMounted, ref, reactive } from 'vue';
import { NButton, NTag, NSpace } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns, SelectOption } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate } from '@/stores/formatDate';
import { useUserStore } from '@/stores/user';
import AlbumWebImport from '@/components/AlbumWebImport.vue';
import qs from 'qs';

interface AlbumUser {
  _id: string;
  username: string;
}

interface AlbumRow {
  _id: string;
  name: string;
  user: AlbumUser;
  permission: string;
  imageCount: number;
  createdAt?: string;
  updatedAt?: string;
}

const message = useMessage();
const dialog = useDialog();
const userStore = useUserStore();

const albums = ref<AlbumRow[]>([]);
const loading = ref(false);
const saving = ref(false);
const modalVisible = ref(false);
const modalType = ref<'create' | 'edit'>('create');
const formRef = ref<FormInst | null>(null);
const userSearchLoading = ref(false);
const userOptions = ref<SelectOption[]>([]);

const userName = ref('');
const name = ref('');
const permission = ref<string | null>(null);

const current = ref(1);
const total = ref(0);
const limit = ref(10);

const albumForm = ref({
  _id: '',
  userId: null as string | null,
  name: '',
  permission: 'private',
  accessPassword: ''
});

const formRules: FormRules = {
  userId: [{ required: true, message: '请选择用户', trigger: ['change'] }],
  name: [{ required: true, message: '请输入相册名称', trigger: ['blur', 'input'] }],
  permission: [{ required: true, message: '请选择权限', trigger: ['change'] }]
};

const permissionOptions = [
  { label: '公开', value: 'public' },
  { label: '私有', value: 'private' },
  { label: '私域', value: 'restricted' }
];

const searchPermissionOptions = [{ label: '全部', value: '' }, ...permissionOptions];

const permissionLabel = (value: string) =>
  ({ public: '公开', private: '私有', restricted: '私域' } as Record<string, string>)[value] || value;

const webCreate = ref(false);
const webCreateUrl = ref('');
const webTitleLoading = ref(false);
const webFetchResult = ref<{ url: string; title: string; screenshot: string; images: unknown[] } | null>(null);
const webImport = reactive({ open: false, id: '', name: '', initialUrl: '', initialData: undefined as Record<string, any> | undefined });

const columns = computed<DataTableColumns<AlbumRow>>(() => [
  { title: '相册名称', key: 'name', minWidth: 140 },
  { title: '所属用户', key: 'user', minWidth: 100, render: row => row.user?.username || '' },
  {
    title: '权限',
    key: 'permission',
    minWidth: 80,
    render: row => {
      const color = row.permission === 'public' ? 'success' : row.permission === 'restricted' ? 'warning' : 'default';
      return h(NTag, { size: 'small', bordered: false, type: color as any }, () => permissionLabel(row.permission));
    }
  },
  { title: '图片数量', key: 'imageCount', minWidth: 90, sorter: (a, b) => a.imageCount - b.imageCount },
  { title: '创建时间', key: 'createdAt', minWidth: 150, render: row => formatDate(row.createdAt) },
  { title: '最后修改时间', key: 'updatedAt', minWidth: 150, render: row => formatDate(row.updatedAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    minWidth: 180,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => showEditModal(row) }, () => '编辑'),
        h(NButton, { size: 'tiny', quaternary: true, onClick: () => openWebImport(row) }, () => '网页导入'),
        h(
          NButton,
          { size: 'tiny', quaternary: true, type: 'error', onClick: () => showConfirm(row) },
          () => '删除'
        )
      ])
  }
]);

const onSearchChange = () => {
  if (!userName.value && !name.value) fetchAlbums();
};

const onPageSizeChange = () => {
  current.value = 1;
  fetchAlbums();
};

const fetchAlbums = async () => {
  loading.value = true;
  try {
    const { data } = await axios.post('/api/admin/albums', qs.stringify({
      page: current.value,
      limit: limit.value,
      name: name.value,
      username: userName.value,
      permission: permission.value || ''
    }));
    albums.value = data.albums || [];
    total.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取相册列表失败');
  } finally {
    loading.value = false;
  }
};

const searchUser = async (value: string) => {
  if (!value) return;
  userSearchLoading.value = true;
  try {
    const { data } = await axios.post('/api/admin/users/search', qs.stringify({ username: value }));
    userOptions.value = (data.users || []).map((u: AlbumUser) => ({ label: u.username, value: u._id }));
  } catch (error: any) {
    message.error(error?.response?.data?.error || '搜索用户失败');
  } finally {
    userSearchLoading.value = false;
  }
};

const showCreateModal = () => {
  modalType.value = 'create';
  webCreate.value = false;
  webCreateUrl.value = '';
  webFetchResult.value = null;
  albumForm.value = { _id: '', userId: null, name: '', permission: 'private', accessPassword: '' };
  userOptions.value = [];
  modalVisible.value = true;
};

const showWebCreateModal = () => {
  showCreateModal();
  webCreate.value = true;
};

const fetchWebTitle = async () => {
  const u = webCreateUrl.value.trim();
  if (!/^https?:\/\//i.test(u)) {
    message.warning('请输入以 http:// 或 https:// 开头的网页地址');
    return;
  }
  webTitleLoading.value = true;
  webFetchResult.value = null;
  try {
    const resp = await fetch('/api/parse/browser', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
      },
      body: JSON.stringify({ url: u, screenshot: true, extractImages: true })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      message.error(data.error || '抓取失败');
      return;
    }
    webFetchResult.value = { url: u, title: data.title || '', screenshot: data.screenshot || '', images: data.images || [] };
    let title = (data.title || '').trim();
    if (!title) {
      try { title = new URL(u).hostname; } catch { title = ''; }
    }
    if (!title) {
      message.warning('未取到标题，可手动填写');
      return;
    }
    albumForm.value.name = title.slice(0, 100);
    message.success(`已填入网页标题，抓到 ${webFetchResult.value.images.length} 张图片`);
  } catch (e: any) {
    message.error(e?.message || '抓取失败');
  } finally {
    webTitleLoading.value = false;
  }
};

const openWebImport = (row: AlbumRow) => {
  webImport.id = row._id;
  webImport.name = row.name;
  webImport.initialUrl = '';
  webImport.initialData = undefined;
  webImport.open = true;
};

const showEditModal = (record: AlbumRow) => {
  modalType.value = 'edit';
  webCreate.value = false;
  albumForm.value = {
    _id: record._id,
    userId: record.user?._id || null,
    name: record.name,
    permission: record.permission,
    accessPassword: ''
  };
  userOptions.value = record.user ? [{ label: record.user.username, value: record.user._id }] : [];
  modalVisible.value = true;
};

const handleModalOk = async () => {
  try {
    await formRef.value?.validate();
  } catch {
    return;
  }
  const payload: Record<string, unknown> = {
    name: albumForm.value.name,
    permission: albumForm.value.permission
  };
  if (albumForm.value.permission === 'restricted' && albumForm.value.accessPassword) {
    payload.accessPassword = albumForm.value.accessPassword;
  }
  if (modalType.value === 'create') {
    payload.userId = albumForm.value.userId;
  }
  saving.value = true;
  try {
    if (modalType.value === 'create') {
      const { data: dupData } = await axios.post('/api/admin/albums', qs.stringify({
        page: 1, limit: 50, name: albumForm.value.name
      }));
      const dup = (dupData.albums || []).find(
        (a: AlbumRow) => a.name === albumForm.value.name && a.user?._id === albumForm.value.userId
      );
      if (dup) {
        message.error('该用户下已存在同名相册');
        return;
      }
      const { data: created } = await axios.post('/api/admin/albums/new', payload);
      message.success('创建相册成功');
      modalVisible.value = false;
      fetchAlbums();
      if (webCreate.value && created?.album?._id) {
        webImport.id = created.album._id;
        webImport.name = created.album.name;
        webImport.initialUrl = webCreateUrl.value.trim();
        webImport.initialData =
          webFetchResult.value && webFetchResult.value.url === webImport.initialUrl ? webFetchResult.value : undefined;
        webImport.open = true;
      }
    } else {
      await axios.put(`/api/admin/albums/${albumForm.value._id}`, payload);
      message.success('更新相册成功');
      modalVisible.value = false;
      fetchAlbums();
    }
  } catch (error: any) {
    message.error(error?.response?.data?.error || '操作失败');
  } finally {
    saving.value = false;
  }
};

const handleDelete = async (record: AlbumRow) => {
  try {
    await axios.delete(`/api/admin/albums/${record._id}`);
    message.success('删除相册成功');
    fetchAlbums();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '删除失败');
  }
};

const showConfirm = (record: AlbumRow) => {
  dialog.warning({
    title: '确定要删除这个相册吗？',
    content: '删除相册不会删除相册内的图片的实际文件',
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: () => handleDelete(record)
  });
};

onMounted(fetchAlbums);
</script>

<style scoped>
.albums {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.search-area {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: flex-end;
  align-items: center;
}

.search-input {
  width: 220px;
}

.name-group {
  display: flex;
  gap: 8px;
}

.permission-select {
  width: 110px;
}

.name-group :deep(.n-input) {
  width: 200px;
}

.form-hint {
  font-size: 12px;
  color: #999;
  margin-top: 4px;
}

.web-create-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.pagination {
  display: flex;
  justify-content: flex-end;
}
</style>
