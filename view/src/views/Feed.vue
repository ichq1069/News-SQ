<template>
  <div class="feed-container">
    <div class="feed-section">
      <h3>我关注的相册</h3>
      <a-spin :spinning="loadingFollowed">
        <a-empty v-if="!loadingFollowed && followedAlbums.length === 0" description="还没有关注任何相册" />
        <div class="followed-grid" v-else>
          <a-card hoverable v-for="album in followedAlbums" :key="album._id" class="followed-card" @click="goAlbum(album)">
            <template #cover>
              <img v-if="album.coverImage || album.coverFallback" :src="resolveImageUrl(userStore.config.site.url, (album.coverImage || album.coverFallback).thumb)" class="followed-cover" alt="cover" />
              <div v-else class="followed-cover followed-cover-placeholder">暂无封面</div>
            </template>
            <a-card-meta :title="album.name">
              <template #description>
                <span>{{ album.imageCount || 0 }} 张 · {{ album.followerCount || 0 }} 关注</span>
              </template>
            </a-card-meta>
          </a-card>
        </div>
      </a-spin>
    </div>

    <div class="feed-section">
      <h3>最新动态</h3>
      <a-spin :spinning="loadingFeed">
        <a-empty v-if="!loadingFeed && feedImages.length === 0" description="关注相册的新图片会出现在这里">
          <template #extra>
            <a-button type="primary" @click="router.push('/gallery')">去广场发现相册</a-button>
          </template>
        </a-empty>
        <div class="feed-grid" v-else>
          <div v-for="item in feedImages" :key="item._id" class="feed-item">
            <a-card hoverable size="small">
              <template #cover>
                <MediaCell :item="item" @click="showPreview(item)" />
              </template>
              <a-card-meta>
                <template #title>
                  <span class="feed-album-name" v-if="item.album" @click="goImageAlbum(item.album)">{{ item.album.name }}</span>
                </template>
                <template #description>
                  <span class="feed-time">{{ formatTime(item.createdAt) }}</span>
                </template>
              </a-card-meta>
            </a-card>
          </div>
        </div>
        <div class="loading-more" v-if="!loadingFeed && feedImages.length < feedTotal">
          <a-button block @click="fetchFeed">加载更多</a-button>
        </div>
      </a-spin>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import axios from '@/stores/axios'
import { useUserStore } from '@/stores/user'
import { resolveImageUrl } from '@/stores/formatDate'
import MediaCell from '@/components/MediaCell.vue'

const router = useRouter()
const userStore = useUserStore()

const followedAlbums = ref([])
const loadingFollowed = ref(false)
const feedImages = ref([])
const feedTotal = ref(0)
const feedPage = ref(1)
const loadingFeed = ref(false)

const fetchFollowedAlbums = async () => {
  loadingFollowed.value = true
  try {
    const { data } = await axios.post('/api/auth/follow/albums')
    followedAlbums.value = data.albums || []
  } catch ({ response }) {
    message.error(response?.data?.error || '获取关注列表失败')
  } finally {
    loadingFollowed.value = false
  }
}

const fetchFeed = async () => {
  if (loadingFeed.value) return
  if (feedImages.value.length >= feedTotal.value && feedTotal.value > 0) return
  loadingFeed.value = true
  try {
    const { data } = await axios.post('/api/auth/follow/feed', { page: feedPage.value, limit: 20 })
    feedTotal.value = data.total
    if (feedPage.value === 1) {
      feedImages.value = data.images
    } else {
      feedImages.value.push(...data.images)
    }
    feedPage.value++
  } catch ({ response }) {
    message.error(response?.data?.error || '获取动态失败')
  } finally {
    loadingFeed.value = false
  }
}

const goAlbum = (album) => {
  const userId = album.user?._id || album.user
  if (userId) router.push(`/user/${userId}/album/${album._id}`)
}

const goImageAlbum = (album) => {
  const userId = album.user?._id || album.user
  if (userId) router.push(`/user/${userId}/album/${album._id}`)
}

const showPreview = (item) => {
  window.open(resolveImageUrl(userStore.config.site.url, item.url), '_blank')
}

const formatTime = (time) => {
  if (!time) return ''
  const diff = Date.now() - new Date(time).getTime()
  if (diff < 60 * 1000) return '刚刚'
  if (diff < 3600 * 1000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < 86400 * 1000) return `${Math.floor(diff / 3600000)} 小时前`
  if (diff < 30 * 86400 * 1000) return `${Math.floor(diff / 86400000)} 天前`
  const d = new Date(new Date(time).getTime() + 8 * 3600 * 1000)
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`
}

onMounted(() => {
  fetchFollowedAlbums()
  fetchFeed(true)
})

// 登录态变化（游客->登录）后立即刷新关注列表，避免展示缓存的空态
watch(() => userStore.token, (tok, prev) => {
  if (tok && !prev) {
    fetchFollowedAlbums()
    feedImages.value = []
    feedTotal.value = 0
    feedPage.value = 1
    fetchFeed(true)
  }
})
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

  .loading-more :deep(.ant-btn) {
    min-height: 40px;
  }
}
</style>
