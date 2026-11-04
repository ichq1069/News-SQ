<template>
  <div class="my-images">
    <NCard>
      <template #header>
        <div class="card-title">
          <span>我的图片</span>
          <div>
            <NButton style="margin-right: 10px;" @click="showCreateAlbumModal">创建相册</NButton>
            <NButton type="primary">
              <router-link to="/">
                <UploadOutlined />
                上传图片
              </router-link>
            </NButton>
          </div>
        </div>
      </template>
      <NSpin :show="loadingImages || loadingAlbums">
        <div class="album-list-overview">
          <NCard class="album-overview-card" hoverable @click="selectAlbum(null)">
            <span class="overview-title">独立图片</span>
            <div class="overview-desc">共 {{ standaloneCount }} 张</div>
          </NCard>
          <NCard v-for="album in albums" :key="album._id" class="album-overview-card" hoverable @click="openAlbum(album)">
            <template #cover>
              <img v-if="album.coverImage || album.coverFallback" v-img-fade :src="displayImageUrl(userStore.config?.site?.url as string, (album.coverImage || album.coverFallback)?.thumb || (album.coverImage || album.coverFallback)?.url, thumbWidth('cover'))" class="album-cover-img" alt="cover" />
              <div v-else class="none-cover">无封面</div>
            </template>
            <span class="overview-title">{{ album.name }}</span>
            <div class="overview-desc">{{ permissionText(album.permission) }} · {{ album.imageCount || 0 }} 张</div>
            <div class="album-updated">{{ formatDate(album.updatedAt) }}更新</div>
            <div class="album-card-actions" @click.stop>
              <NButton text type="primary" size="small" @click="selectAlbum(album)">浏览图片</NButton>
              <NButton v-if="album.permission !== 'private'" text type="primary" size="small" @click="copyAlbumShare($event, album)">分享</NButton>
              <NButton text type="primary" size="small">
                <router-link :to="`/my/albums/${album._id}/manage`">管理</router-link>
              </NButton>
              <NButton text type="primary" size="small" @click="showEditAlbumModal(album)">编辑</NButton>
              <NButton text type="error" size="small" @click="deleteAlbum(album)">删除</NButton>
            </div>
          </NCard>
        </div>
        <h2 class="album-heading">
          <span>
            {{ selectedAlbum ? selectedAlbum.name : '独立图片' }}
            <small v-if="selectedAlbum">({{ permissionText(selectedAlbum.permission) }})</small>
          </span>
          <span v-if="selectedAlbum" class="heading-actions">
            <NButton>
              <router-link :to="{ path: '/', query: { album: selectedAlbum._id } }">上传到此相册</router-link>
            </NButton>
            <NButton @click="showAddImagesModal">添加图片</NButton>
            <NButton :type="manageMode ? 'default' : 'primary'" :error="manageMode" @click="toggleManageMode">
              {{ manageMode ? '退出管理' : '管理图片' }}
            </NButton>
          </span>
        </h2>
        <div v-if="manageMode" class="manage-toolbar">
          <NCheckbox :checked="isAllSelected" @update:checked="onSelectAllChange">全选本页</NCheckbox>
          <span class="manage-count">已选 {{ selectedIds.length }} / {{ images.length }} 张</span>
          <NSpace wrap>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchMoveOut">移出相册</NButton>
            <NDropdown trigger="click" :options="moveOptions" :disabled="!selectedIds.length" @select="handleBatchMoveMenu">
              <NButton size="small" :disabled="!selectedIds.length">移动到<DownOutlined /></NButton>
            </NDropdown>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchSetPublic(true)">公开</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="batchSetPublic(false)">私密</NButton>
            <NButton size="small" type="error" :disabled="!selectedIds.length" @click="batchDeleteImages">删除</NButton>
            <NButton size="small" :disabled="!selectedIds.length" @click="clearSelect">取消选择</NButton>
          </NSpace>
        </div>
        <NAlert v-if="imagesError && !loadingImages && images.length === 0" type="error" :title="imagesError" class="load-error">
          <NButton size="small" @click="getMyImages">重试</NButton>
        </NAlert>
        <NEmpty v-else-if="images.length === 0 && !loadingImages" description="暂无图片" />
        <div v-else class="image-grid">
          <div v-for="image in images" :key="image._id" class="image-item" :class="{ 'is-selected': selectedIds.includes(image._id) }">
            <NCard hoverable size="small">
              <template #cover>
                <div class="cover-wrap" @click="manageMode ? toggleSelect(image) : showImageInfo(image)">
                  <NCheckbox
                    v-if="manageMode"
                    class="select-check"
                    :checked="selectedIds.includes(image._id)"
                    @click.stop
                    @update:checked="toggleSelect(image)"
                  />
                  <MediaCell v-if="!manageMode" :item="image" @click="showImageInfo(image)" />
                  <img v-else :src="displayImageUrl(userStore.config?.site?.url as string, image.thumb || image.url, thumbWidth('select'))" :alt="image.filename" class="cover-img" />
                </div>
              </template>
              <span class="image-filename">{{ image.filename }}</span>
              <div class="image-info">
                <span>{{ formatFileSize(image.size) }}</span>
                <span>{{ formatDate(image.date) }}</span>
              </div>
              <div class="image-tags">
                <NTag v-if="image.isPublic === false" type="error" size="small">私密</NTag>
                <NTag v-for="tag in image.tags" :key="tag" size="small">{{ tag }}</NTag>
              </div>
              <template #footer>
                <div class="image-card-actions">
                  <NButton text type="primary" size="small" @click="copyImages($event, image, userStore)">
                    <LinkOutlined />
                    复制
                  </NButton>
                  <NDropdown trigger="click" :options="moreOptions(image)" @select="(key: string) => handleMoreMenu(key, image)">
                    <a class="more-trigger" @click.prevent>
                      <DownOutlined />
                      更多
                    </a>
                  </NDropdown>
                </div>
              </template>
            </NCard>
          </div>
        </div>
        <div class="pagination">
          <NPagination v-model:page="current" :item-count="total" :page-size="pageSize" @update:page="handlePageChange" />
        </div>
      </NSpin>
    </NCard>
    <ImageInfoModal v-model="modalOpen" v-model:imageInfo="imageInfo" v-model:imageKey="imageKey" :images="images" />
    <NModal v-model:show="albumModalVisible" preset="card" :title="isEditAlbum ? '编辑相册' : '创建相册'" style="width: 560px;">
      <NForm ref="albumFormRef" :model="albumForm" :rules="albumRules" label-placement="top">
        <NFormItem label="相册名称" path="name">
          <NInput v-model:value="albumForm.name" placeholder="请输入相册名称" />
        </NFormItem>
        <NFormItem label="权限" path="permission">
          <NSelect v-model:value="albumForm.permission" :options="permissionOptions" placeholder="请选择相册权限" />
        </NFormItem>
        <NFormItem v-if="albumForm.permission === 'restricted'" label="访问密码" path="accessPassword">
          <NInput v-model:value="albumForm.accessPassword" type="password" show-password-on="click" :placeholder="isEditAlbum ? '设置或修改访问密码，留空保持不变' : '私域访问密码（可选）'" />
          <div class="form-hint">访客可凭密码解锁，也可由你审批申请或加入白名单</div>
        </NFormItem>
        <NFormItem v-if="isEditAlbum" label="封面图片">
          <NButton type="primary" style="margin-right: 10px;" @click="showImageSelectModal">选择图片</NButton>
          <NButton v-if="albumForm.coverImage" type="error" @click="removeCoverImage">移除封面</NButton>
          <div v-if="albumForm.coverImage" style="margin-top: 10px;">
            <img :src="resolveImageUrl(userStore.config?.site?.url as string, albumForm.coverImage.thumb)" class="cover-preview" alt="cover" />
          </div>
        </NFormItem>
        <NFormItem v-if="isEditAlbum" label="相册图片">
          <NButton @click="enterAlbumManage">管理图片（多选移出/移动/公开/删除）</NButton>
        </NFormItem>

        <template v-if="isEditAlbum && albumForm.permission === 'restricted'">
          <NDivider title-placement="left" style="margin: 8px 0;">白名单成员</NDivider>
          <div class="whitelist-add">
            <NInput v-model:value="whitelistUsername" placeholder="输入注册用户名" style="width: 200px;" />
            <NButton type="primary" :loading="whitelistLoading" @click="addWhitelist" style="margin-left: 8px;">添加</NButton>
          </div>
          <div class="whitelist-list" v-if="albumDetail?.whitelist?.length">
            <NTag v-for="u in albumDetail.whitelist" :key="u._id" closable @close="removeWhitelist(u)">
              {{ u.username }}
            </NTag>
          </div>
          <NEmpty v-else description="白名单为空" size="small" />

          <NDivider title-placement="left" style="margin: 12px 0 8px;">访问申请</NDivider>
          <NSpin :show="requestsLoading">
            <div v-if="pendingRequests.length" class="request-list">
              <div v-for="r in pendingRequests" :key="r._id" class="request-item">
                <span class="request-user">{{ r.user?.username || '未知用户' }}</span>
                <span class="request-msg" v-if="r.message">{{ r.message }}</span>
                <span class="request-time">{{ formatDate(r.createdAt) }}</span>
                <NSpace>
                  <NButton size="small" type="primary" @click="approveRequest(r)">通过</NButton>
                  <NButton size="small" type="error" @click="rejectRequest(r)">驳回</NButton>
                </NSpace>
              </div>
            </div>
            <NEmpty v-else description="暂无待审批申请" size="small" />
          </NSpin>
        </template>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="albumModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="savingAlbum" @click="handleSaveAlbum">确定</NButton>
        </NSpace>
      </template>
    </NModal>
    <NModal v-model:show="editImageTagsModalVisible" preset="card" title="标签" style="width: 480px;">
      <NSelect
        v-model:value="imageToEditTags.tags"
        multiple
        filterable
        tag
        placeholder="输入标签，按回车键添加"
        style="width: 100%"
      />
      <template #footer>
        <NSpace justify="end">
          <NButton @click="editImageTagsModalVisible = false">取消</NButton>
          <NButton type="primary" @click="handleUpdateImageTags">确定</NButton>
        </NSpace>
      </template>
    </NModal>
    <NModal v-model:show="imageSelectModalVisible" preset="card" title="选择相册封面" style="width: 80vw; max-width: 1000px;">
      <NSpin :show="loadingImagesSelect">
        <NEmpty v-if="imagesSelect.length === 0 && !loadingImagesSelect" description="暂无图片可选" />
        <div v-else class="image-select-grid">
          <div v-for="image in imagesSelect" :key="image._id" class="image-select-item" @click="selectCoverImage(image)">
            <NCard hoverable size="small">
              <img :src="displayImageUrl(userStore.config?.site?.url as string, image.thumb || image.url, thumbWidth('select'))" :alt="image.filename" class="select-thumb" />
              <p class="select-name">{{ image.filename }}</p>
            </NCard>
          </div>
        </div>
        <div class="pagination" style="margin-top: 20px;">
          <NPagination v-model:page="currentSelect" :item-count="totalSelect" :page-size="pageSizeSelect" @update:page="fetchImagesSelect" />
        </div>
      </NSpin>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="imageSelectModalVisible = false">关闭</NButton>
        </NSpace>
      </template>
    </NModal>
    <NModal
      v-model:show="addImagesModalVisible"
      preset="card"
      :title="selectedAlbum ? `添加图片到「${selectedAlbum.name}」` : '添加图片'"
      style="width: 80vw; max-width: 1000px;"
    >
      <NSpin :show="loadingAddImages">
        <NEmpty v-if="addImagesList.length === 0 && !loadingAddImages" description="没有可加入的图片（独立图片与其他相册的图片会显示在这里）" />
        <div v-else class="image-select-grid">
          <div
            v-for="image in addImagesList"
            :key="image._id"
            class="image-select-item"
            :class="{ 'is-selected': selectedAddIds.includes(image._id) }"
            @click="toggleAddImage(image)"
          >
            <NCard hoverable size="small">
              <img :src="displayImageUrl(userStore.config?.site?.url as string, image.thumb || image.url, thumbWidth('select'))" :alt="image.filename" class="select-thumb" />
              <p class="select-name">{{ image.filename }}</p>
            </NCard>
          </div>
        </div>
        <div class="pagination" style="margin-top: 20px;">
          <NPagination v-model:page="currentAddPage" :item-count="totalAdd" :page-size="pageSizeAdd" @update:page="fetchAddImages" />
        </div>
      </NSpin>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="addImagesModalVisible = false">取消</NButton>
          <NButton type="primary" :disabled="selectedAddIds.length === 0" @click="confirmAddImages">加入 {{ selectedAddIds.length }} 张</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import type { FormInst, FormRules } from 'naive-ui';
import qs from 'qs';
import { formatDate, formatFileSize, copyImages, copyText, resolveImageUrl } from '@/stores/formatDate';
import { UploadOutlined, LinkOutlined, DownOutlined } from '@ant-design/icons-vue';
import { useUserStore } from '@/stores/user';
import axios from '@/stores/axios';
import { displayImageUrl, encodeAlbumId, thumbWidth } from '@/stores/url';
import ImageInfoModal from '@/components/ImageInfoModal.vue';
import MediaCell from '@/components/MediaCell.vue';

const userStore = useUserStore();
const route = useRoute();
const router = useRouter();
const loadingImages = ref(false);
const imagesError = ref('');
const loadingAlbums = ref(false);
const images = ref<any[]>([]);
const total = ref(0);
const current = ref(1);
const pageSize = ref(12);
const modalOpen = ref(false);
const imageInfo = ref<any>({ _id: '' });
const imageKey = ref(0);

interface MyAlbum {
  _id: string;
  name: string;
  permission: string;
  coverImage?: { _id?: string; thumb?: string; url?: string } | null;
  coverFallback?: { thumb?: string; url?: string } | null;
  imageCount?: number;
  updatedAt?: string;
  tags?: string[];
  [key: string]: any;
}

const albums = ref<MyAlbum[]>([]);
const standaloneCount = ref(0);
const selectedAlbum = ref<MyAlbum | null>(null);

const albumModalVisible = ref(false);
const isEditAlbum = ref(false);
const albumFormRef = ref<FormInst | null>(null);
const savingAlbum = ref(false);
const albumForm = ref<{
  _id: string | null;
  name: string;
  permission: string;
  coverImage: { _id?: string; thumb?: string } | null;
  accessPassword: string;
}>({
  _id: null,
  name: '',
  permission: 'public',
  coverImage: null,
  accessPassword: ''
});
const albumRules: FormRules = {
  name: { required: true, message: '请输入相册名称', trigger: ['blur', 'input'] },
  permission: { required: true, message: '请选择权限', trigger: ['blur', 'change'] }
};
const permissionOptions = [
  { label: '公开', value: 'public' },
  { label: '私有', value: 'private' },
  { label: '私域', value: 'restricted' }
];
const editImageTagsModalVisible = ref(false);
const imageToEditTags = ref<any>(null);

const imageSelectModalVisible = ref(false);
const loadingImagesSelect = ref(false);
const imagesSelect = ref<any[]>([]);
const totalSelect = ref(0);
const currentSelect = ref(1);
const pageSizeSelect = ref(20);

const getMyImages = async () => {
  loadingImages.value = true;
  imagesError.value = '';
  try {
    const params: Record<string, any> = {
      page: current.value,
      limit: pageSize.value
    };
    if (selectedAlbum.value !== undefined && selectedAlbum.value !== null) {
      params.albumId = selectedAlbum.value._id;
    } else {
      params.albumId = 'standalone';
    }
    const { data } = await axios.post('/api/auth/my', qs.stringify(params));
    images.value = data.images;
    total.value = data.total;
  } catch (error: any) {
    imagesError.value = error.response?.data?.error || '获取图片失败';
    window.$message?.error(imagesError.value);
  } finally {
    loadingImages.value = false;
  }
};

const getMyAlbums = async () => {
  loadingAlbums.value = true;
  try {
    const { data } = await axios.post('/api/auth/albums/my');
    albums.value = data.albums || [];
    standaloneCount.value = data.standaloneCount || 0;
    const targetId = String(route.query.album || '');
    if (targetId && !selectedAlbum.value) {
      const target = albums.value.find((item) => item._id === targetId);
      if (target) selectAlbum(target);
      else selectAlbum(null);
    }
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取相册失败');
  } finally {
    loadingAlbums.value = false;
  }
};

const fetchImagesSelect = async (page?: number) => {
  if (typeof page === 'number') currentSelect.value = page;
  loadingImagesSelect.value = true;
  try {
    const { data } = await axios.post(
      '/api/auth/my',
      qs.stringify({
        page: currentSelect.value,
        limit: pageSizeSelect.value
      })
    );
    imagesSelect.value = data.images;
    totalSelect.value = data.total;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取图片失败');
  } finally {
    loadingImagesSelect.value = false;
  }
};

const addImagesModalVisible = ref(false);
const loadingAddImages = ref(false);
const addImagesList = ref<any[]>([]);
const totalAdd = ref(0);
const currentAddPage = ref(1);
const pageSizeAdd = ref(20);
const selectedAddIds = ref<string[]>([]);

const fetchAddImages = async (page?: number) => {
  if (typeof page === 'number') currentAddPage.value = page;
  loadingAddImages.value = true;
  try {
    const { data } = await axios.post(
      '/api/auth/my',
      qs.stringify({
        page: currentAddPage.value,
        limit: pageSizeAdd.value
      })
    );
    // 排除已在当前相册的图片
    addImagesList.value = (data.images || []).filter((img: any) => img.album !== selectedAlbum.value?._id);
    totalAdd.value = data.total;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取图片失败');
  } finally {
    loadingAddImages.value = false;
  }
};

const showAddImagesModal = () => {
  if (!selectedAlbum.value) return;
  currentAddPage.value = 1;
  addImagesList.value = [];
  totalAdd.value = 0;
  selectedAddIds.value = [];
  fetchAddImages();
  addImagesModalVisible.value = true;
};

const toggleAddImage = (image: any) => {
  const idx = selectedAddIds.value.indexOf(image._id);
  if (idx === -1) {
    selectedAddIds.value.push(image._id);
  } else {
    selectedAddIds.value.splice(idx, 1);
  }
};

const confirmAddImages = async () => {
  if (selectedAddIds.value.length === 0) return;
  try {
    const { data } = await axios.patch('/api/auth/images/album/batch', {
      imageIds: selectedAddIds.value,
      albumId: selectedAlbum.value!._id
    });
    window.$message?.success(data.message);
    addImagesModalVisible.value = false;
    getMyImages();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const deleteImage = (image: any) => {
  window.$dialog?.warning({
    title: '确认删除',
    content: `确定要删除图片 "${image.filename}" 吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/auth/images/${image._id}`);
        window.$message?.success('删除成功');
        getMyImages();
        if (!selectedAlbum.value) {
          getMyAlbums();
        }
      } catch (error: any) {
        window.$message?.error(error.response?.data?.error || '删除失败');
      }
    }
  });
};

const showImageInfo = (image: any) => {
  const index = images.value.findIndex((item) => item._id === image._id);
  imageKey.value = index >= 0 ? index : 0;
  imageInfo.value = image;
  modalOpen.value = true;
};

const handlePageChange = (page: number) => {
  current.value = page;
  getMyImages();
};

const openAlbum = (album: MyAlbum) => {
  router.push(`/a/${encodeAlbumId(album._id)}`);
};

const selectAlbum = (album: MyAlbum | null) => {
  selectedAlbum.value = album;
  current.value = 1;
  total.value = 0;
  images.value = [];
  manageMode.value = false;
  selectedIds.value = [];
  getMyImages();
};

// 相册图片管理模式：多选增删改查
const manageMode = ref(false);
const selectedIds = ref<string[]>([]);
const isAllSelected = computed(() => images.value.length > 0 && images.value.every(img => selectedIds.value.includes(img._id)));
const moveTargetAlbums = computed(() => albums.value.filter(al => al._id !== selectedAlbum.value?._id));
const moveOptions = computed(() => moveTargetAlbums.value.map(al => ({ label: al.name, key: al._id })));

const toggleManageMode = () => {
  manageMode.value = !manageMode.value;
  selectedIds.value = [];
};

const toggleSelect = (image: any) => {
  if (!manageMode.value) return;
  const idx = selectedIds.value.indexOf(image._id);
  if (idx === -1) {
    selectedIds.value.push(image._id);
  } else {
    selectedIds.value.splice(idx, 1);
  }
};

const onSelectAllChange = (checked: boolean) => {
  const pageIds = images.value.map(img => img._id);
  if (checked) {
    selectedIds.value = Array.from(new Set([...selectedIds.value, ...pageIds]));
  } else {
    const pageSet = new Set(pageIds);
    selectedIds.value = selectedIds.value.filter(id => !pageSet.has(id));
  }
};

const clearSelect = () => {
  selectedIds.value = [];
};

const runBatchAction = async (request: Promise<any>) => {
  try {
    const { data } = await request;
    window.$message?.success(data.message);
    selectedIds.value = [];
    getMyImages();
    getMyAlbums();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const batchMoveOut = () => {
  if (!selectedIds.value.length) return;
  runBatchAction(
    axios.patch('/api/auth/images/album/batch', {
      imageIds: selectedIds.value,
      albumId: null
    })
  );
};

const handleBatchMoveMenu = (key: string) => {
  if (!selectedIds.value.length) return;
  runBatchAction(
    axios.patch('/api/auth/images/album/batch', {
      imageIds: selectedIds.value,
      albumId: key
    })
  );
};

const batchSetPublic = (isPublic: boolean) => {
  if (!selectedIds.value.length) return;
  runBatchAction(
    axios.patch('/api/auth/images/public/batch', {
      imageIds: selectedIds.value,
      isPublic
    })
  );
};

const batchDeleteImages = () => {
  if (!selectedIds.value.length) return;
  window.$dialog?.warning({
    title: '确认删除',
    content: `确定要删除选中的 ${selectedIds.value.length} 张图片吗？删除后不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await runBatchAction(
        axios.post('/api/auth/images/delete/batch', {
          imageIds: selectedIds.value
        })
      );
    }
  });
};

const copyAlbumShare = (event: Event, album: MyAlbum) => {
  const shareUrl = `${userStore.config?.site?.url}/a/${encodeAlbumId(album._id)}`;
  copyText(event, shareUrl);
};

const permissionText = (permission?: string) => {
  return ({ public: '公开', private: '私有', restricted: '私域' } as Record<string, string>)[permission || ''] || permission;
};

const showCreateAlbumModal = () => {
  isEditAlbum.value = false;
  albumForm.value = { _id: null, name: '', permission: 'public', coverImage: null, accessPassword: '' };
  albumModalVisible.value = true;
  albumFormRef.value?.restoreValidation();
};

// 私域管理状态（白名单 + 审批）
const whitelistUsername = ref('');
const whitelistLoading = ref(false);
const albumDetail = ref<any>(null);
const pendingRequests = ref<any[]>([]);
const requestsLoading = ref(false);

const fetchAlbumPrivateDetail = async (albumId: string) => {
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}`);
    albumDetail.value = data.album;
  } catch {
    albumDetail.value = null;
  }
};

const fetchPendingRequests = async (albumId: string) => {
  requestsLoading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}/access-requests`, {
      params: { status: 'pending' }
    });
    pendingRequests.value = data.requests || [];
  } catch {
    pendingRequests.value = [];
  } finally {
    requestsLoading.value = false;
  }
};

const addWhitelist = async () => {
  if (!whitelistUsername.value.trim()) {
    window.$message?.warning('请输入用户名');
    return;
  }
  whitelistLoading.value = true;
  try {
    const { data } = await axios.post(`/api/auth/albums/${albumForm.value._id}/whitelist`, {
      username: whitelistUsername.value.trim()
    });
    window.$message?.success(data.message);
    whitelistUsername.value = '';
    await fetchAlbumPrivateDetail(albumForm.value._id!);
    await fetchPendingRequests(albumForm.value._id!);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '添加失败');
  } finally {
    whitelistLoading.value = false;
  }
};

const removeWhitelist = async (user: { _id: string }) => {
  try {
    await axios.delete(`/api/auth/albums/${albumForm.value._id}/whitelist/${user._id}`);
    window.$message?.success('已移出白名单');
    await fetchAlbumPrivateDetail(albumForm.value._id!);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '移除失败');
  }
};

const approveRequest = async (request: any) => {
  try {
    await axios.patch(`/api/auth/access-requests/${request._id}`, { action: 'approve' });
    window.$message?.success('已通过申请');
    await fetchAlbumPrivateDetail(albumForm.value._id!);
    await fetchPendingRequests(albumForm.value._id!);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const rejectRequest = async (request: any) => {
  try {
    await axios.patch(`/api/auth/access-requests/${request._id}`, { action: 'reject' });
    window.$message?.success('已驳回申请');
    await fetchPendingRequests(albumForm.value._id!);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const showEditAlbumModal = (album: MyAlbum) => {
  isEditAlbum.value = true;
  albumForm.value = {
    _id: album._id,
    name: album.name,
    permission: album.permission,
    coverImage: album.coverImage || null,
    accessPassword: ''
  };
  albumModalVisible.value = true;
  albumFormRef.value?.restoreValidation();
  if (album.permission === 'restricted') {
    fetchAlbumPrivateDetail(album._id);
    fetchPendingRequests(album._id);
  } else {
    albumDetail.value = null;
    pendingRequests.value = [];
  }
};

const enterAlbumManage = () => {
  const target = albums.value.find(al => al._id === albumForm.value._id);
  albumModalVisible.value = false;
  if (!target) return;
  if (selectedAlbum.value?._id !== target._id) {
    selectAlbum(target);
  }
  manageMode.value = true;
};

const handleSaveAlbum = async () => {
  try {
    await albumFormRef.value?.validate();
  } catch {
    return;
  }
  savingAlbum.value = true;
  try {
    const submitData: Record<string, any> = {
      name: albumForm.value.name,
      permission: albumForm.value.permission,
      coverImage: albumForm.value.coverImage ? albumForm.value.coverImage._id : null
    };
    // 访问密码：创建时填写即设置；编辑时填写才修改（留空保持不变）
    if (albumForm.value.permission === 'restricted' && albumForm.value.accessPassword) {
      submitData.accessPassword = albumForm.value.accessPassword;
    }
    if (isEditAlbum.value) {
      await axios.patch(`/api/auth/albums/${albumForm.value._id}`, submitData);
      window.$message?.success('相册更新成功');
    } else {
      await axios.post('/api/auth/albums', submitData);
      window.$message?.success('相册创建成功');
    }
    albumModalVisible.value = false;
    getMyAlbums();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '保存失败');
  } finally {
    savingAlbum.value = false;
  }
};

const deleteAlbum = (album: MyAlbum) => {
  window.$dialog?.warning({
    title: '确认删除相册',
    content: `确定要删除相册 "${album.name}" 吗？相册内的图片将被移出相册，但不会被删除。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/auth/albums/${album._id}`);
        window.$message?.success('相册已删除，图片已移出');
        getMyAlbums();
        if (selectedAlbum.value && selectedAlbum.value._id === album._id) {
          selectAlbum(null);
        }
      } catch (error: any) {
        window.$message?.error(error.response?.data?.error || '删除失败');
      }
    }
  });
};

const handleMoveImage = async (imageId: string, albumId: string | null) => {
  try {
    await axios.patch(`/api/auth/images/${imageId}/album`, { albumId });
    window.$message?.success(albumId ? '图片已添加到相册' : '图片已移出相册');
    getMyImages();
    getMyAlbums();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const toggleImagePublic = async (image: any) => {
  try {
    const next = !(image.isPublic ?? true);
    const { data } = await axios.patch(`/api/auth/images/${image._id}/public`, { isPublic: next });
    image.isPublic = data.isPublic;
    window.$message?.success(data.message);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const showEditImageTagsModal = (image: any) => {
  imageToEditTags.value = image;
  editImageTagsModalVisible.value = true;
};

const handleUpdateImageTags = async () => {
  if (!imageToEditTags.value) return;
  try {
    const imageId = imageToEditTags.value._id;
    await axios.patch(`/api/auth/images/${imageId}/tags`, {
      tags: imageToEditTags.value.tags
    });
    window.$message?.success('图片标签更新成功');
    editImageTagsModalVisible.value = false;
    getMyImages();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '更新失败');
  }
};

// 「更多」下拉：按当前图片动态生成（修改相册子菜单 + 标签/公开/删除）
const moreOptions = (image: any) => [
  {
    type: 'group' as const,
    label: '修改相册',
    key: 'move-group',
    children: [
      { label: '独立图片', key: 'move:standalone', disabled: !image.album },
      ...albums.value.map(al => ({
        label: al.name,
        key: `move:${al._id}`,
        disabled: image.album === al._id
      }))
    ]
  },
  { label: image.tags?.length ? '修改标签' : '添加标签', key: 'tags' },
  { label: (image.isPublic ?? true) ? '设为私密' : '公开到图片广场', key: 'public' },
  { label: '删除图片', key: 'delete' }
];

const handleMoreMenu = (key: string, image: any) => {
  if (key.startsWith('move:')) {
    const target = key.slice(5);
    handleMoveImage(image._id, target === 'standalone' ? null : target);
    return;
  }
  if (key === 'tags') showEditImageTagsModal(image);
  else if (key === 'public') toggleImagePublic(image);
  else if (key === 'delete') deleteImage(image);
};

const showImageSelectModal = () => {
  currentSelect.value = 1;
  imagesSelect.value = [];
  totalSelect.value = 0;
  fetchImagesSelect();
  imageSelectModalVisible.value = true;
};

const selectCoverImage = (image: any) => {
  albumForm.value.coverImage = image;
  imageSelectModalVisible.value = false;
};

const removeCoverImage = () => {
  albumForm.value.coverImage = null;
};

onMounted(() => {
  if (route.query.album) {
    getMyAlbums();
  } else {
    getMyAlbums();
    selectAlbum(null);
  }
});
</script>

<style scoped>
.my-images {
  padding: 20px;
}

.card-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
}

.card-title > * {
  margin-bottom: 5px;
}

.album-list-overview,
.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 20px;
  margin-bottom: 20px;
}

.album-overview-card {
  width: 200px;
  margin-bottom: 20px;
  display: inline-block;
  margin-right: 10px;
  cursor: pointer;
}

.overview-title {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-desc {
  color: var(--stb-text-3);
  font-size: 13px;
  margin-top: 2px;
}

.album-card-actions {
  display: flex;
  justify-content: space-between;
  margin-top: 8px;
}

.none-cover {
  height: 100px;
  background-color: var(--stb-surface-soft);
  text-align: center;
  line-height: 100px;
}

.album-cover-img {
  width: 100%;
  height: 150px;
  object-fit: cover;
  display: block;
}

.image-tags {
  margin-top: 8px;
}

.image-filename {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-item {
  width: 100%;
}

.image-item.is-selected :deep(.n-card) {
  border-color: #1677ff;
  box-shadow: 0 0 0 1px #1677ff;
}

.cover-wrap {
  position: relative;
  height: 100%;
}

.cover-wrap .cover-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.select-check {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 3;
  padding: 2px 4px;
  background: var(--stb-surface);
  border-radius: 4px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
}

.manage-toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 10px 14px;
  margin-bottom: 14px;
  background: var(--stb-surface-soft);
  border: 1px solid var(--stb-border-soft);
  border-radius: 6px;
}

.manage-count {
  color: var(--stb-text-3);
  font-size: 13px;
}

.heading-actions {
  display: flex;
  gap: 8px;
}

.image-info {
  display: flex;
  justify-content: space-between;
  color: var(--stb-text-3);
  font-size: 13px;
  margin-top: 4px;
}

.image-card-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.more-trigger {
  cursor: pointer;
  color: rgba(0, 0, 0, 0.65);
}

:deep(.n-card-cover),
.album-cover-img {
  height: 150px;
}

.pagination {
  text-align: center;
  margin-top: 20px;
}

.load-error {
  margin-bottom: 12px;
}

.image-select-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
  max-height: 50vh;
  overflow-y: auto;
  padding-right: 10px;
}

.image-select-item {
  cursor: pointer;
}

.image-select-item.is-selected :deep(.n-card) {
  border-color: #1890ff;
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.25);
}

.select-thumb {
  width: 100%;
  height: 120px;
  object-fit: cover;
}

.select-name {
  text-align: center;
  margin-top: 5px;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cover-preview {
  height: 96px;
}

.album-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.form-hint {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-top: 4px;
}

.whitelist-add {
  margin-bottom: 8px;
}

.whitelist-list {
  margin-bottom: 6px;
}

.request-list {
  max-height: 180px;
  overflow-y: auto;
}

.request-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px dashed rgba(0, 0, 0, 0.12);
}

.request-user {
  font-weight: 500;
  min-width: 70px;
}

.request-msg {
  flex: 1;
  color: rgba(0, 0, 0, 0.65);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.request-time {
  color: var(--stb-text-3);
  font-size: 12px;
}

.album-updated {
  color: var(--stb-text-3);
  font-size: 12px;
}

/* 平板 768-1199 */
@media (min-width: 768px) and (max-width: 1199.98px) {
  .my-images {
    padding: 16px;
  }
}

/* 手机 <768 */
@media (max-width: 767.98px) {
  .my-images {
    padding: 12px 10px;
  }

  .album-list-overview,
  .image-grid,
  .image-select-grid {
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 12px;
  }

  .album-overview-card {
    width: 100%;
    display: block;
    margin-right: 0;
  }

  .card-title {
    flex-direction: column;
    align-items: stretch;
  }

  .album-heading {
    flex-wrap: wrap;
    gap: 8px;
  }

  .manage-toolbar {
    gap: 10px;
    padding: 10px;
  }

  .manage-toolbar :deep(.n-button),
  .heading-actions :deep(.n-button),
  .pagination :deep(.n-button),
  .more-trigger {
    min-height: 40px;
  }

  .album-cover-img,
  :deep(.n-card-cover) {
    height: 120px;
  }

  .request-item {
    flex-wrap: wrap;
    gap: 4px;
  }
}
</style>
