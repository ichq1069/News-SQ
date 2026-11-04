<template>
  <teleport to="body">
    <transition name="glb-fade">
      <div v-if="visible" class="glb-root" role="dialog" aria-modal="true">
        <!-- 顶栏：计数 + 关闭 -->
        <div class="glb-top">
          <div class="glb-top-left">
            <span class="glb-counter">{{ index + 1 }} / {{ images.length }}</span>
            <span v-if="loading" class="glb-loading-more">加载中…</span>
            <button
              v-if="!isVideo && currentSrc"
              class="glb-mockup-btn"
              type="button"
              @click="goMockup"
            >
              生成样机
            </button>
          </div>
          <button class="glb-icon-btn" type="button" aria-label="关闭" @click="close">
            <CloseOutlined />
          </button>
        </div>

        <!-- 左右切换 -->
        <button
          v-if="images.length > 1"
          class="glb-nav glb-prev"
          type="button"
          aria-label="上一张"
          @click.stop="prev"
        >
          <LeftOutlined />
        </button>
        <button
          v-if="images.length > 1"
          class="glb-nav glb-next"
          type="button"
          aria-label="下一张"
          @click.stop="next"
        >
          <RightOutlined />
        </button>

        <!-- 大图舞台：先显示缩略图预览，原图加载完成后淡入替换；视频走原生播放器 -->
        <div class="glb-stage" @click.self="close" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
          <video
            v-if="isVideo"
            class="glb-video"
            :src="videoSrc"
            controls
            playsinline
            preload="metadata"
            @canplay="fullReady = true"
            @error="fullFailed = true"
          ></video>
          <template v-else>
            <img
              v-if="previewSrc && !previewFailed"
              class="glb-img glb-preview"
              :class="{ 'is-loaded': fullReady }"
              :src="previewSrc"
              alt=""
              draggable="false"
              referrerpolicy="no-referrer"
              @error="previewFailed = true"
            />
            <img
              v-if="currentSrc && !fullFailed"
              class="glb-img glb-full"
              :class="{ 'is-loaded': fullReady }"
              :src="currentSrc"
              alt=""
              draggable="false"
              referrerpolicy="no-referrer"
              @load="fullReady = true"
              @error="onFullError"
            />
            <div v-if="(!previewSrc || previewFailed) && !fullReady && !fullFailed" class="glb-loading">
              <a-spin size="large" />
            </div>
          </template>
          <div v-if="isVideo && !fullReady && !fullFailed" class="glb-loading">
            <a-spin size="large" />
          </div>
        </div>

        <!-- 底部缩略图条 -->
        <div v-if="images.length > 1" class="glb-strip" ref="stripRef">
          <button
            v-for="(item, i) in images"
            :key="i"
            class="glb-thumb"
            :class="{ active: i === index }"
            type="button"
            :aria-label="`第 ${i + 1} 张`"
            @click="go(i)"
          >
            <video
              v-if="item.mediaType === 'video'"
              class="glb-thumb-video"
              :src="(item.thumb ? item.src : item.src + '#t=0.1')"
              preload="metadata"
              muted
            ></video>
            <img v-else :src="item.thumb || item.src" alt="" loading="lazy" draggable="false" referrerpolicy="no-referrer" />
          </button>
        </div>
      </div>
    </transition>
  </teleport>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { CloseOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons-vue'

const props = defineProps({
  images: { type: Array, default: () => [] },
  visible: { type: Boolean, default: false },
  index: { type: Number, default: 0 },
  // 跨页加载中：翻到当前页边界时由父组件拉取相邻页
  loading: { type: Boolean, default: false }
})
const emit = defineEmits(['update:visible', 'update:index', 'close', 'atStart', 'atEnd'])

const router = useRouter()

// 跳到样机工坊，把当前原图带过去当壁纸
function goMockup() {
  const url = currentChain.value[0] || currentSrc.value
  if (!url) return
  emit('close')
  router.push({ path: '/mockup', query: { wallpaper: url } })
}

const fullReady = ref(false)
// 原图加载失败时保留预览层兜底，避免显示裂图
const fullFailed = ref(false)
const previewFailed = ref(false)
// 容灾回退链当前位置：原始地址 → Tele → R2 → 主存储
const fbIndex = ref(0)
const stripRef = ref(null)

const currentChain = computed(() => {
  const item = props.images[props.index]
  if (Array.isArray(item?.chain) && item.chain.length) return item.chain
  return item?.src ? [item.src] : []
})
const currentSrc = computed(() => currentChain.value[fbIndex.value] || '')
const isVideo = computed(() => props.images[props.index]?.mediaType === 'video')
// 视频加媒体片段定位到首帧，暂停时也能看到画面
const videoSrc = computed(() => (isVideo.value ? `${currentSrc.value}#t=0.1` : ''))
// 预览层：优先缩略图，列表页刚加载过、浏览器已有缓存，可秒开
const previewSrc = computed(() => {
  const item = props.images[props.index]
  return item?.thumb || item?.src || ''
})

// 原图失败先切回退链下一地址，链用尽才进入失败态
const onFullError = () => {
  if (fbIndex.value < currentChain.value.length - 1) {
    fbIndex.value += 1
    fullReady.value = false
  } else {
    fullFailed.value = true
  }
}

// 切换图片时重置加载态，先显示缩略图预览，原图 load 后淡入
watch(() => props.index, () => {
  fullReady.value = false
  fullFailed.value = false
  previewFailed.value = false
  fbIndex.value = 0
  preloadNeighbours()
  scrollStripToActive()
}, { immediate: false })

watch(() => props.visible, (val) => {
  if (val) {
    fullReady.value = false
    fullFailed.value = false
    previewFailed.value = false
    fbIndex.value = 0
    document.body.style.overflow = 'hidden'
    nextTick(() => {
      preloadNeighbours()
      scrollStripToActive()
    })
  } else {
    document.body.style.overflow = ''
  }
})

const preload = (i) => {
  const item = props.images[i]
  if (!item?.src || item.mediaType === 'video') return
  const img = new Image()
  img.src = item.src
}

const preloadNeighbours = () => {
  preload(props.index - 1)
  preload(props.index + 1)
}

const scrollStripToActive = () => {
  nextTick(() => {
    const strip = stripRef.value
    if (!strip) return
    const el = strip.children[props.index]
    if (el) el.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' })
  })
}

const go = (i) => {
  if (i < 0 || i >= props.images.length || i === props.index) return
  emit('update:index', i)
}
// 到达边界时通知父组件加载相邻页，越过边界继续浏览
const prev = () => {
  if (props.index > 0) go(props.index - 1)
  else emit('atStart')
}
const next = () => {
  if (props.index < props.images.length - 1) go(props.index + 1)
  else emit('atEnd')
}

const close = () => {
  emit('update:visible', false)
  emit('close')
}

// 键盘：← → 切换，Esc 关闭
const onKeydown = (e) => {
  if (!props.visible) return
  if (e.key === 'Escape') close()
  else if (e.key === 'ArrowLeft') prev()
  else if (e.key === 'ArrowRight') next()
}

// 触摸滑动切换（H5）
let touchX = 0
let touchY = 0
const onTouchStart = (e) => {
  const t = e.touches[0]
  touchX = t.clientX
  touchY = t.clientY
}
const onTouchEnd = (e) => {
  const t = e.changedTouches[0]
  const dx = t.clientX - touchX
  const dy = t.clientY - touchY
  if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
    if (dx < 0) next()
    else prev()
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<style scoped>
.glb-root {
  position: fixed;
  inset: 0;
  z-index: 1100;
  background: rgba(0, 0, 0, 0.94);
  display: flex;
  flex-direction: column;
}

.glb-fade-enter-active,
.glb-fade-leave-active {
  transition: opacity 0.2s ease;
}

.glb-fade-enter-from,
.glb-fade-leave-to {
  opacity: 0;
}

.glb-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 3;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
}

.glb-counter {
  color: rgba(255, 255, 255, 0.9);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}

.glb-top-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.glb-loading-more {
  padding: 2px 8px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.14);
  color: rgba(255, 255, 255, 0.75);
  font-size: 12px;
}

.glb-mockup-btn {
  padding: 3px 12px;
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.92);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.2s;
}

.glb-mockup-btn:hover {
  background: rgba(255, 255, 255, 0.26);
}

.glb-icon-btn {
  width: 40px;
  height: 40px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-size: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.2s;
}

.glb-icon-btn:hover {
  background: rgba(255, 255, 255, 0.24);
}

.glb-nav {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 3;
  width: 44px;
  height: 44px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.2s;
}

.glb-nav:hover {
  background: rgba(255, 255, 255, 0.26);
}

.glb-prev {
  left: 14px;
}

.glb-next {
  right: 14px;
}

.glb-stage {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 56px 64px 12px;
  position: relative;
}

.glb-img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  user-select: none;
  opacity: 0;
  transition: opacity 0.25s ease;
}

.glb-video {
  max-width: 100%;
  max-height: 100%;
  outline: none;
  background: #000;
}

/* 预览层：铺满舞台立即显示缩略图，原图就绪后淡出 */
.glb-preview {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  opacity: 1;
  filter: blur(16px);
  transform: scale(1.02);
  transition:
    opacity 0.35s ease,
    filter 0.35s ease,
    transform 0.35s ease;
}

.glb-preview.is-loaded {
  opacity: 0;
  filter: blur(0);
  transform: none;
}

/* 原图层：load 完成后淡入替换 */
.glb-full.is-loaded {
  opacity: 1;
}

.glb-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.glb-loading :deep(.ant-spin-text) {
  color: rgba(255, 255, 255, 0.75);
}

.glb-strip {
  flex-shrink: 0;
  display: flex;
  gap: 8px;
  padding: 10px 16px 16px;
  overflow-x: auto;
  scrollbar-width: none;
  -webkit-overflow-scrolling: touch;
}

.glb-strip::-webkit-scrollbar {
  display: none;
}

.glb-thumb {
  flex-shrink: 0;
  width: 56px;
  height: 56px;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 6px;
  overflow: hidden;
  background: none;
  cursor: pointer;
  opacity: 0.55;
  transition: opacity 0.2s, border-color 0.2s;
}

.glb-thumb img,
.glb-thumb-video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  pointer-events: none;
  background: #000;
}

.glb-thumb:hover {
  opacity: 0.85;
}

.glb-thumb.active {
  opacity: 1;
  border-color: #fff;
}

/* H5：箭头常驻半透明、舞台边距收紧、缩略图加大触控区 */
@media screen and (max-width: 768px) {
  .glb-nav {
    width: 38px;
    height: 38px;
    background: rgba(0, 0, 0, 0.35);
    border: 1px solid rgba(255, 255, 255, 0.2);
  }

  .glb-prev {
    left: 6px;
  }

  .glb-next {
    right: 6px;
  }

  .glb-stage {
    padding: 52px 10px 8px;
  }

  .glb-thumb {
    width: 64px;
    height: 64px;
  }
}
</style>
