<template>
  <div class="albums">
    <NTabs v-model:value="activeTab" type="line" class="album-tabs">
      <NTabPane name="list" tab="相册列表">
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
      </NTabPane>

      <NTabPane name="users" tab="相册用户">
        <div class="users-toolbar">
          <NSelect
            v-model:value="selectedAlbumId"
            filterable
            clearable
            class="album-select"
            placeholder="选择相册，管理其私域白名单成员"
            :options="albumOptions"
            @update:value="loadWhitelist"
          />
        </div>
        <template v-if="selectedAlbumId">
          <div class="whitelist-add">
            <NInput
              v-model:value="whitelistUsername"
              clearable
              placeholder="输入用户名，加入该相册白名单"
              @keyup.enter="addWhitelist"
            />
            <NButton type="primary" :loading="whitelistSaving" @click="addWhitelist">加入白名单</NButton>
          </div>
          <NDataTable
            :columns="whitelistColumns"
            :data="whitelistRows"
            :loading="whitelistLoading"
            :row-key="(row: WhitelistRow) => row._id"
            size="small"
          />
          <p class="form-hint">白名单仅对私域相册生效；用户加入白名单后，其待审批的访问申请会自动通过。</p>
        </template>
        <NEmpty v-else description="请先选择一个相册" style="margin-top: 24px;" />
      </NTabPane>

      <NTabPane name="review" tab="审核">
        <div class="review-section">
          <div class="review-head">
            <span class="section-subtitle">游客上传审核</span>
            <NSelect
              v-model:value="uploadStatus"
              class="status-select"
              :options="reviewStatusOptions"
              @update:value="onUploadStatusChange"
            />
          </div>
          <NDataTable
            :columns="uploadColumns"
            :data="uploadRows"
            :loading="uploadLoading"
            :row-key="(row: TouristImageRow) => row._id"
            :scroll-x="920"
            size="small"
          />
          <div class="pagination">
            <NPagination
              v-model:page="uploadPage"
              v-model:page-size="uploadLimit"
              :item-count="uploadTotal"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchUploads"
              @update:page-size="onUploadPageSizeChange"
            />
          </div>
        </div>

        <div class="review-section">
          <div class="review-head">
            <span class="section-subtitle">访问申请审批</span>
            <NSelect
              v-model:value="requestStatus"
              class="status-select"
              :options="reviewStatusOptions"
              @update:value="onRequestStatusChange"
            />
          </div>
          <NDataTable
            :columns="requestColumns"
            :data="requestRows"
            :loading="requestLoading"
            :row-key="(row: AccessRequestRow) => row._id"
            :scroll-x="860"
            size="small"
          />
          <div class="pagination">
            <NPagination
              v-model:page="requestPage"
              v-model:page-size="requestLimit"
              :item-count="requestTotal"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchRequests"
              @update:page-size="onRequestPageSizeChange"
            />
          </div>
        </div>
      </NTabPane>
    </NTabs>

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

    <NModal v-model:show="rejectVisible" preset="card" title="拒绝游客上传" class="album-modal">
      <NForm label-placement="top">
        <NFormItem label="拒绝原因（可选，将邮件通知上传者）">
          <NInput
            v-model:value="rejectReason"
            type="textarea"
            :rows="3"
            placeholder="填写拒绝原因，例如：内容不符合相册主题"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="rejectVisible = false">取消</NButton>
          <NButton
            type="primary"
            :loading="rejectTarget !== null && actingId === rejectTarget._id"
            @click="confirmReject"
          >
            确认拒绝
          </NButton>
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
import { computed, h, onMounted, ref, reactive, watch } from 'vue';
import { NButton, NTag, NSpace } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns, SelectOption } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate, resolveImageUrl } from '@/stores/formatDate';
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

// ===== 页签：相册列表 / 相册用户 / 审核 =====
const activeTab = ref<'list' | 'users' | 'review'>('list');

// ---- 相册用户（私域白名单） ----
interface WhitelistRow {
  _id: string;
  username: string;
}

const albumOptions = ref<{ label: string; value: string }[]>([]);
const selectedAlbumId = ref<string | null>(null);
const whitelistRows = ref<WhitelistRow[]>([]);
const whitelistLoading = ref(false);
const whitelistSaving = ref(false);
const whitelistUsername = ref('');

const loadAlbumOptions = async () => {
  try {
    const { data } = await axios.post('/api/admin/albums', qs.stringify({
      page: 1,
      limit: 100,
      name: '',
      username: '',
      permission: ''
    }));
    albumOptions.value = (data.albums || []).map((a: AlbumRow) => ({
      label: `${a.name}（${a.user?.username || '未知用户'}）`,
      value: a._id
    }));
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取相册选项失败');
  }
};

const loadWhitelist = async (id: string | null) => {
  if (!id) {
    whitelistRows.value = [];
    return;
  }
  whitelistLoading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${id}`);
    whitelistRows.value = data.album?.whitelist || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取白名单失败');
  } finally {
    whitelistLoading.value = false;
  }
};

const addWhitelist = async () => {
  if (!selectedAlbumId.value) return;
  const username = whitelistUsername.value.trim();
  if (!username) {
    message.warning('请输入用户名');
    return;
  }
  whitelistSaving.value = true;
  try {
    await axios.post(`/api/auth/albums/${selectedAlbumId.value}/whitelist`, { username });
    message.success('已加入白名单');
    whitelistUsername.value = '';
    loadWhitelist(selectedAlbumId.value);
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加入白名单失败');
  } finally {
    whitelistSaving.value = false;
  }
};

const removeWhitelist = (row: WhitelistRow) => {
  if (!selectedAlbumId.value) return;
  dialog.warning({
    title: '移出白名单',
    content: `确定将 ${row.username} 移出该相册白名单吗？`,
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/auth/albums/${selectedAlbumId.value}/whitelist/${row._id}`);
        message.success('已移出白名单');
        loadWhitelist(selectedAlbumId.value);
      } catch (error: any) {
        message.error(error?.response?.data?.error || '移除失败');
      }
    }
  });
};

const whitelistColumns = computed<DataTableColumns<WhitelistRow>>(() => [
  { title: '用户名', key: 'username', minWidth: 160 },
  {
    title: '用户 ID',
    key: '_id',
    minWidth: 240,
    render: row => h('span', { class: 'mono-id' }, row._id)
  },
  {
    title: '操作',
    key: 'actions',
    width: 100,
    render: row =>
      h(
        NButton,
        { size: 'tiny', quaternary: true, type: 'error', onClick: () => removeWhitelist(row) },
        () => '移除'
      )
  }
]);

// ---- 审核：游客上传 + 访问申请 ----
interface TouristImageRow {
  _id: string;
  name: string;
  thumb?: string;
  url: string;
  status: string;
  uploaderEmail?: string;
  createdAt?: string;
  album: { _id?: string; name?: string; user?: { username?: string } } | null;
}

interface AccessRequestRow {
  _id: string;
  message?: string;
  status: string;
  createdAt?: string;
  user: { _id?: string; username?: string };
  album: { _id?: string; name?: string } | null;
}

const reviewStatusOptions = [
  { label: '待审核', value: 'pending' },
  { label: '已通过', value: 'approved' },
  { label: '已拒绝', value: 'rejected' },
  { label: '全部', value: 'all' }
];

const statusTagType = (status: string) =>
  (status === 'approved' ? 'success' : status === 'rejected' ? 'error' : 'warning') as
    | 'success'
    | 'error'
    | 'warning';

const statusLabel = (status: string) =>
  ({ pending: '待审核', approved: '已通过', rejected: '已拒绝' } as Record<string, string>)[status] ||
  status;

const actingId = ref('');

const uploadStatus = ref('pending');
const uploadRows = ref<TouristImageRow[]>([]);
const uploadLoading = ref(false);
const uploadPage = ref(1);
const uploadTotal = ref(0);
const uploadLimit = ref(10);

const fetchUploads = async () => {
  uploadLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/tourist-uploads', {
      params: {
        status: uploadStatus.value === 'all' ? '' : uploadStatus.value,
        page: uploadPage.value,
        limit: uploadLimit.value
      }
    });
    uploadRows.value = data.images || [];
    uploadTotal.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取游客上传队列失败');
  } finally {
    uploadLoading.value = false;
  }
};

const onUploadStatusChange = () => {
  uploadPage.value = 1;
  fetchUploads();
};

const onUploadPageSizeChange = () => {
  uploadPage.value = 1;
  fetchUploads();
};

const reviewUpload = async (
  row: TouristImageRow,
  action: 'approve' | 'reject',
  reason?: string
): Promise<boolean> => {
  const albumId = row.album?._id;
  if (!albumId) {
    message.warning('该图片所属相册已删除，无法审核');
    return false;
  }
  actingId.value = row._id;
  try {
    await axios.post(`/api/auth/albums/${albumId}/tourist-uploads/${row._id}/${action}`, {
      ...(reason ? { reason } : {})
    });
    message.success(action === 'approve' ? '已通过' : '已拒绝');
    fetchUploads();
    return true;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '审核失败');
    return false;
  } finally {
    actingId.value = '';
  }
};

const rejectVisible = ref(false);
const rejectReason = ref('');
const rejectTarget = ref<TouristImageRow | null>(null);

const openReject = (row: TouristImageRow) => {
  rejectTarget.value = row;
  rejectReason.value = '';
  rejectVisible.value = true;
};

const confirmReject = async () => {
  if (!rejectTarget.value) return;
  const ok = await reviewUpload(
    rejectTarget.value,
    'reject',
    rejectReason.value.trim() || undefined
  );
  if (ok) rejectVisible.value = false;
};

const requestStatus = ref('pending');
const requestRows = ref<AccessRequestRow[]>([]);
const requestLoading = ref(false);
const requestPage = ref(1);
const requestTotal = ref(0);
const requestLimit = ref(10);

const fetchRequests = async () => {
  requestLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/access-requests', {
      params: {
        status: requestStatus.value === 'all' ? '' : requestStatus.value,
        page: requestPage.value,
        limit: requestLimit.value
      }
    });
    requestRows.value = data.requests || [];
    requestTotal.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取访问申请失败');
  } finally {
    requestLoading.value = false;
  }
};

const onRequestStatusChange = () => {
  requestPage.value = 1;
  fetchRequests();
};

const onRequestPageSizeChange = () => {
  requestPage.value = 1;
  fetchRequests();
};

const decideRequest = async (row: AccessRequestRow, action: 'approve' | 'reject') => {
  actingId.value = row._id;
  try {
    await axios.patch(`/api/auth/access-requests/${row._id}`, { action });
    message.success(action === 'approve' ? '已通过申请' : '已驳回申请');
    fetchRequests();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '审批失败');
  } finally {
    actingId.value = '';
  }
};

const reviewThumb = (row: TouristImageRow) =>
  resolveImageUrl(userStore.config?.site?.url || '', row.thumb || row.url);

const uploadColumns = computed<DataTableColumns<TouristImageRow>>(() => [
  {
    title: '预览',
    key: 'thumb',
    width: 86,
    render: row =>
      h('img', {
        class: 'review-thumb',
        src: reviewThumb(row),
        alt: row.name,
        onClick: () => window.open(resolveImageUrl(userStore.config?.site?.url || '', row.url), '_blank')
      })
  },
  {
    title: '相册',
    key: 'album',
    minWidth: 170,
    render: row =>
      row.album?.name
        ? `${row.album.name}（${row.album.user?.username || '未知用户'}）`
        : '相册已删除'
  },
  {
    title: '上传邮箱',
    key: 'uploaderEmail',
    minWidth: 180,
    render: row => row.uploaderEmail || '—'
  },
  { title: '上传时间', key: 'createdAt', width: 150, render: row => formatDate(row.createdAt) },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row =>
      h(NTag, { size: 'small', bordered: false, type: statusTagType(row.status) }, () =>
        statusLabel(row.status)
      )
  },
  {
    title: '操作',
    key: 'actions',
    width: 130,
    fixed: 'right',
    render: row =>
      row.status === 'pending' && row.album?._id
        ? h(NSpace, { size: 4 }, () => [
            h(
              NButton,
              {
                size: 'tiny',
                type: 'primary',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => reviewUpload(row, 'approve')
              },
              () => '通过'
            ),
            h(
              NButton,
              { size: 'tiny', type: 'error', quaternary: true, onClick: () => openReject(row) },
              () => '拒绝'
            )
          ])
        : h('span', { class: 'muted-cell' }, '—')
  }
]);

const requestColumns = computed<DataTableColumns<AccessRequestRow>>(() => [
  {
    title: '申请人',
    key: 'user',
    minWidth: 120,
    render: row => row.user?.username || '—'
  },
  {
    title: '相册',
    key: 'album',
    minWidth: 150,
    render: row => row.album?.name || '相册已删除'
  },
  {
    title: '留言',
    key: 'message',
    minWidth: 180,
    render: row => row.message || '—'
  },
  { title: '申请时间', key: 'createdAt', width: 150, render: row => formatDate(row.createdAt) },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row =>
      h(NTag, { size: 'small', bordered: false, type: statusTagType(row.status) }, () =>
        statusLabel(row.status)
      )
  },
  {
    title: '操作',
    key: 'actions',
    width: 130,
    fixed: 'right',
    render: row =>
      row.status === 'pending'
        ? h(NSpace, { size: 4 }, () => [
            h(
              NButton,
              {
                size: 'tiny',
                type: 'primary',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => decideRequest(row, 'approve')
              },
              () => '通过'
            ),
            h(
              NButton,
              {
                size: 'tiny',
                type: 'error',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => decideRequest(row, 'reject')
              },
              () => '拒绝'
            )
          ])
        : h('span', { class: 'muted-cell' }, '—')
  }
]);

// 审核页签首次打开时才拉取队列，避免首页多两次请求
let reviewLoaded = false;
watch(activeTab, tab => {
  if (tab === 'review' && !reviewLoaded) {
    reviewLoaded = true;
    fetchUploads();
    fetchRequests();
  }
});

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

onMounted(() => {
  fetchAlbums();
  loadAlbumOptions();
});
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

.album-tabs :deep(.n-tab-pane) {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.users-toolbar {
  display: flex;
  gap: 10px;
  align-items: center;
}

.album-select {
  width: 360px;
  max-width: 100%;
}

.whitelist-add {
  display: flex;
  gap: 8px;
  max-width: 480px;
}

.review-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.section-subtitle {
  font-size: 14px;
  font-weight: 600;
}

.status-select {
  width: 130px;
}

.review-thumb {
  width: 56px;
  height: 42px;
  object-fit: cover;
  border-radius: 4px;
  cursor: pointer;
  background: rgba(0, 0, 0, 0.04);
}

.mono-id {
  font-family: monospace;
  font-size: 12px;
  color: #999;
}

.muted-cell {
  color: #bbb;
}
</style>
