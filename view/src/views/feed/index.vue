<template>
  <div class="feed-container">
    <div class="feed-section">
      <div class="feed-section-head">
        <h3>我的相册</h3>
        <NButton v-if="followedError" size="small" quaternary @click="fetchFollowedAlbums">重试</NButton>
      </div>
      <NSpin :show="loadingFollowed">
        <NAlert v-if="followedError && !loadingFollowed" type="error" :title="followedError" class="feed-error">
          点击右上角「重试」重新加载
        </NAlert>
        <NEmpty v-else-if="!loadingFollowed && followedAlbums.length === 0" description="还没有创建相册">
          <template #extra>
            <NButton type="primary" @click="router.push('/my')">去创建相册</NButton>
          </template>
        </NEmpty>
        <div class="followed-grid" v-else>
          <NCard v-for="album in followedAlbums" :key="album._id" class="followed-card" hoverable @click="goAlbum(album)">
            <template #cover>
              <img v-if="album.coverImage || album.coverFallback" :src="resolveImageUrl(userStore.config?.site?.url as string, (album.coverImage || album.coverFallback)?.thumb)" class="followed-cover" alt="" />
              <div v-else class="followed-cover followed-cover-placeholder">暂无封面</div>
            </template>
            <span class="followed-name">{{ album.name }}</span>
            <div class="followed-meta">{{ album.imageCount || 0 }} 张</div>
          </NCard>
        </div>
      </NSpin>
    </div>

    <div class="feed-section">
      <div class="feed-section-head">
        <h3>我的动态</h3>
        <NButton v-if="feedError" size="small" quaternary @click="reloadFeed">重试</NButton>
      </div>
      <NSpin :show="loadingFeed">
        <NAlert v-if="feedError && !loadingFeed && feedImages.length === 0" type="error" :title="feedError" class="feed-error">
          点击右上角「重试」重新加载
        </NAlert>
        <NEmpty v-else-if="!loadingFeed && feedImages.length === 0" description="上传的图片会出现在这里">
          <template #extra>
            <NButton type="primary" @click="router.push('/my')">去我的图片</NButton>
          </template>
        </NEmpty>
        <div class="feed-grid" v-else>
          <div v-for="(item, index) in feedImages" :key="item._id" class="feed-item">
            <NCard hoverable size="small">
              <template #cover>
                <MediaCell :item="item" :width="thumbWidth('cover')" @click="showPreview(index)" />
              </template>
              <span class="feed-album-name" v-if="item.album" @click="goImageAlbum(item.album)">{{ item.album.name }}</span>
              <div class="feed-time">{{ formatTime(item.createdAt) }}</div>
            </NCard>
          </div>
        </div>
        <div class="loading-more" v-if="!loadingFeed && feedImages.length < feedTotal">
          <NButton block @click="fetchFeed">加载更多</NButton>
        </div>
      </NSpin>
    </div>

    <GalleryLightbox
      :images="lightboxImages"
      :loading="loadingFeed"
      v-model:visible="lightboxVisible"
      v-model:index="lightboxIndex"
      @at-end="handleLightboxEnd"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import axios from '@/stores/axios';
import { useUserStore } from '@/stores/user';
import { resolveImageUrl } from '@/stores/formatDate';
import MediaCell from '@/components/MediaCell.vue';
import { thumbWidth } from '@/stores/url';
import GalleryLightbox from '@/components/GalleryLightbox.vue';
import { buildImageChain } from '@/stores/imageFallback';

const router = useRouter();
const userStore = useUserStore();

interface FeedAlbum {
  _id: string;
  name?: string;
  user?: any;
  imageCount?: number;
  followerCount?: number;
  coverImage?: { thumb?: string } | null;
  coverFallback?: { thumb?: string } | null;
  [key: string]: any;
}

interface FeedImage {
  _id: string;
  url?: string;
  album?: FeedAlbum | null;
  createdAt?: string;
  [key: string]: any;
}

const followedAlbums = ref<FeedAlbum[]>([]);
const loadingFollowed = ref(false);
const followedError = ref('');
const feedImages = ref<FeedImage[]>([]);
const feedTotal = ref(0);
const feedPage = ref(1);
const loadingFeed = ref(false);
const feedError = ref('');

const fetchFollowedAlbums = async () => {
  loadingFollowed.value = true;
  followedError.value = '';
  try {
    const { data } = await axios.post('/api/auth/albums/my');
    followedAlbums.value = data.albums || [];
  } catch (error: any) {
    followedError.value = error.response?.data?.error || '获取我的相册失败';
    window.$message?.error(followedError.value);
  } finally {
    loadingFollowed.value = false;
  }
};

const fetchFeed = async () => {
  if (loadingFeed.value) return;
  if (feedImages.value.length >= feedTotal.value && feedTotal.value > 0) return;
  loadingFeed.value = true;
  feedError.value = '';
  try {
    const { data } = await axios.post('/api/auth/follow/feed', { page: feedPage.value, limit: 20 });
    feedTotal.value = data.total;
    if (feedPage.value === 1) {
      feedImages.value = data.images;
    } else {
      feedImages.value.push(...data.images);
    }
    feedPage.value++;
  } catch (error: any) {
    feedError.value = error.response?.data?.error || '获取动态失败';
    window.$message?.error(feedError.value);
  } finally {
    loadingFeed.value = false;
  }
};

// 出错后重试：回到第一页重新拉取，避免分页游标错乱
const reloadFeed = () => {
  feedPage.value = 1;
  feedTotal.value = 0;
  fetchFeed();
};

const goAlbum = (album: FeedAlbum) => {
  if (album.permission && album.permission !== 'public') {
    router.push(`/my?album=${album._id}`);
    return;
  }
  const userId = album.user?._id || album.user;
  if (userId) router.push(`/user/${userId}/album/${album._id}`);
};

const goImageAlbum = (album: FeedAlbum) => {
  if (album.permission && album.permission !== 'public') {
    router.push(`/my?album=${album._id}`);
    return;
  }
  const userId = album.user?._id || album.user;
  if (userId) router.push(`/user/${userId}/album/${album._id}`);
};

const lightboxVisible = ref(false);
const lightboxIndex = ref(0);
const lightboxImages = computed(() =>
  feedImages.value.map(item => ({
    src: resolveImageUrl(userStore.config?.site?.url as string, item.url),
    thumb: item.thumb ? resolveImageUrl(userStore.config?.site?.url as string, item.thumb) : '',
    mediaType: item.mediaType,
    chain: buildImageChain(item, userStore.config?.site?.url as string)
  }))
);

const showPreview = (index: number) => {
  lightboxIndex.value = index;
  lightboxVisible.value = true;
};

const handleLightboxEnd = async () => {
  const endedAt = feedImages.value.length - 1;
  const before = feedImages.value.length;
  await fetchFeed();
  if (feedImages.value.length > before && lightboxIndex.value === endedAt) lightboxIndex.value += 1;
};

const formatTime = (time?: string) => {
  if (!time) return '';
  const diff = Date.now() - new Date(time).getTime();
  if (diff < 60 * 1000) return '刚刚';
  if (diff < 3600 * 1000) return `${Math.floor(diff / 60000)} 分钟前`;
  if (diff < 86400 * 1000) return `${Math.floor(diff / 3600000)} 小时前`;
  if (diff < 30 * 86400 * 1000) return `${Math.floor(diff / 86400000)} 天前`;
  const d = new Date(new Date(time).getTime() + 8 * 3600 * 1000);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
};

onMounted(() => {
  fetchFollowedAlbums();
  fetchFeed();
});

// 登录态变化（游客->登录）后立即刷新我的相册，避免展示缓存的空态
watch(
  () => userStore.token,
  (tok, prev) => {
    if (tok && !prev) {
      fetchFollowedAlbums();
      feedImages.value = [];
      feedTotal.value = 0;
      feedPage.value = 1;
      fetchFeed();
    }
  }
);
</script>

<style scoped>
.feed-container {
  padding: 24px;
  max-width: 1200px;
  margin: 0 auto;
}

.feed-section {
  margin-bottom: 32px;
}

.feed-section h3 {
  margin-bottom: 16px;
}

.feed-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.feed-section-head h3 {
  margin-bottom: 0;
}

.feed-error {
  margin-bottom: 4px;
}

.followed-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 14px;
}

.followed-cover {
  width: 100%;
  height: 110px;
  object-fit: cover;
  display: block;
}

.followed-cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f5f5;
  color: rgba(0, 0, 0, 0.45);
}

.followed-name {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.followed-meta {
  margin-top: 4px;
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
}

.feed-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 14px;
}

.feed-album-name {
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.feed-time {
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
  margin-top: 4px;
}

.loading-more {
  margin-top: 16px;
}

/* 平板 768-1199 */
@media (min-width: 768px) and (max-width: 1199.98px) {
  .feed-container {
    padding: 20px 16px;
  }
}

/* 手机 <768 */
@media (max-width: 767.98px) {
  .feed-container {
    padding: 14px 12px;
  }

  .followed-grid,
  .feed-grid {
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 10px;
  }

  .followed-cover {
    height: 96px;
  }

  .loading-more :deep(.n-button) {
    min-height: 40px;
  }
}
</style>
