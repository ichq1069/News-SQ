<template>
  <div class="public-album-detail">
    <a-config-provider :theme="{ algorithm: theme.darkAlgorithm }">
      <!-- 吸顶栏：返回 / 相册信息 / 视图切换 -->
      <header class="album-bar">
        <div class="bar-inner">
          <button v-if="canGoBack" class="bar-back" type="button" aria-label="返回" @click="router.go(-1)">
            <ArrowLeftOutlined />
          </button>
          <div class="bar-info">
            <div class="bar-title">{{ album?.name || accessInfo?.albumName || '...' }}</div>
            <div class="bar-meta" v-if="!accessDenied && totalImages">
              <span :title="absoluteTime">{{ totalImages }} 张图片</span>
              <span class="dot">·</span>
              <span :title="absoluteTime">{{ relativeTime }}更新</span>
              <template v-if="ownerName">
                <span class="dot">·</span>
                <span>{{ ownerName }}</span>
              </template>
            </div>
          </div>
          <a-radio-group
            v-if="!accessDenied && images.length"
            v-model:value="layout"
            button-style="solid"
            size="small"
            class="view-switch"
          >
            <a-radio-button value="waterfall">瀑布流</a-radio-button>
            <a-radio-button value="grid">网格</a-radio-button>
          </a-radio-group>
        </div>
      </header>

      <div class="album-body">
        <!-- 工具行：时间排序 -->
        <div class="toolbar" v-if="!accessDenied && images.length">
          <a-select
            v-model:value="sortOrder"
            size="small"
            class="sort-select"
            @change="handleSortChange"
          >
            <a-select-option value="desc">最新在前</a-select-option>
            <a-select-option value="asc">最早在前</a-select-option>
          </a-select>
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
                  class="gate-input"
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
                    class="gate-input"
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

        <!-- 图片列表 -->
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
      </div>

      <GalleryLightbox
        :images="lightboxImages"
        :loading="loadingMore"
        v-model:visible="lightboxVisible"
        v-model:index="lightboxIndex"
        @at-start="ensurePrevPage"
        @at-end="ensureNextPage"
      />
    </a-config-provider>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message, theme } from 'ant-design-vue'
import { ArrowLeftOutlined } from '@ant-design/icons-vue'
import { Waterfall } from 'vue-waterfall-plugin-next'
import 'vue-waterfall-plugin-next/dist/style.css'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import { resolveImageUrl } from '@/stores/formatDate'
import { decodeAlbumId } from '@/stores/url'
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
  768: { rowPerView: 3 },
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

// 灯箱：全屏大图 + 左右切换 + 缩略图条
const lightboxVisible = ref(false)
const lightboxIndex = ref(0)

// 灯箱跨页浏览：allImages 按页累积，翻到边界时自动拉取相邻页，
// 让浏览连续越过当前分页；手动翻页/排序时重置为该页上下文
const allImages = ref([])
const startPage = ref(1)
const loadedPages = ref(0)
const loadingMore = ref(false)

const lightboxImages = computed(() => allImages.value.map((item) => ({
  src: resolveImageUrl(userStore?.config?.site?.url, item.url),
  thumb: resolveImageUrl(userStore?.config?.site?.url, item.thumb)
})))

const lastPage = computed(() => Math.max(1, Math.ceil(totalImages.value / pageSizeImages.value)))

const openLightbox = (i) => {
  lightboxIndex.value = i
  lightboxVisible.value = true
}

// 请求指定页的图片数据（灯箱跨页加载复用，不改动页面分页状态）
const requestPage = async (page) => {
  const { data } = await axios.post(`/api/public/albums/${albumId.value}/images`, qs.stringify({
    page,
    limit: pageSizeImages.value,
    sort: sortOrder.value
  }), { headers: albumAccessHeaders() })
  return data
}

const ensureNextPage = async () => {
  if (loadingMore.value) return
  const nextPage = startPage.value + loadedPages.value
  if (nextPage > lastPage.value) return
  loadingMore.value = true
  try {
    const data = await requestPage(nextPage)
    if (!data.images?.length) return
    allImages.value = allImages.value.concat(data.images)
    loadedPages.value += 1
    totalImages.value = data.total
    lightboxIndex.value += 1
  } catch {
    // 网络异常静默，停留在当前张，用户可重试切换
  } finally {
    loadingMore.value = false
  }
}

const ensurePrevPage = async () => {
  if (loadingMore.value || startPage.value <= 1) return
  loadingMore.value = true
  try {
    const data = await requestPage(startPage.value - 1)
    if (!data.images?.length) return
    allImages.value = data.images.concat(allImages.value)
    startPage.value -= 1
    loadedPages.value += 1
    lightboxIndex.value += data.images.length - 1
  } catch {
    // 同上
  } finally {
    loadingMore.value = false
  }
}

watch(images, (list) => {
  if (list.length) preloadOriginals(list)
})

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
    // 灯箱以本次加载页为新的浏览上下文
    allImages.value = data.images
    startPage.value = currentImages.value
    loadedPages.value = 1
    if (lightboxIndex.value >= allImages.value.length) {
      lightboxIndex.value = Math.max(0, allImages.value.length - 1)
    }
  } catch ({ response }) {
    if (response?.status === 401) {
      images.value = []
      allImages.value = []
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

// 直接打开（分享链接/新标签）没有站内上一页，隐藏返回按钮
const canGoBack = ref(false)

// 短链模式没有 userId，作者名回落到相册接口返回的 user.username
const ownerName = computed(() => {
  if (user.value?.username) return user.value.username
  const u = album.value?.user
  return u && typeof u === 'object' ? u.username : ''
})

onMounted(() => {
  canGoBack.value = !!history.state?.back
  const code = route.params.code
  if (code) {
    const decoded = decodeAlbumId(code)
    if (!decoded) {
      message.error('链接无效')
      return
    }
    albumId.value = decoded
    userId.value = null
  } else {
    userId.value = route.params.userId
    albumId.value = route.params.albumId
  }
  currentImages.value = 1
  if (userId.value) fetchUserInfo(userId.value)
  fetchImagesInAlbum(albumId.value)
})
</script>

<style scoped>
/* 沉浸暗色画廊：深底突出照片，吸顶毛玻璃栏 */
.public-album-detail {
  background: #0a0c10;
  min-height: calc(100vh - 104px);
  color: #e8eaed;
  padding-bottom: 24px;
}

.album-bar {
  position: sticky;
  top: 60px;
  z-index: 50;
  background: rgba(10, 12, 16, 0.88);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}

.bar-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
}

.bar-back {
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  color: #e8eaed;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.2s;
}

.bar-back:hover {
  background: rgba(255, 255, 255, 0.16);
}

.bar-info {
  flex: 1;
  min-width: 0;
}

.bar-title {
  font-size: 16px;
  font-weight: 600;
  line-height: 1.35;
  color: #f5f7fa;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-meta {
  font-size: 12px;
  color: #9aa3b2;
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-meta span {
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-meta .dot {
  color: #4b5563;
  flex-shrink: 0;
}

.view-switch {
  flex-shrink: 0;
}

.view-switch :deep(.ant-radio-button-wrapper) {
  font-size: 13px;
}

.album-body {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 16px;
}

.toolbar {
  display: flex;
  justify-content: flex-end;
  margin: 14px 0 12px;
}

.sort-select {
  width: 118px;
}

.access-gate {
  padding: 60px 0 20px;
  text-align: center;
}

.gate-box {
  margin-top: 14px;
}

.gate-box p {
  margin-bottom: 8px;
  color: #c9cfda;
}

.gate-input {
  max-width: 260px;
  margin: 0 auto 10px;
}

.pending-tip {
  color: #faad14;
}

/* 图片列表：暗底 + 圆角卡片 + 悬停微动效 */
.wf-card {
  overflow: hidden;
  border-radius: 10px;
  cursor: pointer;
  transition: transform 0.3s ease, filter 0.3s ease;
}

.wf-card:hover {
  transform: translateY(-2px);
  filter: brightness(1.06);
}

.wf-card :deep(.ant-image),
.grid-cell :deep(.ant-image) {
  width: 100%;
  height: 100%;
}

.wf-card :deep(img),
.grid-cell :deep(img),
.grid-cell-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 8px;
}

.grid-cell {
  position: relative;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border-radius: 10px;
  cursor: pointer;
  background: #161a21;
  transition: transform 0.3s ease, filter 0.3s ease;
}

.grid-cell:hover {
  transform: translateY(-2px);
  filter: brightness(1.06);
}

.pagination {
  margin-top: 20px;
  text-align: center;
}

/* 平板 768-1199：吸顶栏单行紧凑，瀑布流 3 列由 breakpoints 768 档负责 */
@media screen and (min-width: 768px) and (max-width: 1199.98px) {
  .bar-inner {
    padding: 10px 14px;
    gap: 12px;
  }

  .album-body {
    padding: 0 14px;
  }

  .image-grid {
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 8px;
  }
}

/* H5 / 小屏 */
@media screen and (max-width: 767.98px) {
  .bar-inner {
    padding: 10px 12px;
    gap: 10px;
  }

  .album-body {
    padding: 0 10px;
  }

  .bar-title {
    font-size: 15px;
  }

  .view-switch :deep(.ant-radio-button-wrapper) {
    padding: 0 8px;
    font-size: 12px;
  }

  .image-grid {
    grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
    gap: 6px;
  }

  .toolbar {
    margin: 12px 0 10px;
  }
}

@media screen and (max-width: 400px) {
  .image-grid {
    grid-template-columns: repeat(2, 1fr);
  }

  .bar-meta {
    font-size: 11px;
  }
}
</style>
