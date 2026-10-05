<template>
  <div class="public-album-detail">
    <!-- 相册信息头：标题 / 图片数 / 最近更新 -->
    <div class="album-header">
      <div class="album-header-main">
        <h1 class="album-title">{{ album?.name || accessInfo?.albumName || '...' }}</h1>
        <div class="album-stats">
          <span class="stat-item">{{ totalImages }} 张图片</span>
          <span class="stat-dot">·</span>
          <span class="stat-item" :title="absoluteTime">{{ relativeTime }}更新</span>
          <span class="stat-dot owner-dot" v-if="user?.username">·</span>
          <span class="stat-item owner" v-if="user?.username">{{ user.username }}</span>
        </div>
      </div>
      <div class="album-header-actions">
        <a-select
          v-if="!accessDenied && images.length"
          v-model:value="sortOrder"
          size="small"
          class="sort-select"
          @change="handleSortChange"
        >
          <a-select-option value="desc">最新在前</a-select-option>
          <a-select-option value="asc">最早在前</a-select-option>
        </a-select>
        <a-radio-group
          v-if="!accessDenied && images.length"
          v-model:value="layout"
          button-style="solid"
          size="small"
          class="layout-switch"
        >
          <a-radio-button value="waterfall">瀑布流</a-radio-button>
          <a-radio-button value="grid">网格</a-radio-button>
        </a-radio-group>
        <a-button size="small" @click="router.go(-1)">返回</a-button>
      </div>
    </div>

    <!-- 私域授权面板 -->
    <div v-if="accessDenied" class="access-gate">
      <a-result status="lock" :sub-title="`相册「${accessInfo?.albumName || ''}」仅对授权用户开放`">
        <template #extra>
          <div class="gate-box" v-if="accessInfo?.hasPassword">
            <p>输入访问密码查看相册</p>
            <a-input-password
              v-model:value="unlockPassword"
              placeholder="访问密码"
              style="max-width: 260px; margin: 0 auto 10px;"
              @press-enter="handleUnlock"
            />
            <a-button type="primary" :loading="unlocking" @click="handleUnlock">解锁</a-button>
          </div>
          <div class="gate-box" v-if="userStore.token">
            <p v-if="accessInfo?.reason === 'request_pending'" class="pending-tip">申请已提交，等待相册创建者审批</p>
            <template v-else>
              <a-input
                v-model:value="requestMessage"
                placeholder="申请留言（可选）"
                style="max-width: 260px; margin: 0 auto 10px;"
                maxlength="200"
              />
              <a-button type="primary" :loading="requesting" @click="handleRequest">申请访问</a-button>
            </template>
          </div>
          <div class="gate-box" v-else>
            <a-button type="primary" @click="router.push('/login')">登录后申请访问</a-button>
          </div>
        </template>
      </a-result>
    </div>

    <a-spin v-else :spinning="loadingAlbum || loadingImages">
      <a-empty v-if="images.length === 0 && !loadingImages" description="暂无图片" />
      <Waterfall
        v-else-if="layout === 'waterfall'"
        :list="images"
        row-key="_id"
        :animationDuration="100"
        :animationDelay="100"
        :breakpoints="breakpoints"
      >
        <template #default="{ item, index }">
          <div class="wf-card" :style="{ aspectRatio: `${item.width || 1} / ${item.height || 1}` }">
            <a-image
              :src="resolveImageUrl(userStore?.config?.site?.url, item.thumb)"
              :preview="{ visible: false }"
              @click="openLightbox(index)"
            />
          </div>
        </template>
      </Waterfall>
      <div v-else class="image-grid">
        <div v-for="(item, index) in images" :key="item._id" class="grid-cell">
          <a-image
            class="grid-cell-image"
            :src="resolveImageUrl(userStore?.config?.site?.url, item.thumb)"
            :preview="{ visible: false }"
            @click="openLightbox(index)"
          />
        </div>
      </div>
    </a-spin>

    <div class="pagination" v-if="!accessDenied && totalImages > pageSizeImages">
      <a-pagination
        v-model:current="currentImages"
        :total="totalImages"
        :page-size="pageSizeImages"
        :show-size-changer="false"
        @change="handleImagesPageChange"
      />
    </div>

    <GalleryLightbox
      :images="lightboxImages"
      v-model:visible="lightboxVisible"
      v-model:index="lightboxIndex"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import { Waterfall } from 'vue-waterfall-plugin-next'
import 'vue-waterfall-plugin-next/dist/style.css'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import { resolveImageUrl } from '@/stores/formatDate'
import GalleryLightbox from '@/components/GalleryLightbox.vue'
import qs from 'qs'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const userId = ref(null)
const albumId = ref(null)
const user = ref(null)
const album = ref(null)
const images = ref([])
const loadingAlbum = ref(false)
const loadingImages = ref(false)

// 图片列表分页状态
const currentImages = ref(1)
const pageSizeImages = ref(20)
const totalImages = ref(0)

// 布局：瀑布流 / 网格，选择持久化到本地
const LAYOUT_KEY = 'album_share_layout'
const savedLayout = localStorage.getItem(LAYOUT_KEY)
const layout = ref(savedLayout === 'grid' ? 'grid' : 'waterfall')
watch(layout, (val) => localStorage.setItem(LAYOUT_KEY, val))

const breakpoints = {
  1920: { rowPerView: 5 },
  1200: { rowPerView: 4 },
  800: { rowPerView: 3 },
  500: { rowPerView: 2 }
}

// 时间排序：desc 最新在前 / asc 最早在前，选择持久化到本地
const SORT_KEY = 'album_share_sort'
const sortOrder = ref(localStorage.getItem(SORT_KEY) === 'asc' ? 'asc' : 'desc')

const handleSortChange = (val) => {
  localStorage.setItem(SORT_KEY, val)
  currentImages.value = 1
  fetchImagesInAlbum(albumId.value)
}

// 灯箱原图预热：列表加载完成后空闲时段把当前页原图写入浏览器缓存，
// 点开灯箱直接命中本地缓存；分页/排序切换时取消上一轮预热
let preheatToken = 0
let preheatTimer = null
const preloadOriginals = (list) => {
  const token = ++preheatToken
  clearTimeout(preheatTimer)
  preheatTimer = setTimeout(() => {
    const urls = list
      .map((item) => resolveImageUrl(userStore?.config?.site?.url, item.url))
      .filter(Boolean)
    let nextIndex = 0
    const pull = () => {
      if (token !== preheatToken || nextIndex >= urls.length) return
      const img = new Image()
      img.onload = img.onerror = pull
      img.src = urls[nextIndex++]
    }
    // 并发 2 路，低优先级下载不抢首屏缩略图带宽
    pull()
    pull()
  }, 500)
}

watch(images, (list) => {
  if (list.length) preloadOriginals(list)
  if (lightboxIndex.value >= list.length) {
    lightboxIndex.value = Math.max(0, list.length - 1)
  }
})

// 灯箱：全屏大图 + 左右切换 + 缩略图条
const lightboxVisible = ref(false)
const lightboxIndex = ref(0)
const lightboxImages = computed(() => images.value.map((item) => ({
  src: resolveImageUrl(userStore?.config?.site?.url, item.url),
  thumb: resolveImageUrl(userStore?.config?.site?.url, item.thumb)
})))

const openLightbox = (i) => {
  lightboxIndex.value = i
  lightboxVisible.value = true
}

// 相册最近更新时间
const absoluteTime = computed(() => {
  const t = album.value?.updatedAt
  if (!t) return ''
  const d = new Date(t)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
})

const relativeTime = computed(() => {
  const t = album.value?.updatedAt
  if (!t) return '—'
  const d = new Date(t)
  const diff = Date.now() - d.getTime()
  if (diff < 60 * 1000) return '刚刚'
  if (diff < 60 * 60 * 1000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < 24 * 60 * 60 * 1000) return `${Math.floor(diff / 3600000)} 小时前`
  if (diff < 30 * 24 * 60 * 60 * 1000) return `${Math.floor(diff / 86400000)} 天前`
  // 超过 30 天回落绝对日期，固定北京时间（UTC+8）
  const bj = new Date(d.getTime() + 8 * 3600 * 1000)
  return `${bj.getUTCFullYear()}-${String(bj.getUTCMonth() + 1).padStart(2, '0')}-${String(bj.getUTCDate()).padStart(2, '0')}`
})

// 私域授权状态
const accessDenied = ref(false)
const accessInfo = ref(null)
const unlockPassword = ref('')
const unlocking = ref(false)
const requestMessage = ref('')
const requesting = ref(false)

const tokenKey = () => `album_access_${albumId.value}`

const albumAccessHeaders = () => {
  const token = localStorage.getItem(tokenKey())
  return token ? { 'x-album-access-token': token } : {}
}

// 获取相册所属用户基本信息
const fetchUserInfo = async (id) => {
  try {
    const { data } = await axios.post(`/api/public/users/${id}`)
    user.value = data
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

// 获取相册内的图片列表
const fetchImagesInAlbum = async (id) => {
  loadingImages.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${id}/images`, qs.stringify({
      page: currentImages.value,
      limit: pageSizeImages.value,
      sort: sortOrder.value
    }), { headers: albumAccessHeaders() })
    images.value = data.images
    totalImages.value = data.total
    album.value = data.album
    accessDenied.value = false
  } catch ({ response }) {
    if (response?.status === 401) {
      images.value = []
      totalImages.value = 0
      accessDenied.value = true
      accessInfo.value = response.data
      album.value = { name: response.data?.albumName }
    } else {
      message.error(response?.data?.error)
    }
  } finally {
    loadingImages.value = false
  }
}

// 提交访问密码
const handleUnlock = async () => {
  if (!unlockPassword.value) {
    message.warning('请输入访问密码')
    return
  }
  unlocking.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/unlock`, {
      password: unlockPassword.value
    })
    localStorage.setItem(tokenKey(), data.token)
    unlockPassword.value = ''
    message.success('解锁成功')
    fetchImagesInAlbum(albumId.value)
  } catch ({ response }) {
    message.error(response?.data?.error || '解锁失败')
  } finally {
    unlocking.value = false
  }
}

// 提交访问申请
const handleRequest = async () => {
  requesting.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/access-request`, {
      message: requestMessage.value
    })
    message.success(data.message)
    accessInfo.value = { ...(accessInfo.value || {}), reason: 'request_pending' }
    requestMessage.value = ''
  } catch ({ response }) {
    message.error(response?.data?.error || '申请失败')
  } finally {
    requesting.value = false
  }
}

// 处理图片列表分页变化
const handleImagesPageChange = (page) => {
  currentImages.value = page
  fetchImagesInAlbum(albumId.value)
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

onMounted(() => {
  userId.value = route.params.userId
  albumId.value = route.params.albumId
  currentImages.value = 1
  fetchUserInfo(userId.value)
  fetchImagesInAlbum(albumId.value)
})
</script>

<style scoped>
.public-album-detail {
  padding: 16px;
  max-width: 1200px;
  margin: 0 auto;
}

.album-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.album-title {
  font-size: 22px;
  font-weight: 600;
  line-height: 1.3;
  margin: 0 0 6px;
  word-break: break-word;
}

.album-stats {
  color: rgba(0, 0, 0, 0.45);
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.stat-dot {
  color: rgba(0, 0, 0, 0.25);
}

.album-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
  flex-wrap: wrap;
}

.sort-select {
  width: 112px;
}

.access-gate {
  padding: 30px 0 10px;
  text-align: center;
}

.gate-box {
  margin-top: 14px;
}

.gate-box p {
  margin-bottom: 8px;
}

.pending-tip {
  color: #faad14;
}

.wf-card {
  overflow: hidden;
}

.wf-card :deep(.ant-image) {
  width: 100%;
  height: 100%;
}

.wf-card :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* 网格视图：等比方格 + 自适应列数 */
.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 8px;
}

.grid-cell {
  position: relative;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border-radius: 4px;
}

.grid-cell :deep(.ant-image) {
  width: 100%;
  height: 100%;
}

.grid-cell-image {
  width: 100%;
  height: 100%;
}

.grid-cell :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.pagination {
  margin-top: 20px;
  text-align: center;
}

/* H5 / 小屏适配 */
@media screen and (max-width: 768px) {
  .public-album-detail {
    padding: 12px;
  }

  .album-header {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }

  .album-title {
    font-size: 18px;
  }

  .album-header-actions {
    justify-content: space-between;
  }

  .sort-select {
    flex: 1;
    width: auto;
  }

  .layout-switch {
    flex: 1;
  }

  .layout-switch :deep(.ant-radio-button-wrapper) {
    flex: 1;
    text-align: center;
  }

  .image-grid {
    grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
    gap: 6px;
  }

  .pagination :deep(.ant-pagination-item) {
    min-width: 32px;
    height: 32px;
    line-height: 32px;
  }
}

@media screen and (max-width: 400px) {
  .image-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
