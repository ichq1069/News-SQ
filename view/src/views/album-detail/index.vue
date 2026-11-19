<template>
  <div class="public-album-detail" :class="{ 'with-tabs': !accessDenied }">
    <a-config-provider :theme="{ algorithm: theme.darkAlgorithm }">
      <!-- 紧凑吸顶栏：滚出头图或私域授权面板时出现 -->
      <header v-if="showCompactBar" class="album-bar">
        <div class="bar-inner">
          <button v-if="canGoBack" class="bar-back" type="button" aria-label="返回" @click="router.go(-1)">
            <ArrowLeftOutlined />
          </button>
          <div class="bar-info">
            <div class="bar-title">{{ albumName }}</div>
            <div class="bar-meta" v-if="!accessDenied && contentCount">
              <span>{{ contentCountLabel }}</span>
              <span class="dot">·</span>
              <span :title="absoluteTime">{{ relativeTime }}更新</span>
            </div>
          </div>
          <button v-if="!accessDenied && view !== 'notes'" class="bar-filter" type="button" @click="drawerOpen = true">
            <FilterOutlined />
            <span>筛选</span>
          </button>
        </div>
      </header>

      <!-- 专属链接会话错误：不加载任何相册内容 -->
      <div v-if="sessionError" class="access-gate">
        <a-result status="warning" title="链接不可用" :sub-title="sessionError">
          <template #extra>
            <a-button type="primary" @click="reloadPage">重新加载</a-button>
          </template>
        </a-result>
      </div>

      <!-- 头图：封面背景 + 渐变遮罩 + 统计叠加 -->
      <section v-else-if="!accessDenied" ref="heroRef" class="album-hero">
        <img
          v-if="heroBg"
          ref="heroImgRef"
          v-img-fade
          class="hero-img"
          :src="heroBg"
          alt=""
          referrerpolicy="no-referrer"
          @load="onHeroLoad"
          @error="markHeroFailed"
        />
        <div class="hero-shade"></div>
        <div class="hero-top">
          <button v-if="canGoBack" class="bar-back" type="button" aria-label="返回" @click="router.go(-1)">
            <ArrowLeftOutlined />
          </button>
          <a-dropdown v-if="isOwner && album?._id" class="hero-more-wrap" placement="bottomRight" :trigger="['click']">
            <button class="hero-more" type="button" aria-label="更多" @click.prevent>
              <MoreOutlined />
              <span>更多</span>
            </button>
            <template #overlay>
              <a-menu @click="handleMoreMenu">
                <a-menu-item key="copy">复制分享链接</a-menu-item>
                <a-menu-item key="manage">管理相册</a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
          <button v-else class="hero-more" type="button" aria-label="更多" @click="copyShareLink">
            <MoreOutlined />
            <span>更多</span>
          </button>
        </div>
        <div class="hero-content">
          <h1 class="hero-title">{{ albumName }}</h1>
          <div class="hero-stats" v-if="stats">
            <span>{{ stats.photos }} 照片</span>
            <i>·</i>
            <span>{{ stats.videos }} 视频</span>
            <i>·</i>
            <span>{{ stats.followers }} 关注</span>
            <template v-if="stats.viewCount != null">
              <i>·</i>
              <span>{{ stats.viewCount }} 访问</span>
            </template>
          </div>
          <div class="hero-owner" v-if="ownerName">{{ ownerName }}</div>
        </div>
      </section>

      <div v-if="!sessionError" ref="albumBodyRef" class="album-body">
        <!-- 私域授权面板 -->
        <div v-if="accessDenied" class="access-gate">
          <a-result status="lock" :sub-title="`相册「${accessInfo?.albumName || ''}」仅对授权用户开放`">
            <template #extra>
              <div class="gate-card">
                <div class="gate-box" v-if="accessInfo?.hasPassword">
                  <p>输入访问密码查看相册</p>
                  <a-input-password
                    v-model:value="unlockPassword"
                    placeholder="访问密码"
                    class="gate-input"
                    @press-enter="handleUnlock"
                  />
                  <a-button type="primary" block :loading="unlocking" @click="handleUnlock">解锁</a-button>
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
                    <a-button type="primary" block :loading="requesting" @click="handleRequest">申请访问</a-button>
                  </template>
                </div>
                <div class="gate-box" v-else>
                  <a-button type="primary" block @click="router.push(`/login?redirect=${encodeURIComponent(route.fullPath)}`)">登录后申请访问</a-button>
                </div>
              </div>
            </template>
          </a-result>
        </div>

        <template v-else>
          <!-- 内容工具行：计数 + 筛选入口 -->
          <div class="content-toolbar">
            <span class="content-count">{{ contentCountLabel }}</span>
            <span v-if="cutoffLabel" class="cutoff-label">{{ cutoffLabel }}</span>
<button v-if="view !== 'notes'" class="filter-btn" type="button" @click="drawerOpen = true">
            <FilterOutlined />
            <span>筛选</span>
          </button>
          <button v-if="canTouristUpload" class="tourist-upload-btn" type="button" @click="touristUploadOpen = true">
            <CloudUploadOutlined />
            <span>上传</span>
          </button>
        </div>

        <!-- 游客上传面板 -->
        <div v-if="canTouristUpload && touristUploadOpen" class="tourist-upload-panel">
          <div class="tourist-upload-head">
            <span>上传到「{{ albumName }}」</span>
            <button type="button" class="tourist-upload-close" @click="touristUploadOpen = false">
              <CloseOutlined />
            </button>
          </div>
          <a-upload-dragger
            v-if="!touristUploading"
            :beforeUpload="beforeTouristUpload"
            :accept="touristFormats"
            multiple
            :maxCount="touristMaxCount"
            :showUploadList="false"
            class="tourist-upload-drag"
          >
            <p class="ant-upload-drag-icon">
              <CloudUploadOutlined />
            </p>
            <p class="ant-upload-text">点击、拖拽或粘贴图片或视频上传</p>
            <p class="ant-upload-hint">支持图片与视频格式</p>
          </a-upload-dragger>
          <div v-if="!userStore.token && touristUploadOpen" class="tourist-email-row">
            <a-input
              v-model:value="touristEmail"
              placeholder="请填写QQ号（用于接收审核通知）"
              class="tourist-email-input"
            />
          </div>
          <div class="tourist-file-list" v-if="touristFileList.length > 0">
            <div class="tourist-file-list-head">
              <span>文件列表 ({{ touristFileList.length }})</span>
              <div class="tourist-file-actions">
                <a-button type="primary" @click="startTouristUpload" :loading="touristUploading" :disabled="!touristFileList.some(f => f.status === 'waiting')">
                  上传
                </a-button>
                <a-button @click="clearTouristList" :disabled="!touristFileList.some(f => f.status === 'waiting' || f.status === 'uploading')">
                  清空
                </a-button>
              </div>
            </div>
            <div class="tourist-file-items">
              <div v-for="file in touristFileList" :key="file.uid" class="tourist-file-item">
                <div class="tourist-file-preview">
                  <video v-if="file.type?.startsWith('video/')" :src="file.preview" muted preload="metadata"></video>
                  <img v-else :src="file.preview" :alt="file.name" />
                </div>
                <div class="tourist-file-info">
                  <div class="tourist-file-name">{{ file.name }}</div>
                  <div class="tourist-file-size">{{ formatFileSize(file.size) }}</div>
                  <div class="tourist-file-status">
                    <template v-if="file.status === 'uploading'">
                      <a-progress :percent="file.percent" size="small" />
                    </template>
                    <template v-else-if="file.status === 'success'">
                      <span class="tourist-success-text">上传成功</span>
                    </template>
                    <template v-else-if="file.status === 'error'">
                      <span class="tourist-error-text">{{ file.error }}</span>
                    </template>
                  </div>
                </div>
                <div class="tourist-file-actions">
                  <a-tooltip title="上传" v-if="file.status === 'waiting'">
                    <a-button type="text" @click="uploadTouristFile(file)">
                      <CloudUploadOutlined />
                    </a-button>
                  </a-tooltip>
                  <a-tooltip title="移除" v-if="file.status !== 'uploading'">
                    <a-button type="text" danger @click="removeTouristFile(file)">
                      <CloseOutlined />
                    </a-button>
                  </a-tooltip>
                </div>
              </div>
            </div>
          </div>
          <div v-else-if="!touristUploading" class="tourist-empty-tip">
            <a-empty description="暂无文件，请选择图片或视频上传" />
          </div>
        </div>

          <!-- 实况空态：平台无实况数据 -->
          <div v-if="view === 'live'" class="empty-block">
            <a-empty description="暂无实况内容" />
          </div>

          <!-- 共享事件时间轴：相邻 createdAt ≤60s 聚簇，时刻+数量 -->
          <div v-else-if="view === 'notes'" class="note-stream">
            <a-empty v-if="!noteEvents.length && !noteLoading" description="暂无内容" />
            <div v-else class="timeline">
              <section v-for="ev in noteEvents" :key="ev.key" class="tl-item">
                <div class="tl-dot"></div>
                <div class="tl-card">
                  <div class="tl-head">
                    <span class="tl-time">{{ ev.timeText }} 共享了</span>
                    <template v-if="ev.imageCount && ev.videoCount">
                      <span class="tl-count">{{ ev.imageCount }}</span>
                      <span class="tl-time">张图片</span>
                      <span class="tl-count">{{ ev.videoCount }}</span>
                      <span class="tl-time">部影片</span>
                    </template>
                    <template v-else-if="ev.videoCount">
                      <span class="tl-count">{{ ev.videoCount }}</span>
                      <span class="tl-time">部影片</span>
                    </template>
                    <template v-else>
                      <span class="tl-count">{{ ev.imageCount }}</span>
                      <span class="tl-time">张图片</span>
                    </template>
                    <button v-if="isOwner" class="tl-edit" type="button" @click="openNoteEdit(ev)">
                      {{ ev.hasNote ? '编辑' : '写手记' }}
                    </button>
                  </div>
                  <p v-if="ev.hasNote" class="tl-note">{{ ev.noteText }}</p>
                  <div class="tl-thumbs">
                    <div v-for="(entry, ti) in ev.thumbs" :key="entry.item._id" class="tl-thumb">
                      <MediaCell
                        :item="entry.item"
                        @click="openLightbox('notes', ti === 5 && ev.overflow > 0 ? ev.items[6].index : entry.index)"
                      />
                      <span
                        v-if="ti === 5 && ev.overflow > 0"
                        class="tl-ovl"
                        @click.stop="openLightbox('notes', ev.items[6].index)"
                      >+{{ ev.overflow }}</span>
                    </div>
                  </div>
                </div>
              </section>
              <div v-if="noteLoading" class="tl-loading">加载中…</div>
            </div>
          </div>

          <!-- 媒体列表：宫格 / 大图 / 日期 -->
          <div v-else class="media-block">
            <a-spin :spinning="mediaLoading && !mediaItems.length">
              <a-empty v-if="!mediaItems.length && !mediaLoading" description="暂无内容" />

              <template v-else-if="mode === 'date'">
                <section v-for="group in mediaGroups" :key="group.key" class="day-group">
                  <div class="day-label">{{ group.label }}</div>
                  <div class="media-grid">
                    <div v-for="entry in group.items" :key="entry.item._id" class="grid-cell">
                      <MediaCell :item="entry.item" @click="openLightbox('media', entry.index)" />
                    </div>
                  </div>
                </section>
              </template>

              <div v-else-if="mode === 'waterfall'" class="media-waterfall">
                <div v-for="(col, ci) in waterfallGroups" :key="ci" class="wf-col">
                  <div
                    v-for="entry in col"
                    :key="entry.item._id"
                    class="wf-cell"
                    :style="waterfallCellStyle(entry.item)"
                  >
                    <MediaCell :item="entry.item" @click="openLightbox('media', entry.index)" />
                  </div>
                </div>
              </div>

              <div v-else-if="mode === 'large'" class="large-list">
                <div
                  v-for="(item, index) in mediaItems"
                  :key="item._id"
                  class="large-cell"
                  :style="{ aspectRatio: `${item.width || 16} / ${item.height || 9}` }"
                >
                  <MediaCell :item="item" @click="openLightbox('media', index)" />
                </div>
              </div>

              <div v-else class="media-grid">
                <div v-for="(item, index) in mediaItems" :key="item._id" class="grid-cell">
                  <MediaCell :item="item" @click="openLightbox('media', index)" />
                </div>
              </div>
            </a-spin>
          </div>

          <!-- 累计加载：滚动哨兵 + 加载更多按钮 -->
          <div ref="sentinelRef" class="load-sentinel"></div>
          <div v-if="hasMore" class="load-more">
            <a-button size="small" :loading="activeLoading" @click="loadNext">加载更多</a-button>
          </div>
        </template>
      </div>

      <!-- 底部固定 Tab（影片流打开时浮于其上） -->
      <nav v-if="!accessDenied" class="album-tabs" :class="{ 'film-mode': filmOpen }">
        <button class="tab-item" :class="{ active: activeTab === 'photos' }" type="button" @click="setTab('photos')">
          <PictureOutlined />
          <span>照片</span>
        </button>
        <button class="tab-item" :class="{ active: activeTab === 'videos' }" type="button" @click="setTab('videos')">
          <PlayCircleOutlined />
          <span>影片</span>
        </button>
        <button class="tab-item" :class="{ active: activeTab === 'notes' }" type="button" @click="setTab('notes')">
          <EditOutlined />
          <span>手记</span>
        </button>
      </nav>

      <GalleryLightbox
        :images="lightboxImages"
        :loading="activeLoading"
        v-model:visible="lightboxVisible"
        v-model:index="lightboxIndex"
        @at-end="handleLightboxEnd"
      />

      <!-- 影片模式：仿抖音竖向全屏流 -->
      <FilmFeed
        v-model:visible="filmOpen"
        :items="mediaItems"
        :loading="mediaLoading"
        :has-more="hasMore"
        :total="view === 'video' ? mediaTotal : 0"
        :bottom-inset="56"
        @load-more="loadMediaNext"
      />
    </a-config-provider>

    <!-- 手记编辑弹窗（本人） -->
    <a-modal
      v-model:open="noteEditVisible"
      :title="noteEditEvent?.hasNote ? '编辑手记' : '写手记'"
      :confirm-loading="noteEditLoading"
      ok-text="保存"
      cancel-text="取消"
      @ok="saveNoteEvent"
    >
      <a-textarea
        v-model:value="noteEditText"
        :rows="6"
        :maxlength="2000"
        show-count
        placeholder="记录这次共享的故事…"
      />
    </a-modal>

    <!-- 底部筛选抽屉 -->
    <teleport to="body">
      <transition name="fd-fade">
        <div v-if="drawerOpen" class="fd-root">
          <div class="fd-mask" @click="drawerOpen = false"></div>
          <div
            class="fd-panel"
            @touchstart.passive="onDrawerTouchStart"
            @touchend.passive="onDrawerTouchEnd"
          >
            <div class="fd-handle"></div>
            <div class="fd-head">
              <span class="fd-title">筛选</span>
              <button class="fd-close" type="button" aria-label="关闭" @click="drawerOpen = false">
                <CloseOutlined />
              </button>
            </div>

            <template v-if="view !== 'notes'">
              <div class="fd-section">
                <div class="fd-label">模式</div>
                <div class="fd-opts">
                  <button
                    v-for="opt in modeOptions"
                    :key="opt.value"
                    class="fd-opt"
                    :class="{ on: mode === opt.value }"
                    type="button"
                    @click="mode = opt.value"
                  >
                    {{ opt.label }}
                    <CheckOutlined v-if="mode === opt.value" />
                  </button>
                </div>
              </div>
              <div class="fd-section">
                <div class="fd-label">类型</div>
                <div class="fd-opts">
                  <button
                    v-for="opt in typeOptions"
                    :key="opt.value"
                    class="fd-opt"
                    :class="{ on: view === opt.value }"
                    type="button"
                    @click="view = opt.value"
                  >
                    {{ opt.label }}
                    <CheckOutlined v-if="view === opt.value" />
                  </button>
                </div>
              </div>
            </template>

            <div class="fd-section">
              <div class="fd-label">排序</div>
              <div class="fd-opts fd-opts-col">
                <button
                  v-for="opt in sortOptions"
                  :key="opt.key"
                  class="fd-opt fd-opt-row"
                  :class="{ on: sortField === opt.field && sortDir === opt.dir }"
                  type="button"
                  @click="applySort(opt)"
                >
                  {{ opt.label }}
                  <CheckOutlined v-if="sortField === opt.field && sortDir === opt.dir" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </transition>
    </teleport>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message, theme } from 'ant-design-vue'
import {
  ArrowLeftOutlined,
  MoreOutlined,
  FilterOutlined,
  CheckOutlined,
  CloseOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  EditOutlined,
  CloudUploadOutlined
} from '@ant-design/icons-vue'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import { getFingerprint } from '@/stores/fingerprint'
import { resolveImageUrl, formatFileSize } from '@/stores/formatDate'
import {
  formatDate,
  formatDateTimeMinute,
  formatDayKey,
  formatDayLabel,
  formatMonthDayTime,
  formatTime,
  isSameShanghaiDay,
  relativeFromNow
} from '@/utils/datetime'
import { buildImageChain } from '@/stores/imageFallback'
import { decodeAlbumId, displayImageUrl, thumbWidth } from '@/stores/url'
import GalleryLightbox from '@/components/GalleryLightbox.vue'
import FilmFeed from '@/components/FilmFeed.vue'
import MediaCell from '@/components/MediaCell.vue'
import qs from 'qs'

const reloadPage = () => window.location.reload()
const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const userId = ref(null)
const albumId = ref(null)
const user = ref(null)
const album = ref(null)
const stats = ref(null)

// 视图状态机：photo | video | notes | all | live，配合 mode / sortField / sortDir
const PREF_KEY = 'album_share_view_pref'
const readPref = () => {
  try {
    return JSON.parse(localStorage.getItem(PREF_KEY)) || {}
  } catch {
    return {}
  }
}
const pref = readPref()

const modeOptions = [
  { value: 'waterfall', label: '瀑布流' },
  { value: 'grid', label: '宫格' },
  { value: 'large', label: '大图' },
  { value: 'date', label: '日期' }
]
const typeOptions = [
  { value: 'all', label: '全部' },
  { value: 'photo', label: '仅看照片' },
  { value: 'video', label: '仅看视频' },
  { value: 'live', label: '仅看实况' }
]
const sortOptions = [
  { key: 'captured-desc', field: 'capturedAt', dir: 'desc', label: '按拍摄时间倒序' },
  { key: 'captured-asc', field: 'capturedAt', dir: 'asc', label: '按拍摄时间正序' },
  { key: 'created-desc', field: 'createdAt', dir: 'desc', label: '按上传时间倒序' },
  { key: 'created-asc', field: 'createdAt', dir: 'asc', label: '按上传时间正序' }
]

const mode = ref(modeOptions.some((o) => o.value === pref.mode) ? pref.mode : 'grid')
const sortField = ref(['capturedAt', 'createdAt'].includes(pref.sortField) ? pref.sortField : 'capturedAt')
const sortDir = ref(pref.sortDir === 'asc' ? 'asc' : 'desc')
// notes 不持久化，恢复时回落到上次的媒体视图
const view = ref(['photo', 'video', 'all', 'live'].includes(pref.type) ? pref.type : 'photo')
const lastMediaView = ref(['photo', 'video', 'all', 'live'].includes(view.value) ? view.value : 'photo')

watch([mode, sortField, sortDir, view], () => {
  if (view.value !== 'notes') lastMediaView.value = view.value
  localStorage.setItem(PREF_KEY, JSON.stringify({
    mode: mode.value,
    type: view.value === 'notes' ? lastMediaView.value : view.value,
    sortField: sortField.value,
    sortDir: sortDir.value
  }))
})

// 底部 Tab 由 view 推导，all / live 不高亮
const activeTab = computed(() => {
  if (view.value === 'photo') return 'photos'
  if (view.value === 'video') return 'videos'
  if (view.value === 'notes') return 'notes'
  return ''
})
const setTab = (tab) => {
  view.value = tab === 'photos' ? 'photo' : tab === 'videos' ? 'video' : 'notes'
  if (tab === 'videos') openFilmFeed()
  else filmOpen.value = false
}

// 影片 Tab：直接进入全屏竖向影片流（复用 view=video 的分页列表）
const filmOpen = ref(false)
const openFilmFeed = () => {
  filmOpen.value = true
  // view 切换引发的重载由 watch(view) 负责；已是影片视图但列表为空时补拉
  if (view.value === 'video' && !mediaItems.value.length && !mediaLoading.value) {
    loadMediaNext(true)
  }
}
const applySort = (opt) => {
  sortField.value = opt.field
  sortDir.value = opt.dir
}

const mediaApiType = computed(() => {
  if (view.value === 'photo') return 'image'
  if (view.value === 'video') return 'video'
  return 'all'
})

// 累计加载：媒体与手记各自独立的分页游标，seq 防竞态
const PAGE_SIZE = 40
const mediaItems = ref([])
const mediaPage = ref(0)
const mediaTotal = ref(0)
const mediaLoading = ref(false)
const mediaSeq = ref(0)
const PRELOAD_AHEAD = 50
const mediaPrefetch = ref(null)
const preloadCache = new Map()

const mediaQueryKey = (page) =>
  `${albumId.value}|${view.value}|${mediaApiType.value}|${sortDir.value}|${sortField.value}|${page}`

// 预加载后续网格图：同一批最多 50 张，限制并发避免抢占当前视口带宽
const preloadMediaImages = (items = []) => {
  const urls = []
  for (const item of items) {
    if (item?.mediaType === 'video') continue
    const src = displayImageUrl(userStore.config?.site?.url, item?.thumb || item?.url, thumbWidth('list'))
    if (src && !urls.includes(src)) urls.push(src)
    if (urls.length >= PRELOAD_AHEAD) break
  }
  let index = 0
  let active = 0
  const pump = () => {
    while (active < 4 && index < urls.length) {
      const src = urls[index++]
      if (preloadCache.has(src)) continue
      const image = new Image()
      preloadCache.set(src, image)
      active += 1
      image.decoding = 'async'
      image.onload = image.onerror = () => {
        active -= 1
        if (preloadCache.size > 240) preloadCache.delete(preloadCache.keys().next().value)
        pump()
      }
      image.src = src
    }
  }
  pump()
}

const prefetchMediaNext = async (page) => {
  if (!albumId.value || accessDenied.value) return
  const key = mediaQueryKey(page)
  if (mediaPrefetch.value?.key === key) return
  const seq = mediaSeq.value
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/images`, qs.stringify({
      page,
      limit: PAGE_SIZE,
      sort: sortDir.value,
      mediaType: mediaApiType.value,
      sortField: sortField.value
    }), { headers: albumAccessHeaders() })
    if (seq !== mediaSeq.value) return
    preloadMediaImages(data.images || [])
    mediaPrefetch.value = { key, page, data }
  } catch {
    // 预取失败保持静默，用户点击加载更多时再走正常请求
  }
}

const noteItems = ref([])
const notePage = ref(0)
const noteTotal = ref(0)
const noteLoading = ref(false)
const noteSeq = ref(0)
// 访问者是否为相册本人（images 列表接口返回，控制手记编辑入口）
const isOwner = ref(false)

// 游客上传：相册开启游客上传 且 访问者非本人 且 平台允许上传
const canTouristUpload = computed(() =>
  !!album.value?.allowTouristUpload && !isOwner.value && (userStore.token || !!userStore.config?.site?.anonymousUpload)
)
const touristUploadOpen = ref(false)
const touristFileList = ref([])
const touristEmail = ref('')
const touristUploading = ref(false)
const touristMaxCount = computed(() => userStore.config?.upload?.concurrentUploads || 4)
const touristFormats = computed(() => {
  const cfg = userStore.config?.upload
  const list = []
  if (cfg?.acceptImage !== false) list.push('image/*')
  if (cfg?.acceptVideo !== false) list.push('video/*')
  return list.length ? list.join(',') : 'image/*,video/*'
})

const beforeTouristUpload = (file) => {
  const isImage = file.type.startsWith('image/')
  const isVideo = file.type.startsWith('video/')
  if (!isImage && !isVideo) {
    message.error('只支持图片或视频文件！')
    return false
  }
  touristFileList.value.push({
    uid: Date.now() + Math.random().toString(36).slice(2),
    name: file.name,
    size: file.size,
    type: file.type,
    file,
    preview: URL.createObjectURL(file),
    status: 'waiting',
    percent: 0,
    error: ''
  })
  return false
}

const removeTouristFile = (file) => {
  const index = touristFileList.value.findIndex(f => f.uid === file.uid)
  if (index > -1) touristFileList.value.splice(index, 1)
}

const clearTouristList = () => {
  touristFileList.value = touristFileList.value.filter(f => f.status === 'success' || f.status === 'error')
}

const uploadTouristFile = async (file) => {
  const index = touristFileList.value.findIndex(f => f.uid === file.uid)
  if (index === -1) return
  touristFileList.value[index].status = 'uploading'
  touristFileList.value[index].percent = 0
  try {
    const { ip, config, token } = userStore
    const formData = new FormData()
    formData.append('image', file.file)
    formData.append('ip', ip?.ipv4 ? ip?.ipv4 : ip?.ipv6)
    formData.append('isPublic', 'true')
    formData.append('albumId', album.value._id)
    if (!userStore.token && touristEmail.value) {
      const emailStr = String(touristEmail.value).trim()
      const isQq = /^\d{5,12}$/.test(emailStr)
      formData.append('email', isQq ? `${emailStr}@qq.com` : emailStr)
    }
    const isTourist = config?.site?.anonymousUpload && !token ? '/api/tourist/upload' : '/api/upload'
    const { data } = await axios.post(isTourist, formData, {
      timeout: 120000,
      allowConcurrent: true,
      onUploadProgress: (e) => {
        const idx = touristFileList.value.findIndex(f => f.uid === file.uid)
        if (idx > -1) touristFileList.value[idx].percent = Math.round((e.loaded / e.total) * 100)
      }
    })
    touristFileList.value[index].status = 'success'
    touristFileList.value[index].url = resolveImageUrl(config?.site?.url, data.url)
    touristFileList.value[index].thumb = data.thumb ? resolveImageUrl(config?.site?.url, data.thumb) : ''
    if (data.pendingDuplicate) {
      message.info(data.duplicateMessage || '该文件已在其他相册，已提交管理员确认是否加入当前相册')
    } else if (data.dedup) {
      const label = data.status === 'pending' ? '该文件已在审核队列中，无需重复上传' : (data.status === 'rejected' ? '该文件曾上传但未通过审核' : '该文件已在相册中，无需重复上传')
      message.info(label)
    } else {
      message.success(data.status === 'pending' ? '已提交审核，通过后才会在相册中展示' : '上传成功')
    }
    return data
  } catch (error) {
    const reason = error?.response?.data?.error || error?.message || '上传失败'
    touristFileList.value[index].status = 'error'
    touristFileList.value[index].error = reason
    throw error
  }
}

const isValidTouristEmail = (value) => {
  const str = String(value || '').trim()
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(str)) return true
  return /^\d{5,12}$/.test(str)
}
const ensureTouristEmail = () => {
  if (userStore.token) return true
  if (isValidTouristEmail(touristEmail.value)) return true
  message.error('请先填写正确的QQ号，再上传到相册')
  return false
}

const startTouristUpload = async () => {
  if (!ensureTouristEmail()) return
  // 失败项在补充邮箱后可直接重试
  const waitingFiles = touristFileList.value.filter(f => f.status === 'waiting' || f.status === 'error')
  if (waitingFiles.length === 0) return
  waitingFiles.forEach(file => {
    if (file.status === 'error') {
      file.status = 'waiting'
      file.error = ''
      file.percent = 0
    }
  })
  touristUploading.value = true
  let cursor = 0
  const worker = async () => {
    while (cursor < waitingFiles.length) {
      const file = waitingFiles[cursor]
      cursor += 1
      try {
        await uploadTouristFile(file)
      } catch {
        // 单文件失败不中断其余文件，最终统一提示
      }
    }
  }
  try {
    await Promise.all(
      Array.from({ length: Math.min(touristMaxCount.value, waitingFiles.length) }, () => worker())
    )
  } finally {
    touristUploading.value = false
  }
  const failed = waitingFiles.filter(file => file.status === 'error')
  if (failed.length) {
    message.error(`${failed.length} 个文件上传失败：${failed[0].error || '请稍后重试'}`)
  }
}

// 瀑布流按 index % 列数轮流分配到各列（CSS 多列按文档顺序整列填充会左新右旧），断点列数与 CSS 对齐：4/3/2
const waterfallCols = ref(4)
function syncWaterfallCols() {
  const w = window.innerWidth
  waterfallCols.value = w < 768 ? 2 : w < 1200 ? 3 : 4
}
// 有原始宽高时按比例锁盒子；缺宽高交给图片自身按最长边撑开，避免 1:1 裁切
const waterfallCellStyle = item => {
  const w = Number(item?.width)
  const h = Number(item?.height)
  return w > 0 && h > 0 ? { aspectRatio: `${w} / ${h}` } : undefined
}

const waterfallGroups = computed(() => {
  const cols = waterfallCols.value
  const groups = Array.from({ length: cols }, () => [])
  mediaItems.value.forEach((item, index) => {
    groups[index % cols].push({ item, index })
  })
  return groups
})
let waterfallResizeRaf = 0
function onWaterfallResize() {
  if (waterfallResizeRaf) return
  waterfallResizeRaf = requestAnimationFrame(() => {
    waterfallResizeRaf = 0
    syncWaterfallCols()
  })
}

const activeLoading = computed(() => (view.value === 'notes' ? noteLoading.value : mediaLoading.value))
const contentCount = computed(() => (view.value === 'notes' ? noteTotal.value : mediaTotal.value))
const contentCountLabel = computed(() => {
  if (view.value === 'live') return '0 项'
  return view.value === 'notes' ? `${noteEvents.value.length} 次共享` : `${contentCount.value} 项`
})
const hasMore = computed(() => {
  if (accessDenied.value || view.value === 'live') return false
  if (view.value === 'notes') return noteItems.value.length < noteTotal.value
  return mediaItems.value.length < mediaTotal.value
})

// 授权状态
const accessDenied = ref(false)
const accessInfo = ref(null)
const unlockPassword = ref('')
const unlocking = ref(false)
const requestMessage = ref('')
const requesting = ref(false)

const cutoffLabel = ref('')
const sessionError = ref('')
const tokenKey = () => `album_access_${albumId.value}`

// 相册停留上报：从进入详情开始计时，切后台或离开时上报增量
const stayStartedAt = ref(0)
const sendStay = (seconds) => {
  if (seconds < 5) return
  let token = ''
  try { token = sessionStorage.getItem(tokenKey()) || '' } catch { /* 忽略隐私模式异常 */ }
  if (!token) return
  const url = `/api/public/albums/${albumId.value}/stay`
  const payload = JSON.stringify({ token, seconds })
  if (navigator.sendBeacon) {
    try {
      if (navigator.sendBeacon(url, new Blob([payload], { type: 'application/json' }))) return
    } catch { /* 回退到普通请求 */ }
  }
  axios.post(url, payload, { headers: { 'Content-Type': 'application/json' } }).catch(() => {})
}
const flushStay = () => {
  if (!stayStartedAt.value) return
  const seconds = Math.round((Date.now() - stayStartedAt.value) / 1000)
  stayStartedAt.value = Date.now()
  sendStay(seconds)
}
const handleStayVisibility = () => {
  if (document.hidden) flushStay()
  else if (stayStartedAt.value) stayStartedAt.value = Date.now()
}
const startStayTracking = () => {
  if (stayStartedAt.value) return
  try { if (!sessionStorage.getItem(tokenKey())) return } catch { return }
  stayStartedAt.value = Date.now()
  document.addEventListener('visibilitychange', handleStayVisibility)
  window.addEventListener('pagehide', flushStay)
}
const stopStayTracking = () => {
  flushStay()
  stayStartedAt.value = 0
  document.removeEventListener('visibilitychange', handleStayVisibility)
  window.removeEventListener('pagehide', flushStay)
}
const albumAccessHeaders = () => {
  try { localStorage.removeItem(tokenKey()) } catch { /* 清理旧版长期凭证 */ }
  const token = sessionStorage.getItem(tokenKey())
  return token ? { 'x-album-access-token': token } : {}
}

const handleDenied = (response) => {
  mediaItems.value = []
  noteItems.value = []
  mediaTotal.value = 0
  noteTotal.value = 0
  stats.value = null
  accessDenied.value = true
  mediaPrefetch.value = null
  accessInfo.value = response.data
  album.value = { name: response.data?.albumName }
  isOwner.value = false
}

const loadMediaNext = async (reset = false) => {
  if (mediaLoading.value) return false
  if (!reset && mediaTotal.value > 0 && mediaItems.value.length >= mediaTotal.value) return false
  const page = reset ? 1 : mediaPage.value + 1
  const cached = mediaPrefetch.value
  if (!reset && cached?.page === page && cached.key === mediaQueryKey(page)) {
    mediaPrefetch.value = null
    const data = cached.data
    mediaItems.value = mediaItems.value.concat(data.images || [])
    mediaPage.value = page
    mediaTotal.value = data.total
    album.value = data.album
    isOwner.value = !!data.viewerIsOwner
    if (data.stats) stats.value = data.stats
    if (mediaItems.value.length < data.total) void prefetchMediaNext(page + 1)
    return (data.images || []).length > 0
  }
  const seq = ++mediaSeq.value
  mediaLoading.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/images`, qs.stringify({
      page,
      limit: PAGE_SIZE,
      sort: sortDir.value,
      mediaType: mediaApiType.value,
      sortField: sortField.value
    }), { headers: albumAccessHeaders() })
    if (seq !== mediaSeq.value) return false
    mediaItems.value = reset ? data.images : mediaItems.value.concat(data.images)
    mediaPage.value = page
    mediaTotal.value = data.total
    album.value = data.album
    isOwner.value = !!data.viewerIsOwner
    if (data.stats) stats.value = data.stats
    if (data.cutoffLabel) cutoffLabel.value = data.cutoffLabel
    accessDenied.value = false
    reportAlbumView()
    if (mediaItems.value.length < mediaTotal.value) void prefetchMediaNext(page + 1)
    else mediaPrefetch.value = null
    return data.images.length > 0
  } catch ({ response }) {
    if (response?.status === 401) handleDenied(response)
    else message.error(response?.data?.error)
    return false
  } finally {
    if (seq === mediaSeq.value) mediaLoading.value = false
  }
}

// 手记 Tab 数据源：全量图片按共享时间（createdAt 倒序）分页，前端聚簇为共享事件
const loadNotesNext = async (reset = false) => {
  if (noteLoading.value) return false
  if (!reset && noteTotal.value > 0 && noteItems.value.length >= noteTotal.value) return false
  const seq = ++noteSeq.value
  const page = reset ? 1 : notePage.value + 1
  noteLoading.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/images`, qs.stringify({
      page,
      limit: PAGE_SIZE,
      sort: 'desc',
      mediaType: 'all',
      sortField: 'createdAt'
    }), { headers: albumAccessHeaders() })
    if (seq !== noteSeq.value) return false
    noteItems.value = reset ? data.images : noteItems.value.concat(data.images)
    notePage.value = page
    noteTotal.value = data.total
    album.value = data.album
    if (data.stats) stats.value = data.stats
    if (data.cutoffLabel) cutoffLabel.value = data.cutoffLabel
    isOwner.value = !!data.viewerIsOwner
    accessDenied.value = false
    reportAlbumView()
    return data.images.length > 0
  } catch ({ response }) {
    if (response?.status === 401) handleDenied(response)
    else message.error(response?.data?.error)
    return false
  } finally {
    if (seq === noteSeq.value) noteLoading.value = false
  }
}

const scrollToContent = () => {
  const el = albumBodyRef.value
  if (!el) return
  const top = el.getBoundingClientRect().top + window.scrollY - 70
  if (window.scrollY > top) window.scrollTo({ top, behavior: 'smooth' })
}

// 视图 / 排序切换：重置当前上下文并回到第一页
watch([view, sortField, sortDir], () => {
  if (!albumId.value || accessDenied.value) return
  if (view.value === 'notes') {
    noteSeq.value++
    noteItems.value = []
    notePage.value = 0
    noteTotal.value = 0
    loadNotesNext(true)
  } else {
    mediaSeq.value++
    mediaItems.value = []
    mediaPage.value = 0
    mediaTotal.value = 0
    mediaPrefetch.value = null
    loadMediaNext(true)
  }
  scrollToContent()
})

const loadNext = () => {
  if (view.value === 'live') return Promise.resolve(false)
  if (view.value === 'notes') return loadNotesNext()
  return loadMediaNext()
}

// 日期分组跟随当前排序基准，保证同组连续
const groupByDay = (list) => {
  const groups = []
  let current = null
  list.forEach((item, index) => {
    const raw = sortField.value === 'createdAt' ? item.createdAt : (item.capturedAt || item.createdAt)
    const key = formatDayKey(raw)
    if (!current || current.key !== key) {
      current = {
        key,
        label: formatDayLabel(raw),
        items: []
      }
      groups.push(current)
    }
    current.items.push({ item, index })
  })
  return groups
}

const mediaGroups = computed(() => groupByDay(mediaItems.value))

// 共享事件：倒序列表中与事件首图（最新）createdAt 差 ≤60s 的图片归入同一事件
const EVENT_GAP_MS = 60000
const noteEvents = computed(() => {
  const buckets = []
  let cur = null
  noteItems.value.forEach((item, index) => {
    const t = new Date(item.createdAt).getTime()
    if (!cur || cur.headTime - t > EVENT_GAP_MS) {
      cur = { headTime: t, items: [] }
      buckets.push(cur)
    }
    cur.items.push({ item, index })
  })
  return buckets.map((b, i) => {
    const head = b.items[0].item
    const timeText = isSameShanghaiDay(head.createdAt, Date.now())
      ? formatTime(head.createdAt)
      : formatMonthDayTime(head.createdAt)
    const noteParts = [...new Set(b.items.map(x => (x.item.remarks || '').trim()).filter(Boolean))]
    const videoCount = b.items.filter(x => x.item.mediaType === 'video').length
    return {
      key: `${i}-${head._id}`,
      timeText,
      count: b.items.length,
      imageCount: b.items.length - videoCount,
      videoCount,
      items: b.items,
      thumbs: b.items.slice(0, 6),
      overflow: Math.max(0, b.items.length - 6),
      hasNote: noteParts.length > 0,
      noteText: noteParts.join('\n'),
      imageIds: b.items.map(x => x.item._id)
    }
  })
})

// 手记编辑（本人）
const noteEditVisible = ref(false)
const noteEditText = ref('')
const noteEditLoading = ref(false)
const noteEditEvent = ref(null)
const openNoteEdit = (ev) => {
  noteEditEvent.value = ev
  noteEditText.value = ev.noteText
  noteEditVisible.value = true
}
const saveNoteEvent = async () => {
  const ev = noteEditEvent.value
  if (!ev) return
  noteEditLoading.value = true
  try {
    const { data } = await axios.post(`/api/auth/albums/${albumId.value}/notes/merge`, {
      imageIds: ev.imageIds,
      text: noteEditText.value
    })
    message.success(data.message || '手记保存成功')
    noteEditVisible.value = false
    await loadNotesNext(true)
  } catch ({ response }) {
    message.error(response?.data?.error || '保存失败')
  } finally {
    noteEditLoading.value = false
  }
}

// 灯箱：按上下文取累计列表，跨页时向后追加
const lightboxVisible = ref(false)
const lightboxIndex = ref(0)
const lightboxContext = ref('media')

const lightboxList = computed(() => (lightboxContext.value === 'notes' ? noteItems.value : mediaItems.value))
const lightboxImages = computed(() => lightboxList.value.map((item) => ({
  src: resolveImageUrl(userStore.config?.site?.url, item.url),
  thumb: item.thumb ? displayImageUrl(userStore.config?.site?.url, item.thumb || item.url, thumbWidth('detail')) : '',
  mediaType: item.mediaType,
  chain: buildImageChain(item, userStore.config?.site?.url)
})))

const openLightbox = (context, index) => {
  lightboxContext.value = context
  lightboxIndex.value = index
  lightboxVisible.value = true
}

// 累计模型起点恒为第一页，无前页可拉；末页追加后前移一张保持浏览连续
const handleLightboxEnd = async () => {
  const endedAt = lightboxList.value.length - 1
  const appended = lightboxContext.value === 'notes' ? await loadNotesNext() : await loadMediaNext()
  if (appended && lightboxIndex.value === endedAt) lightboxIndex.value += 1
}

// 头图背景候选：优先本地缩略图（历史数据原图 url 可能是 telegram 等慢速直链，
// 挂起期间既不显示也不触发 error），再原图、首图、首条手记图，逐个尝试直至加载成功
const heroFailedUrls = ref(new Set())
const heroImgRef = ref(null)
const heroCandidates = computed(() => {
  const cover = album.value?.coverImage || album.value?.coverFallback
  const coverObj = cover && typeof cover === 'object' ? cover : null
  const raw = [
    coverObj?.thumb,
    coverObj?.url,
    mediaItems.value[0]?.url,
    noteItems.value[0]?.url
  ].filter(Boolean)
  const resolved = raw.map(u => displayImageUrl(userStore.config?.site?.url, u, thumbWidth('large')))
  return [...new Set(resolved)]
})
const heroBg = computed(() => heroCandidates.value.find(u => !heroFailedUrls.value.has(u)) || '')
const markHeroFailed = () => {
  if (!heroBg.value) return
  const next = new Set(heroFailedUrls.value)
  next.add(heroBg.value)
  heroFailedUrls.value = next
}
// 慢源超时降级：候选图 4.5s 未加载完成则放弃，切到下一个候选
let heroLoadTimer = null
const clearHeroTimer = () => {
  if (heroLoadTimer) {
    clearTimeout(heroLoadTimer)
    heroLoadTimer = null
  }
}
const onHeroLoad = clearHeroTimer
const armHeroTimer = () => {
  clearHeroTimer()
  if (!heroBg.value) return
heroLoadTimer = setTimeout(() => {
    const img = heroImgRef.value
    if (img && !img.complete) {
      markHeroFailed()
    }
  }, 2000)
}
watch(heroBg, armHeroTimer, { immediate: true })

const albumName = computed(() => album.value?.name || accessInfo.value?.albumName || '...')

const absoluteTime = computed(() => {
  const t = album.value?.updatedAt
  if (!t) return ''
  return formatDate(t)
})

const relativeTime = computed(() => relativeFromNow(album.value?.updatedAt))

const ownerName = computed(() => {
  if (user.value?.username) return user.value.username
  const u = album.value?.user
  return u && typeof u === 'object' ? u.username : ''
})

// 分享复制：ClipboardAPI 优先，失败回退 execCommand
const copyShareLink = async () => {
  const url = window.location.href
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(url)
      message.success('链接已复制到剪贴板')
      return
    }
  } catch { /* 落入回退 */ }
  try {
    const ta = document.createElement('textarea')
    ta.value = url
    ta.style.cssText = 'position:fixed;top:-9999px;opacity:0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    if (ok) message.success('链接已复制到剪贴板')
    else message.error('复制失败，请手动复制地址栏链接')
  } catch {
    message.error('复制失败，请手动复制地址栏链接')
  }
}

const handleMoreMenu = ({ key }) => {
  if (key === 'copy') {
    copyShareLink()
    return
  }
  if (key === 'manage' && album.value?._id) {
    router.push(`/my/albums/${album.value._id}/manage`)
  }
}

// 游客访问计数：仅未登录访客上报，设备指纹 + 后端唯一索引双重去重
const reportAlbumView = async () => {
  if (accessDenied.value || !album.value?._id || userStore.token) return
  const albumKey = `stb_viewed_${album.value._id}`
  try {
    if (sessionStorage.getItem(albumKey)) return
  } catch { /* 继续上报，由后端去重 */ }
  try {
    const { data } = await axios.post(`/api/public/albums/${album.value._id}/view`, {
      fingerprint: getFingerprint()
    })
    if (typeof data?.viewCount === 'number') {
      const base = stats.value || { photos: 0, videos: 0, followers: 0 }
      stats.value = { ...base, viewCount: data.viewCount }
      try { sessionStorage.setItem(albumKey, '1') } catch { /* 忽略 */ }
    }
  } catch { /* 计数失败不影响浏览 */ }
}

const fetchUserInfo = async (id) => {
  try {
    const { data } = await axios.post(`/api/public/users/${id}`)
    user.value = data
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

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
    sessionStorage.setItem(tokenKey(), data.token)
    unlockPassword.value = ''
    message.success('解锁成功')
    accessDenied.value = false
    reloadCurrent()
  } catch ({ response }) {
    message.error(response?.data?.error || '解锁失败')
  } finally {
    unlocking.value = false
  }
}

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

const reloadCurrent = () => {
  if (view.value === 'notes') {
    noteSeq.value++
    noteItems.value = []
    notePage.value = 0
    noteTotal.value = 0
    loadNotesNext(true)
  } else {
    mediaSeq.value++
    mediaItems.value = []
    mediaPage.value = 0
    mediaTotal.value = 0
    loadMediaNext(true)
  }
}

const canGoBack = ref(false)
const heroRef = ref(null)
const albumBodyRef = ref(null)
const sentinelRef = ref(null)
const heroOutOfView = ref(false)
const showCompactBar = computed(() => accessDenied.value || heroOutOfView.value)

const drawerOpen = ref(false)
let drawerTouchY = 0
const onDrawerTouchStart = (e) => { drawerTouchY = e.touches[0]?.clientY || 0 }
const onDrawerTouchEnd = (e) => {
  const dy = (e.changedTouches[0]?.clientY || 0) - drawerTouchY
  if (dy > 60) drawerOpen.value = false
}
watch(drawerOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})

let heroObserver = null
let loadObserver = null

const setupObservers = () => {
  heroObserver?.disconnect()
  loadObserver?.disconnect()
  if (heroRef.value) {
    heroObserver = new IntersectionObserver(([entry]) => {
      heroOutOfView.value = !entry.isIntersecting
    })
    heroObserver.observe(heroRef.value)
  }
  if (sentinelRef.value) {
    loadObserver = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) loadNext()
    }, { rootMargin: '300px 0px' })
    loadObserver.observe(sentinelRef.value)
  }
}

watch([accessDenied, view], () => nextTick(setupObservers))

onMounted(async () => {
  canGoBack.value = !!history.state?.back
  // 分享页深底兜底：旧内核不支持 :has 时由 JS 保证顶部间隙不露白
  document.body.style.backgroundColor = '#0a0c10'
  syncWaterfallCols()
  window.addEventListener('resize', onWaterfallResize)
  if (route.name === 'AlbumDomain') {
    try {
      const { data } = await axios.get('/api/public/albums/by-domain', {
        params: { domain: window.location.hostname, slug: route.params.slug }
      })
      const id = data?.album?._id
      if (!id) {
        message.error('相册链接无效')
        return
      }
      albumId.value = id
      userId.value = null
    } catch {
      message.error('相册链接无效')
      return
    }
  } else {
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
  }
  const entryToken = typeof route.query.t === 'string' ? route.query.t : ''
  if (entryToken) {
    try {
      const { data } = await axios.post(`/api/public/albums/${albumId.value}/session`, qs.stringify({ token: entryToken }))
      sessionStorage.setItem(tokenKey(), data.token)
      cutoffLabel.value = data.cutoffLabel || (data.dateMode === 'same_day_only'
        ? `仅显示 ${formatDate(data.dayStart)} 当天内容`
        : (data.cutoff ? `当前可见：截至 ${formatDateTimeMinute(data.cutoff)}` : ''))
      const query = { ...route.query }
      delete query.t
      router.replace({ query })
    } catch (error) {
      sessionError.value = error?.response?.data?.error || '链接已失效，请回公众号重新获取'
      return
    }
  }
  startStayTracking()
  if (userId.value) fetchUserInfo(userId.value)
  if (view.value === 'notes') loadNotesNext(true)
  else loadMediaNext(true)
  nextTick(setupObservers)
})

onBeforeUnmount(() => {
  stopStayTracking()
  heroObserver?.disconnect()
  loadObserver?.disconnect()
  clearHeroTimer()
  window.removeEventListener('resize', onWaterfallResize)
  if (waterfallResizeRaf) cancelAnimationFrame(waterfallResizeRaf)
  document.body.style.overflow = ''
  document.body.style.backgroundColor = ''
})
</script>

<style scoped>
.cutoff-label { margin-left: 10px; font-size: 12px; color: var(--stb-text-3); }
.public-album-detail {
  background: #0a0c10;
  min-height: calc(100vh - 104px);
  color: #e8eaed;
}

.public-album-detail.with-tabs {
  padding-bottom: 84px;
}

/* 紧凑吸顶栏 */
.album-bar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 80;
  background: rgba(10, 12, 16, 0.9);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}

.bar-inner {
  max-width: 1100px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 9px 16px;
}

.bar-back {
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.1);
  color: #e8eaed;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.2s;
}

.bar-back:hover {
  background: rgba(255, 255, 255, 0.2);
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
  color: var(--stb-text-3);
  margin-top: 2px;
  display: flex;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
}

.bar-meta .dot {
  color: var(--stb-text-2);
}

.bar-filter,
.filter-btn {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 17px;
  background: rgba(255, 255, 255, 0.06);
  color: #e8eaed;
  font-size: 13px;
  cursor: pointer;
  transition: background 0.2s;
}

.bar-filter:hover,
.filter-btn:hover {
  background: rgba(255, 255, 255, 0.14);
}

/* 头图 */
.album-hero {
  position: relative;
  max-width: 1100px;
  margin: 0 auto;
  height: 480px;
  overflow: hidden;
  background: linear-gradient(160deg, #16233a 0%, #0d1420 60%, #0a0c10 100%);
}

.hero-img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.hero-shade {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(0, 0, 0, 0.45) 0%, rgba(0, 0, 0, 0.1) 40%, rgba(10, 12, 16, 0.85) 100%);
}

.hero-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px;
  z-index: 2;
}

.hero-more {
  height: 36px;
  padding: 0 14px;
  border: none;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  color: #fff;
  font-size: 14px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition: background 0.2s;
  /* 返回按钮缺失时 space-between 只剩单子元素会居左，auto 边距保证恒在右上角 */
  margin-left: auto;
}

/* dropdown 包裹后 button 不再是 flex 直接子元素，auto 边距挂在 wrapper 上保证恒在右上角 */
.hero-more-wrap {
  margin-left: auto;
}

.hero-more:hover {
  background: rgba(255, 255, 255, 0.3);
}

.hero-content {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 24px;
  z-index: 2;
}

.hero-title {
  margin: 0;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.25;
  color: #fff;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.5);
  word-break: break-word;
}

.hero-stats {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.88);
}

.hero-stats i {
  font-style: normal;
  color: rgba(255, 255, 255, 0.4);
}

.hero-owner {
  margin-top: 6px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.65);
}

/* 内容列 */
.album-body {
  max-width: 1100px;
  margin: 0 auto;
  padding: 0 16px;
}

.content-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 16px 0 12px;
}

.content-count {
  font-size: 13px;
  color: var(--stb-text-3);
}

.access-gate {
  min-height: calc(100vh - 220px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  text-align: center;
}

.access-gate :deep(.ant-result) {
  padding: 12px;
  width: 100%;
}

.access-gate :deep(.ant-result-title) {
  color: #e8eaed;
}

.gate-card {
  width: min(340px, 88vw);
  margin: 0 auto;
  padding: 20px 18px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
}

.gate-box + .gate-box {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px dashed rgba(255, 255, 255, 0.12);
}

.gate-box p {
  margin-bottom: 8px;
  color: #c9cfda;
}

.gate-input {
  width: 100%;
  max-width: none;
  margin: 0 0 10px;
}

.pending-tip {
  color: #faad14;
}

.empty-block {
  padding: 60px 0;
}

/* 媒体宫格 */
.media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(108px, 1fr));
  gap: 6px;
}

.grid-cell {
  position: relative;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border-radius: 8px;
  background: #161a21;
}

.grid-cell:hover {
  filter: brightness(1.08);
}

/* 瀑布流：JS 按 index % 列数轮流分列（新旧图穿插），列内按原比例纵向流动 */
.media-waterfall {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.media-waterfall .wf-col {
  flex: 1;
  min-width: 0;
}

.media-waterfall .wf-cell {
  margin-bottom: 8px;
  overflow: hidden;
  border-radius: 8px;
  background: #161a21;
}

.media-waterfall .wf-cell:hover {
  filter: brightness(1.08);
}

/* 大图流 */
.large-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.large-cell {
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  background: #161a21;
}

/* 日期分组 */
.day-group + .day-group {
  margin-top: 22px;
}

.day-label {
  font-size: 14px;
  font-weight: 600;
  color: #c9cfda;
  padding: 8px 2px 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  margin-bottom: 12px;
}

.day-group .media-grid {
  margin-bottom: 0;
}

/* 共享事件时间轴 */
.note-stream .timeline {
  position: relative;
  padding-left: 20px;
}

.note-stream .timeline::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 8px;
  bottom: 8px;
  width: 2px;
  background: rgba(255, 255, 255, 0.08);
  border-radius: 1px;
}

.tl-item {
  position: relative;
  margin-bottom: 18px;
}

.tl-dot {
  position: absolute;
  left: -20px;
  top: 7px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.18);
}

.tl-card {
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 12px;
  padding: 12px 14px;
}

.tl-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.tl-time {
  font-size: 14px;
  color: #e8eaed;
  font-weight: 500;
}

.tl-count {
  min-width: 22px;
  height: 20px;
  padding: 0 7px;
  border-radius: 10px;
  background: rgba(59, 130, 246, 0.16);
  color: #7db3ff;
  font-size: 12px;
  line-height: 20px;
  text-align: center;
}

.tl-edit {
  margin-left: auto;
  height: 26px;
  padding: 0 12px;
  border: 1px solid rgba(59, 130, 246, 0.45);
  border-radius: 13px;
  background: rgba(59, 130, 246, 0.12);
  color: #7db3ff;
  font-size: 12px;
  cursor: pointer;
  transition: background 0.2s;
}

.tl-edit:hover {
  background: rgba(59, 130, 246, 0.22);
}

.tl-note {
  margin: 0 0 10px;
  font-size: 13px;
  line-height: 1.7;
  color: #b8bec9;
  white-space: pre-wrap;
  word-break: break-word;
}

.tl-thumbs {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 6px;
}

.tl-thumb {
  position: relative;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border-radius: 8px;
  background: #161a21;
}

.tl-ovl {
  position: absolute;
  right: 4px;
  top: 4px;
  padding: 1px 6px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.62);
  color: #fff;
  font-size: 11px;
  line-height: 16px;
  cursor: pointer;
}

.tl-loading {
  text-align: center;
  color: var(--stb-text-2);
  font-size: 13px;
  padding: 8px 0 4px;
}

/* 累计加载 */
.load-sentinel {
  height: 1px;
}

.load-more {
  display: flex;
  justify-content: center;
  padding: 18px 0 8px;
}

/* 底部 Tab */
.album-tabs {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 90;
  display: flex;
  background: rgba(13, 16, 22, 0.94);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  padding-bottom: env(safe-area-inset-bottom, 0);
}

/* 影片流（z-index 1200）打开时，Tab 栏浮于其上，保持页面导航可达 */
.album-tabs.film-mode {
  z-index: 1210;
}

.tab-item {
  flex: 1;
  min-height: 56px;
  border: none;
  background: transparent;
  color: var(--stb-text-3);
  font-size: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  cursor: pointer;
  transition: color 0.2s;
}

.tab-item .anticon {
  font-size: 20px;
}

.tab-item.active {
  color: #4c9aff;
}

/* 筛选抽屉 */
.fd-root {
  position: fixed;
  inset: 0;
  z-index: 1000;
}

.fd-fade-enter-active,
.fd-fade-leave-active {
  transition: opacity 0.22s ease;
}

.fd-fade-enter-active .fd-panel,
.fd-fade-leave-active .fd-panel {
  transition: transform 0.22s ease;
}

.fd-fade-enter-from,
.fd-fade-leave-to {
  opacity: 0;
}

.fd-fade-enter-from .fd-panel,
.fd-fade-leave-to .fd-panel {
  transform: translateY(100%);
}

.fd-mask {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.55);
}

.fd-panel {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  max-height: 78vh;
  overflow-y: auto;
  background: #14181f;
  border-radius: 16px 16px 0 0;
  padding: 8px 16px calc(20px + env(safe-area-inset-bottom, 0));
}

.fd-handle {
  width: 40px;
  height: 4px;
  border-radius: 2px;
  background: rgba(255, 255, 255, 0.2);
  margin: 6px auto 10px;
}

.fd-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.fd-title {
  font-size: 16px;
  font-weight: 600;
  color: #f5f7fa;
}

.fd-close {
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  color: #c9cfda;
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.fd-section {
  padding: 12px 0 4px;
}

.fd-label {
  font-size: 13px;
  color: var(--stb-text-3);
  margin-bottom: 10px;
}

.fd-opts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.fd-opts-col {
  flex-direction: column;
  flex-wrap: nowrap;
  gap: 8px;
}

.fd-opt {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 38px;
  padding: 0 14px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 19px;
  background: rgba(255, 255, 255, 0.04);
  color: #c9cfda;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.18s ease;
}

.fd-opt-row {
  width: 100%;
  border-radius: 10px;
}

.fd-opt.on {
  background: rgba(76, 154, 255, 0.16);
  border-color: rgba(76, 154, 255, 0.65);
  color: #7db4ff;
}

/* 平板 768-1199 */
@media screen and (min-width: 768px) and (max-width: 1199.98px) {
  .album-hero {
    height: 420px;
  }

  .hero-title {
    font-size: 26px;
  }

  .album-body {
    padding: 0 14px;
  }

  .media-grid {
    grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
  }

  .media-waterfall {
    gap: 6px;
  }
}

/* H5 / 小屏 */
@media screen and (max-width: 767.98px) {
  .album-hero {
    max-width: 100%;
    height: 52vh;
  }

  .hero-title {
    font-size: 23px;
  }

  .hero-stats {
    font-size: 13px;
  }

  .hero-content {
    padding: 18px 16px;
  }

  .album-body {
    padding: 0 10px;
  }

  .bar-inner {
    padding: 8px 12px;
    gap: 10px;
  }

  .bar-title {
    font-size: 15px;
  }

  .media-grid {
    grid-template-columns: repeat(3, 1fr);
    gap: 4px;
  }

  .media-waterfall {
    gap: 6px;
  }

  .media-waterfall .wf-cell {
    margin-bottom: 6px;
    border-radius: 6px;
  }

  .tl-thumb {
    border-radius: 6px;
  }

  .tl-thumbs {
    grid-template-columns: repeat(3, 1fr);
  }
}

@media screen and (max-width: 400px) {
  .hero-title {
    font-size: 21px;
  }

  .bar-meta {
    font-size: 11px;
  }
}

.tourist-upload-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 12px;
  border: 1px solid #1677ff;
  border-radius: 6px;
  color: #1677ff;
  background: transparent;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s;
}
.tourist-upload-btn:hover {
  background: #e6f4ff;
}

.tourist-upload-panel {
  margin: 12px 0 16px;
  padding: 16px;
  background: var(--stb-surface);
  border: 1px solid var(--stb-border-soft);
  border-radius: 10px;
  box-shadow: var(--stb-shadow);
}
.tourist-upload-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  font-size: 15px;
  font-weight: 600;
  color: var(--stb-text);
}
.tourist-upload-close {
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 16px;
  color: var(--stb-text-3);
}
.tourist-upload-close:hover {
  color: var(--stb-text);
}
.tourist-upload-drag {
  background: var(--stb-surface-soft);
}
.tourist-upload-drag .ant-upload-drag-icon {
  color: #1677ff;
}
.tourist-email-row {
  margin: 12px 0;
}
.tourist-email-input {
  max-width: 420px;
}
.tourist-file-list {
  margin-top: 16px;
}
.tourist-file-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--stb-text-3);
}
.tourist-file-actions {
  display: flex;
  gap: 8px;
}
.tourist-file-items {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tourist-file-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px;
  background: var(--stb-surface-soft);
  border-radius: 8px;
}
.tourist-file-preview {
  width: 56px;
  height: 56px;
  border-radius: 6px;
  overflow: hidden;
  flex-shrink: 0;
  background: #f0f0f0;
}
.tourist-file-preview img,
.tourist-file-preview video {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.tourist-file-info {
  flex: 1;
  min-width: 0;
}
.tourist-file-name {
  font-size: 13px;
  color: var(--stb-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tourist-file-size {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-top: 2px;
}
.tourist-file-status {
  margin-top: 6px;
  font-size: 12px;
}
.tourist-success-text {
  color: #52c41a;
}
.tourist-error-text {
  color: #ff4d4f;
}
.tourist-file-actions {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.tourist-empty-tip {
  margin-top: 16px;
  text-align: center;
  color: var(--stb-text-3);
}
</style>
