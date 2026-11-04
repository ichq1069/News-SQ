<template>
  <div class="album-manage">
    <NSpin :show="loading">
      <NCard v-if="album" class="manage-card">
        <template #header>
          <div class="card-title">
            <NButton size="small" @click="router.push('/my')">返回</NButton>
            <span class="album-name">{{ album.name }}</span>
            <NTag :type="permissionType" size="small">{{ permissionText }}</NTag>
          </div>
        </template>
        <template #header-extra>
          <NButton type="primary" @click="goUpload">上传到此相册</NButton>
        </template>

        <NDivider title-placement="left" style="margin: 4px 0 16px;">基本信息</NDivider>
        <NForm label-placement="top" class="info-form">
          <div class="info-row">
            <NFormItem label="相册名称" style="flex: 1;">
              <NInput v-model:value="form.name" placeholder="请输入相册名称" />
            </NFormItem>
            <NFormItem label="权限" style="width: 180px;">
              <NSelect v-model:value="form.permission" :options="permissionOptions" placeholder="请选择相册权限" />
            </NFormItem>
          </div>
          <NFormItem v-if="form.permission === 'restricted'" label="访问密码">
            <div class="password-row">
              <NInput
                v-model:value="passwordInput"
                type="password"
                show-password-on="click"
                placeholder="留空保持当前密码不变，输入新密码则重设"
                style="flex: 1;"
              />
              <NButton type="error" :disabled="passwordInput !== ''" @click="clearPassword">清除密码</NButton>
            </div>
            <div class="form-hint">访客可凭密码解锁，也可由你审批申请或加入白名单</div>
          </NFormItem>
          <NFormItem label="游客上传">
            <div class="switch-row">
              <NSwitch v-model:value="form.allowTouristUpload" />
              <span class="form-hint">开启后游客可向该相册上传图片，需填写邮箱，上传后进入待审核</span>
            </div>
          </NFormItem>
          <NFormItem>
            <NButton type="primary" :loading="savingBasic" :disabled="!form.name.trim()" @click="saveBasic">保存基本信息</NButton>
          </NFormItem>
        </NForm>

        <NDivider title-placement="left" style="margin: 20px 0 16px;">封面图片</NDivider>
        <div class="cover-row">
          <NButton style="margin-right: 10px;" @click="openCoverSelect">选择封面</NButton>
          <NButton v-if="album.coverImage" type="error" @click="removeCover">移除封面</NButton>
          <div v-if="album.coverImage || album.coverFallback" class="cover-preview">
            <img v-img-fade :src="resolveImageUrl(userStore.config?.site?.url, (album.coverImage || album.coverFallback)?.thumb || (album.coverImage || album.coverFallback)?.url)" alt="封面" />
          </div>
        </div>

        <NDivider title-placement="left" style="margin: 20px 0 16px;">用户管理</NDivider>
        <div class="form-hint" style="margin-bottom: 8px;">私域权限下生效：访客可凭密码解锁，也可由你审批申请或加入白名单</div>
        <div class="whitelist-add">
          <NInput v-model:value="whitelistUsername" placeholder="输入注册用户名" style="width: 200px;" />
          <NButton type="primary" :loading="whitelistLoading" style="margin-left: 8px;" @click="addWhitelist">添加白名单</NButton>
        </div>
        <div v-if="album.whitelist?.length" class="whitelist-list">
          <NTag v-for="u in album.whitelist" :key="u._id" closable @close="removeWhitelist(u)">
            {{ u.username }}
          </NTag>
        </div>
        <NEmpty v-else description="白名单为空" style="margin-top: 8px;" />

        <div class="section-subtitle">访问申请</div>
        <NSpin :show="requestsLoading">
          <div v-if="pendingRequests.length" class="request-list">
            <div v-for="r in pendingRequests" :key="r._id" class="request-item">
              <span class="request-user">{{ r.user?.username || '未知用户' }}</span>
              <span v-if="r.message" class="request-msg">{{ r.message }}</span>
              <span class="request-time">{{ formatDate(r.createdAt) }}</span>
              <NSpace>
                <NButton size="small" type="primary" @click="approveRequest(r)">通过</NButton>
                <NButton size="small" type="error" @click="rejectRequest(r)">驳回</NButton>
              </NSpace>
            </div>
          </div>
          <NEmpty v-else description="暂无待审批申请" style="margin-top: 8px;" />
        </NSpin>

        <div class="section-subtitle">游客上传审核</div>
        <NSpin :show="touristUploadsLoading">
          <div v-if="touristUploads.length" class="request-list">
            <div v-for="t in touristUploads" :key="t._id" class="request-item">
              <img v-img-fade class="thumb-mini" :src="resolveImageUrl(userStore.config?.site?.url, t.thumb)" :alt="t.filename" />
              <span class="request-user">{{ t.uploaderEmail || '未知游客' }}</span>
              <span class="request-time">{{ formatDate(t.createdAt) }}</span>
              <NSpace>
                <NButton size="small" type="primary" @click="approveTouristUpload(t)">通过</NButton>
                <NButton size="small" type="error" @click="rejectTouristUpload(t)">驳回</NButton>
              </NSpace>
            </div>
          </div>
          <NEmpty v-else description="暂无待审核游客上传" style="margin-top: 8px;" />
        </NSpin>

        <NDivider title-placement="left" style="margin: 20px 0 16px;">图片</NDivider>
        <div class="manage-toolbar">
          <NCheckbox :checked="isAllSelected" @update:checked="onSelectAllChange">全选本页</NCheckbox>
          <span class="manage-count">已选 {{ selectedIds.length }} / {{ images.length }} 张</span>
          <NSpace wrap>
            <NButton size="small" :disabled="selectedIds.length !== 1" @click="coverFromSelected">设为封面</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchMoveOut">移出相册</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchPublic(true)">公开</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchPublic(false)">私密</NButton>
            <NButton size="small" type="error" :disabled="!selectedIds.length" @click="batchDelete">删除</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="clearSelect">取消选择</NButton>
          </NSpace>
        </div>
        <NEmpty v-if="images.length === 0 && !loadingImages" description="暂无图片" />
        <div v-else class="image-grid">
          <div
            v-for="image in images"
            :key="image._id"
            class="grid-cell"
            :class="{ 'is-selected': selectedIds.includes(image._id) }"
            @click="toggleSelect(image)"
          >
            <img v-img-fade :src="resolveImageUrl(userStore.config?.site?.url, image.thumb || image.url)" :alt="image.filename" loading="lazy" />
            <span v-if="album.coverImage?._id === image._id" class="cell-badge">封面</span>
            <span v-if="image.isPublic === false" class="cell-private">私密</span>
            <span v-if="selectedIds.includes(image._id)" class="cell-check">✓</span>
          </div>
        </div>
        <div class="pagination">
          <NPagination
            v-model:page="page"
            :item-count="total"
            :page-size="pageSize"
            @update:page="fetchImages"
          />
          <span class="page-total">共 {{ total }} 张</span>
        </div>
      </NCard>
    </NSpin>

    <NModal v-model:show="coverSelectVisible" preset="card" title="选择相册封面" style="width: 80%;">
      <NSpin :show="loadingCoverImages">
        <NEmpty v-if="coverImages.length === 0 && !loadingCoverImages" description="暂无图片可选" />
        <div v-else class="cover-select-grid">
          <div v-for="image in coverImages" :key="image._id" class="cover-select-item" @click="pickCover(image)">
            <img :src="resolveImageUrl(userStore.config?.site?.url, image.thumb || image.url)" :alt="image.filename" />
            <p class="cover-select-name">{{ image.filename }}</p>
          </div>
        </div>
        <div class="pagination" style="margin-top: 16px;">
          <NPagination
            v-model:page="coverPage"
            :item-count="coverTotal"
            :page-size="coverPageSize"
            @update:page="fetchCoverImages"
          />
        </div>
      </NSpin>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import qs from 'qs';
import { formatDate, resolveImageUrl } from '@/stores/formatDate';
import { useUserStore } from '@/stores/user';
import axios from '@/stores/axios';

interface AlbumUser {
  _id: string;
  username: string;
}

interface AlbumDetail {
  _id: string;
  name: string;
  permission?: string;
  allowTouristUpload?: boolean;
  coverImage?: { _id: string; thumb?: string; url?: string } | null;
  coverFallback?: { thumb?: string; url?: string } | null;
  whitelist?: AlbumUser[];
  [key: string]: any;
}

interface AlbumImage {
  _id: string;
  filename?: string;
  thumb?: string;
  url?: string;
  isPublic?: boolean;
  [key: string]: any;
}

interface AccessRequest {
  _id: string;
  user?: { username?: string };
  message?: string;
  createdAt?: string;
}

interface TouristUpload {
  _id: string;
  filename?: string;
  thumb?: string;
  uploaderEmail?: string;
  createdAt?: string;
}

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();

const albumId = String(route.params.id);
const loading = ref(false);
const album = ref<AlbumDetail | null>(null);
const form = reactive({ name: '', permission: 'public', allowTouristUpload: false });
const passwordInput = ref('');
const savingBasic = ref(false);

const whitelistUsername = ref('');
const whitelistLoading = ref(false);
const pendingRequests = ref<AccessRequest[]>([]);
const requestsLoading = ref(false);
const touristUploads = ref<TouristUpload[]>([]);
const touristUploadsLoading = ref(false);

const images = ref<AlbumImage[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 24;
const loadingImages = ref(false);
const selectedIds = ref<string[]>([]);

const coverSelectVisible = ref(false);
const coverImages = ref<AlbumImage[]>([]);
const coverTotal = ref(0);
const coverPage = ref(1);
const coverPageSize = 20;
const loadingCoverImages = ref(false);

const permissionOptions = [
  { label: '公开', value: 'public' },
  { label: '私有', value: 'private' },
  { label: '私域', value: 'restricted' }
];

const permissionText = computed(() => {
  const map: Record<string, string> = { public: '公开', private: '私有', restricted: '私域' };
  return map[album.value?.permission || ''] || '';
});

const permissionType = computed(() => {
  const map: Record<string, 'success' | 'error' | 'warning'> = { public: 'success', private: 'error', restricted: 'warning' };
  return map[album.value?.permission || ''] || 'default';
});

const isAllSelected = computed(() => images.value.length > 0 && selectedIds.value.length === images.value.length);

const applyAlbum = (data: AlbumDetail) => {
  album.value = data;
  form.name = data.name || '';
  form.permission = data.permission || 'public';
  form.allowTouristUpload = data.allowTouristUpload || false;
  passwordInput.value = '';
};

const loadAlbum = async () => {
  loading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}`);
    applyAlbum(data.album);
    if (data.album.permission === 'restricted') {
      fetchPendingRequests();
    }
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '相册不存在或无权访问');
    router.push('/my');
  } finally {
    loading.value = false;
  }
};

const fetchPendingRequests = async () => {
  requestsLoading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}/access-requests`, { params: { status: 'pending' } });
    pendingRequests.value = data.requests || [];
  } catch {
    pendingRequests.value = [];
  } finally {
    requestsLoading.value = false;
  }
};

const fetchTouristUploads = async () => {
  touristUploadsLoading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}/tourist-uploads`, { params: { status: 'pending' } });
    touristUploads.value = data.images || [];
  } catch {
    touristUploads.value = [];
  } finally {
    touristUploadsLoading.value = false;
  }
};

const saveBasic = async () => {
  if (!form.name.trim()) return;
  savingBasic.value = true;
  try {
    const payload: Record<string, any> = {
      name: form.name.trim(),
      permission: form.permission,
      allowTouristUpload: form.allowTouristUpload
    };
    if (form.permission === 'restricted' && passwordInput.value) {
      payload.accessPassword = passwordInput.value;
    }
    const { data } = await axios.patch(`/api/auth/albums/${albumId}`, payload);
    applyAlbum(data.album);
    window.$message?.success('基本信息已保存');
    if (form.permission === 'restricted') {
      fetchPendingRequests();
    }
    fetchTouristUploads();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  } finally {
    savingBasic.value = false;
  }
};

const clearPassword = async () => {
  try {
    const { data } = await axios.patch(`/api/auth/albums/${albumId}`, { accessPassword: null });
    applyAlbum(data.album);
    window.$message?.success('访问密码已清除');
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const addWhitelist = async () => {
  if (!whitelistUsername.value.trim()) return;
  whitelistLoading.value = true;
  try {
    await axios.post(`/api/auth/albums/${albumId}/whitelist`, { username: whitelistUsername.value.trim() });
    whitelistUsername.value = '';
    window.$message?.success('已加入白名单');
    await loadAlbum();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  } finally {
    whitelistLoading.value = false;
  }
};

const removeWhitelist = async (user: AlbumUser) => {
  try {
    await axios.delete(`/api/auth/albums/${albumId}/whitelist/${user._id}`);
    window.$message?.success('已移出白名单');
    await loadAlbum();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const decideRequest = async (request: AccessRequest, action: 'approve' | 'reject') => {
  try {
    await axios.patch(`/api/auth/access-requests/${request._id}`, { action });
    window.$message?.success(action === 'approve' ? '已通过申请' : '已驳回申请');
    loadAlbum();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const approveRequest = (request: AccessRequest) => decideRequest(request, 'approve');
const rejectRequest = (request: AccessRequest) => decideRequest(request, 'reject');

const decideTouristUpload = async (image: TouristUpload, action: 'approve' | 'reject') => {
  try {
    await axios.post(`/api/auth/albums/${albumId}/tourist-uploads/${image._id}/${action}`);
    window.$message?.success(action === 'approve' ? '已通过' : '已驳回');
    fetchTouristUploads();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const approveTouristUpload = (image: TouristUpload) => decideTouristUpload(image, 'approve');
const rejectTouristUpload = (image: TouristUpload) => decideTouristUpload(image, 'reject');

const fetchImages = async () => {
  loadingImages.value = true;
  try {
    const { data } = await axios.post('/api/auth/my', qs.stringify({ page: page.value, limit: pageSize, albumId }));
    images.value = data.images || [];
    total.value = data.total || 0;
    selectedIds.value = [];
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  } finally {
    loadingImages.value = false;
  }
};

const toggleSelect = (image: AlbumImage) => {
  const idx = selectedIds.value.indexOf(image._id);
  if (idx >= 0) {
    selectedIds.value.splice(idx, 1);
  } else {
    selectedIds.value.push(image._id);
  }
};

const onSelectAllChange = (checked: boolean) => {
  selectedIds.value = checked ? images.value.map(img => img._id) : [];
};

const clearSelect = () => {
  selectedIds.value = [];
};

const coverFromSelected = () => {
  const img = images.value.find(i => i._id === selectedIds.value[0]);
  if (img) setCover(img);
};

const runBatch = async (request: Promise<{ data?: { message?: string } }>, refreshAlbum = false) => {
  try {
    const { data } = await request;
    window.$message?.success(data?.message || '操作成功');
    await fetchImages();
    if (refreshAlbum) {
      await loadAlbum();
    }
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const batchMoveOut = () => {
  if (!selectedIds.value.length) return;
  runBatch(axios.patch('/api/auth/images/album/batch', { imageIds: selectedIds.value, albumId: null }));
};

const batchPublic = (isPublic: boolean) => {
  if (!selectedIds.value.length) return;
  runBatch(axios.patch('/api/auth/images/public/batch', { imageIds: selectedIds.value, isPublic }));
};

const batchDelete = () => {
  if (!selectedIds.value.length) return;
  window.$dialog?.warning({
    title: '确认删除',
    content: `确定要删除选中的 ${selectedIds.value.length} 张图片吗？删除后不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await runBatch(axios.post('/api/auth/images/delete/batch', { imageIds: selectedIds.value }));
    }
  });
};

const setCover = async (image: AlbumImage) => {
  try {
    const { data } = await axios.patch(`/api/auth/albums/${albumId}`, { coverImage: image._id });
    applyAlbum(data.album);
    window.$message?.success('封面已更新');
    fetchImages();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const removeCover = async () => {
  try {
    const { data } = await axios.patch(`/api/auth/albums/${albumId}`, { coverImage: null });
    applyAlbum(data.album);
    window.$message?.success('封面已移除');
    fetchImages();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  }
};

const openCoverSelect = () => {
  coverSelectVisible.value = true;
  coverPage.value = 1;
  fetchCoverImages();
};

const fetchCoverImages = async () => {
  loadingCoverImages.value = true;
  try {
    const { data } = await axios.post('/api/auth/my', qs.stringify({ page: coverPage.value, limit: coverPageSize, albumId }));
    coverImages.value = data.images || [];
    coverTotal.value = data.total || 0;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error);
  } finally {
    loadingCoverImages.value = false;
  }
};

const pickCover = (image: AlbumImage) => {
  setCover(image).then(() => {
    coverSelectVisible.value = false;
  });
};

const goUpload = () => {
  router.push({ path: '/', query: { album: albumId } });
};

onMounted(() => {
  loadAlbum();
  fetchImages();
  fetchTouristUploads();
});
</script>

<style scoped>
.album-manage {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 16px;
}

.card-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.album-name {
  font-size: 16px;
  font-weight: 600;
}

.info-form {
  max-width: 720px;
}

.info-row {
  display: flex;
  gap: 16px;
}

.password-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.form-hint {
  color: var(--text-color-3, rgba(0, 0, 0, 0.45));
  font-size: 12px;
  margin-top: 4px;
}

.cover-row {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
}

.cover-preview {
  margin-left: 4px;
}

.cover-preview img {
  height: 96px;
  width: auto;
  border-radius: 6px;
  object-fit: cover;
  border: 1px solid var(--border-color, #f0f0f0);
}

.section-subtitle {
  font-weight: 500;
  margin: 16px 0 8px;
}

.whitelist-add {
  display: flex;
  align-items: center;
}

.whitelist-list {
  margin-top: 8px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.request-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.request-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  background: var(--card-color, #fafafa);
  border: 1px solid var(--border-color, #efeff5);
  border-radius: 6px;
}

.request-user {
  font-weight: 500;
}

.request-msg {
  color: var(--text-color-3, rgba(0, 0, 0, 0.65));
}

.request-time {
  margin-left: auto;
  color: var(--text-color-3, rgba(0, 0, 0, 0.45));
  font-size: 12px;
}

.thumb-mini {
  width: 36px;
  height: 36px;
  object-fit: cover;
  border-radius: 4px;
}

.manage-toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.manage-count {
  color: var(--text-color-3, rgba(0, 0, 0, 0.65));
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(76px, 1fr));
  gap: 8px;
}

.grid-cell {
  position: relative;
  aspect-ratio: 1;
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  border: 2px solid transparent;
  background: #1a1d22;
  transition: border-color 0.15s;
}

.grid-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.grid-cell.is-selected {
  border-color: #1677ff;
}

.cell-check {
  position: absolute;
  right: 4px;
  bottom: 4px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #1677ff;
  color: #fff;
  font-size: 12px;
  line-height: 18px;
  text-align: center;
}

.cell-badge {
  position: absolute;
  left: 3px;
  top: 3px;
  padding: 0 5px;
  height: 16px;
  line-height: 16px;
  border-radius: 3px;
  background: rgb(22 119 255 / 92%);
  color: #fff;
  font-size: 10px;
}

.cell-private {
  position: absolute;
  left: 3px;
  bottom: 3px;
  padding: 0 5px;
  height: 16px;
  line-height: 16px;
  border-radius: 3px;
  background: rgb(0 0 0 / 72%);
  color: #ff7875;
  font-size: 10px;
}

.pagination {
  margin-top: 18px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.page-total {
  color: var(--text-color-3, rgba(0, 0, 0, 0.45));
  font-size: 12px;
}

.cover-select-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
}

.cover-select-item {
  cursor: pointer;
  border: 1px solid var(--border-color, #f0f0f0);
  border-radius: 6px;
  overflow: hidden;
}

.cover-select-item:hover {
  border-color: #1677ff;
}

.cover-select-item img {
  width: 100%;
  height: 120px;
  object-fit: cover;
  display: block;
}

.cover-select-name {
  text-align: center;
  font-size: 12px;
  margin: 6px 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
