<template>
  <div class="gallery-container">
    <div class="gallery-toolbar">
      <NRadioGroup v-model:value="viewMode" size="small">
        <NRadioButton value="images">单图</NRadioButton>
        <NRadioButton value="albums">图集</NRadioButton>
      </NRadioGroup>
      <NRadioGroup v-if="viewMode === 'images'" v-model:value="layout" size="small">
        <NRadioButton value="waterfall">瀑布流</NRadioButton>
        <NRadioButton value="grid">网格</NRadioButton>
        <NRadioButton value="list">列表</NRadioButton>
      </NRadioGroup>
      <NSelect
        v-if="viewMode === 'images'"
        v-model:value="searchTags"
        class="tag-search"
        multiple
        filterable
        tag
        placeholder="按标签搜索"
        @update:value="handleTagSearch"
      />
    </div>
    <div class="gallery-content">
      <div v-if="viewMode === 'images'" class="images-view">
        <NSpin :show="loading">
          <Waterfall v-if="images.length && layout === 'waterfall'" :list="images" row-key="_id" :animationDuration="100" :animationDelay="100" :breakpoints="breakpoints">
            <template #default="{ item, index }">
              <div class="wf-card-img" :style="{ aspectRatio: `${item.width || 1} / ${item.height || 1}` }">
                <MediaCell :item="item" @click="setImageInfo(item, index)" />
              </div>
              <div class="image-item-tags">
                <NTag v-if="item.album" type="info" class="album-tag" size="small" @click.stop="goImageAlbum(item)">图集·{{ item.album.name }}</NTag>
                <NTag v-for="tag in item.tags" :key="tag" size="small" @click="clickTag(tag)">
                  {{ tag }}
                </NTag>
              </div>
            </template>
          </Waterfall>
          <div v-else-if="images.length && layout === 'grid'" class="image-grid-view">
            <div class="grid-cell" v-for="(item, index) in images" :key="item._id">
              <MediaCell :item="item" @click="setImageInfo(item, index)" />
              <div class="image-item-tags">
                <NTag v-if="item.album" type="info" class="album-tag" size="small" @click.stop="goImageAlbum(item)">图集·{{ item.album.name }}</NTag>
                <NTag v-for="tag in item.tags" :key="tag" size="small" @click="clickTag(tag)">
                  {{ tag }}
                </NTag>
              </div>
            </div>
          </div>
          <div v-else-if="images.length && layout === 'list'" class="image-list-view">
            <div class="list-row" v-for="(item, index) in images" :key="item._id">
              <MediaCell class="list-thumb" :item="item" :width="thumbWidth('select')" @click="setImageInfo(item, index)" />
              <div class="list-meta">
                <div class="list-meta-type">{{ imageStoreType[item.type || ''] || item.type }}</div>
                <div class="image-item-tags image-item-tags-left">
                  <NTag v-if="item.album" type="info" class="album-tag" size="small" @click.stop="goImageAlbum(item)">图集·{{ item.album.name }}</NTag>
                  <NTag v-for="tag in item.tags" :key="tag" size="small" @click="clickTag(tag)">
                    {{ tag }}
                  </NTag>
                </div>
              </div>
            </div>
          </div>
          <NEmpty v-else-if="is404 && !loading" class="gallery-empty" description="图片广场空空如也，快来上传你的第一张图片吧~">
            <template #icon>
              <img :src="erro404" class="gallery-empty-icon" alt="空" />
            </template>
          </NEmpty>
          <NEmpty v-else-if="images.length === 0 && !loading && searchTags.length > 0" class="gallery-empty" description="没有找到匹配的图片，请尝试其他标签">
            <template #icon>
              <img :src="erro404" class="gallery-empty-icon" alt="空" />
            </template>
          </NEmpty>
        </NSpin>
        <div class="loading-more" v-if="!loading && images.length > 0 && images.length < total">
          <NButton class="loading-more-button" @click="fetchImages">加载更多</NButton>
        </div>
      </div>
      <div v-else class="album-grid-wrap">
        <div class="album-toolbar" v-if="viewMode === 'albums'">
          <NSelect style="width: 160px;" :value="albumSort" :options="sortOptions" @update:value="handleSortChange" />
          <NInput
            v-model:value="albumKeyword"
            style="width: 220px;"
            placeholder="搜索相册名称"
            clearable
            @update:value="handleKeywordSearch"
          />
          <NButton type="primary" @click="handleKeywordSearch(albumKeyword)">搜索</NButton>
        </div>
        <NSpin :show="loadingAlbums">
          <NEmpty v-if="!loadingAlbums && publicAlbums.length === 0" description="暂无公开图集" />
          <div class="album-grid" v-else>
            <NCard v-for="album in publicAlbums" :key="album._id" class="album-card" hoverable @click="goAlbumPage(album)">
              <template #cover>
                <div class="album-cover-wrap">
                  <img v-if="album.coverImage || album.coverFallback" :src="resolveImageUrl(userStore.config?.site?.url as string, (album.coverImage || album.coverFallback)?.thumb)" class="album-cover" alt="cover" />
                  <div v-else class="album-cover album-cover-placeholder">暂无封面</div>
                  <NTag v-if="album.permission === 'restricted'" type="warning" size="small" class="restricted-badge">私域</NTag>
                </div>
              </template>
              <span class="album-name">{{ album.name }}</span>
              <div class="album-meta">
                <span>{{ album.user?.username || '未知用户' }}</span>
                <span class="album-count">{{ album.imageCount || 0 }} 张</span>
              </div>
              <div class="album-meta-sub">
                <span>{{ formatTime(album.updatedAt) }}更新</span>
                <span class="album-count">{{ album.followerCount || 0 }} 关注</span>
              </div>
              <div class="album-actions" @click.stop>
                <NButton
                  v-if="userStore.token"
                  size="small"
                  :type="followedIds.includes(album._id) ? 'default' : 'primary'"
                  @click="toggleFollow(album)"
                >
                  {{ followedIds.includes(album._id) ? '已关注' : '关注' }}
                </NButton>
              </div>
            </NCard>
          </div>
          <div class="loading-more" v-if="!loadingAlbums && publicAlbums.length < albumTotal">
            <NButton class="loading-more-button" @click="fetchAlbums">加载更多</NButton>
          </div>
        </NSpin>
      </div>
      <ImageInfoModal v-model="modalOpen" v-model:imageInfo="imageInfo" v-model:imageKey="imageKey" :images="images" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import axios from '@/stores/axios';
import qs from 'qs';
import { useUserStore } from '@/stores/user';
import { resolveImageUrl, imageStoreType } from '@/stores/formatDate';
import { Waterfall } from 'vue-waterfall-plugin-next';
import 'vue-waterfall-plugin-next/dist/style.css';
import erro404 from '@/assets/404.svg';
import ImageInfoModal from '@/components/ImageInfoModal.vue';
import MediaCell from '@/components/MediaCell.vue';
import { thumbWidth } from '@/stores/url';

const userStore = useUserStore();
const router = useRouter();

interface GalleryImage {
  _id: string;
  width?: number;
  height?: number;
  type?: string;
  tags?: string[];
  album?: { _id: string; name: string; user?: any } | null;
  [key: string]: any;
}

interface PublicAlbum {
  _id: string;
  name: string;
  user?: any;
  imageCount?: number;
  followerCount?: number;
  permission?: string;
  coverImage?: { thumb?: string } | null;
  coverFallback?: { thumb?: string } | null;
  updatedAt?: string;
  [key: string]: any;
}

// 展示模式：单图瀑布流 / 图集网格
const viewMode = ref<'images' | 'albums'>('images');

// 单图布局：瀑布流 / 网格 / 列表，选择持久化到本地
const LAYOUT_MODES = ['waterfall', 'grid', 'list'] as const;
const savedLayout = localStorage.getItem('galleryLayout');
const layout = ref<string>(savedLayout && LAYOUT_MODES.includes(savedLayout as any) ? savedLayout : 'waterfall');
watch(layout, value => {
  localStorage.setItem('galleryLayout', value);
});

// 状态变量
const images = ref<GalleryImage[]>([]);
const page = ref(1);
const total = ref(0);
const loading = ref(false);
const is404 = ref(false);
const modalOpen = ref(false);
const imageInfo = ref<GalleryImage>({ _id: '' });
const imageKey = ref(0);

// 图集模式状态
const publicAlbums = ref<PublicAlbum[]>([]);
const albumTotal = ref(0);
const albumPage = ref(1);
const loadingAlbums = ref(false);
const albumSort = ref('updatedAt');
const followedIds = ref<string[]>([]);
const albumKeyword = ref('');

const sortOptions = [
  { label: '最近更新', value: 'updatedAt' },
  { label: '图片数量', value: 'imageCount' },
  { label: '关注数量', value: 'followerCount' },
  { label: '创建时间', value: 'createdAt' }
];

// 我关注的相册 id 集合（登录时）
const fetchFollowedIds = async () => {
  if (!userStore.token) return;
  try {
    const { data } = await axios.post('/api/auth/follow/albums');
    followedIds.value = (data.albums || []).map((a: any) => a._id);
  } catch {
    /* 关注态获取失败不阻塞列表 */
  }
};

const handleSortChange = (value: string) => {
  albumSort.value = value;
  albumPage.value = 1;
  albumTotal.value = 0;
  publicAlbums.value = [];
  fetchAlbums();
};

const handleKeywordSearch = (value: string | null) => {
  albumKeyword.value = value || '';
  albumPage.value = 1;
  albumTotal.value = 0;
  publicAlbums.value = [];
  fetchAlbums();
};

const toggleFollow = async (album: PublicAlbum) => {
  if (!userStore.token) {
    window.$message?.info('请先登录');
    return;
  }
  try {
    const { data } = await axios.post(`/api/auth/albums/${album._id}/follow`);
    album.followerCount = data.followerCount;
    if (data.following) {
      followedIds.value.push(album._id);
      window.$message?.success('已关注');
    } else {
      followedIds.value = followedIds.value.filter(id => id !== album._id);
      window.$message?.success('已取消关注');
    }
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '操作失败');
  }
};

const formatTime = (time?: string) => {
  if (!time) return '—';
  const d = new Date(time);
  const diff = Date.now() - d.getTime();
  if (diff < 60 * 1000) return '刚刚';
  if (diff < 60 * 60 * 1000) return `${Math.floor(diff / 60000)} 分钟前`;
  if (diff < 24 * 60 * 60 * 1000) return `${Math.floor(diff / 3600000)} 小时前`;
  if (diff < 30 * 24 * 60 * 60 * 1000) return `${Math.floor(diff / 86400000)} 天前`;
  // 超过 30 天回落绝对日期，固定北京时间（UTC+8）
  const bj = new Date(d.getTime() + 8 * 3600 * 1000);
  return `${bj.getUTCFullYear()}-${String(bj.getUTCMonth() + 1).padStart(2, '0')}-${String(bj.getUTCDate()).padStart(2, '0')}`;
};

const breakpoints = {
  1920: {
    rowPerView: 5
  },
  1200: {
    rowPerView: 4
  },
  // 768 与全站平板档对齐：768-1199 三列，手机两列
  768: {
    rowPerView: 3
  },
  500: {
    rowPerView: 2
  }
};

// 标签搜索状态
const searchTags = ref<string[]>([]);

// 获取公开图集列表
const fetchAlbums = async () => {
  if (loadingAlbums.value) return;
  if (publicAlbums.value.length >= albumTotal.value && albumTotal.value > 0) return;
  loadingAlbums.value = true;
  try {
    const { data } = await axios.post(
      '/api/public/albums',
      qs.stringify({
        page: albumPage.value,
        limit: 12,
        sort: albumSort.value,
        keyword: albumKeyword.value
      })
    );
    albumTotal.value = data.total;
    if (albumPage.value === 1) {
      publicAlbums.value = data.albums;
    } else {
      publicAlbums.value.push(...data.albums);
    }
    albumPage.value++;
  } catch (error: any) {
    console.error('获取图集列表失败:', error);
    window.$message?.error('获取图集列表失败');
  } finally {
    loadingAlbums.value = false;
  }
};

// 进入图集分享页
const goAlbumPage = (album: PublicAlbum) => {
  const userId = album.user?._id || album.user;
  if (!userId) return;
  router.push(`/user/${userId}/album/${album._id}`);
};

// 图片上的图集标签跳转（后端仅在相册公开时返回 album）
const goImageAlbum = (item: GalleryImage) => {
  const userId = item.album?.user?._id || item.album?.user;
  if (!item.album || !userId) return;
  router.push(`/user/${userId}/album/${item.album._id}`);
};

watch(viewMode, mode => {
  if (mode === 'albums' && publicAlbums.value.length === 0) {
    albumPage.value = 1;
    albumTotal.value = 0;
    fetchAlbums();
    fetchFollowedIds();
  }
});

// 获取图片信息
const setImageInfo = (image: GalleryImage, index: number) => {
  imageInfo.value = image;
  modalOpen.value = true;
  imageKey.value = index;
};

// 获取图片列表
const fetchImages = async () => {
  if (!loading.value && images.value.length >= total.value && total.value > 0) {
    return;
  }
  loading.value = true;
  is404.value = false; // 重置状态
  try {
    const { data } = await axios.post(
      '/api/images',
      qs.stringify({
        page: page.value,
        limit: 20,
        tags: searchTags.value
      })
    );
    total.value = data.total;
    if (page.value === 1) {
      images.value = data.images;
    } else {
      images.value.push(...data.images);
    }
    page.value++; // 准备下一页
    // 判断是否为空
    if (images.value.length === 0 && total.value === 0 && searchTags.value.length === 0) {
      is404.value = true;
    } else {
      is404.value = false;
    }
  } catch (error: any) {
    console.error('获取图片列表失败:', error);
    window.$message?.error('获取图片列表失败');
    is404.value = true;
  } finally {
    loading.value = false;
  }
};

const clickTag = (tag: string) => {
  searchTags.value.push(tag);
  handleTagSearch();
};

// 处理标签搜索
const handleTagSearch = () => {
  page.value = 1; // 搜索时重置页码到第一页
  total.value = 0; // 重置总数
  images.value = []; // 清空当前图片列表
  fetchImages(); // 重新获取图片列表
};

onMounted(() => {
  // 初始加载时，先设置page为1，然后调用fetchImages
  page.value = 1;
  fetchImages();
  fetchFollowedIds();
});
</script>

<style scoped>
.gallery-container {
  padding: 24px;
}

/* 单图三模式布局 */
.images-view {
  min-height: 300px;
}

/* 瀑布流卡片：加载前按原图比例占位，避免测量高度为 0 导致重叠 */
.wf-card-img {
  width: 100%;
  overflow: hidden;
  border-radius: 4px;
  background: #fafafa;
}

.wf-card-img :deep(.ant-image),
.wf-card-img :deep(img) {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.image-grid-view {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 16px;
}

.grid-cell {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.image-list-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.list-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 10px 14px;
  border: 1px solid #f0f0f0;
  border-radius: 8px;
  background: #fff;
}

.list-thumb {
  width: 96px;
  height: 64px;
  flex: none;
}

.list-thumb :deep(.ant-image),
.list-thumb :deep(img) {
  width: 96px;
  height: 64px;
  display: block;
  object-fit: cover;
  border-radius: 4px;
}

.list-meta {
  flex: 1;
  min-width: 0;
}

.list-meta-type {
  color: #888;
  font-size: 12px;
  margin-bottom: 4px;
}

.loading-more {
  text-align: center;
  margin-top: 12px;
  height: 32px;
  line-height: 32px;
}

.loading-more-button {
  width: 100%;
}

.waterfall-list {
  background-color: transparent;
}

/* 添加图片下方标签样式 */
.image-item-tags {
  margin-top: 5px;
  text-align: center;
}

.image-item-tags-left {
  text-align: left;
}

.album-tag {
  cursor: pointer;
}

.album-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 16px;
}

.album-cover-wrap {
  position: relative;
}

.album-cover {
  width: 100%;
  height: 160px;
  object-fit: cover;
  display: block;
}

.album-cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f5f5;
  color: rgba(0, 0, 0, 0.45);
}

.album-name {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.album-count {
  margin-left: 8px;
  color: rgba(0, 0, 0, 0.45);
}

.album-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 14px;
}

.restricted-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 1;
}

.album-card {
  position: relative;
  cursor: pointer;
}

.album-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 6px;
}

.album-meta-sub {
  display: flex;
  justify-content: space-between;
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
  margin-top: 2px;
}

.album-actions {
  margin-top: 8px;
  text-align: right;
}

/* 顶部工具栏：radio + 标签搜索，窄屏换行 */
.gallery-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}

.gallery-toolbar .tag-search {
  width: 300px;
}

.gallery-empty {
  padding: 60px 0;
}

.gallery-empty-icon {
  width: 120px;
}

/* 平板 768-1199 */
@media (min-width: 768px) and (max-width: 1199.98px) {
  .gallery-container {
    padding: 20px 16px;
  }
}

/* 手机 <768 */
@media (max-width: 767.98px) {
  .gallery-container {
    padding: 12px 10px;
  }

  .gallery-toolbar {
    gap: 8px;
    margin-bottom: 14px;
  }

  .gallery-toolbar .tag-search {
    width: 100%;
  }

  .image-grid-view,
  .album-grid {
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 10px;
  }

  .list-row {
    gap: 10px;
    padding: 8px 10px;
  }

  .list-thumb,
  .list-thumb :deep(img) {
    width: 76px;
    height: 56px;
  }

  .album-cover {
    height: 120px;
  }

  .album-toolbar {
    justify-content: stretch;
  }

  .loading-more {
    height: 40px;
    line-height: 40px;
  }
}
</style>
