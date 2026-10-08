<template>
  <transition name="film-fade">
    <div
      v-if="visible"
      ref="rootRef"
      class="film-feed"
      :class="{ dragging }"
      @touchstart.passive="onTouchStart"
      @touchmove="onTouchMove"
      @touchend.passive="onTouchEnd"
      @touchcancel.passive="onTouchEnd"
      @wheel.prevent="onWheel"
      @click.self="togglePlay"
    >
      <!-- 顶部操作条 -->
      <div class="ff-top" @click.stop>
        <button class="ff-btn" type="button" aria-label="关闭" @click="close">
          <CloseOutlined />
        </button>
        <span class="ff-index">{{ total ? `${index + 1} / ${total}` : `${items.length ? index + 1 : 0}` }}</span>
        <button class="ff-btn" type="button" :aria-label="muted ? '取消静音' : '静音'" @click="toggleMute">
          <AudioMutedOutlined v-if="muted" />
          <SoundOutlined v-else />
        </button>
      </div>

      <!-- 影片舞台 -->
      <div class="ff-stage">
        <div v-if="!items.length && !loading" class="ff-empty">
          <p>暂无影片</p>
          <button class="ff-empty-btn" type="button" @click="close">返回</button>
        </div>
        <div v-else-if="!items.length && loading" class="ff-empty"><a-spin /></div>

        <div
          v-for="entry in windowItems"
          :key="entry.item._id"
          class="ff-slide"
          :style="slideStyle(entry.i)"
        >
          <video
            :ref="(el) => setVideoRef(entry.i, el)"
            :key="`${entry.item._id}-${retryTokens[entry.item._id] || 0}`"
            class="ff-video"
            :src="videoSrc(entry.item)"
            :muted="muted"
            :autoplay="entry.i === index"
            playsinline
            webkit-playsinline
            :preload="entry.i === index ? 'auto' : 'metadata'"
            @error="onVideoError(entry.i)"
            @ended="onEnded"
            @click.stop="togglePlay"
          />
          <div v-if="videoErrorId === entry.item._id" class="ff-error" @click.stop>
            <p>影片加载失败</p>
            <button class="ff-empty-btn" type="button" @click="retryCurrent">重试</button>
          </div>
        </div>

        <!-- 末页加载 / 分页失败 -->
        <div v-if="isAtTail && (loading || loadMoreFailed)" class="ff-tail" :style="bottomStyle" @click.stop>
          <a-spin v-if="loading" />
          <button v-else class="ff-empty-btn" type="button" @click="requestLoadMore">加载失败，点击重试</button>
        </div>
      </div>

      <!-- 底部备注 -->
      <div v-if="currentRemarks" class="ff-bottom" :style="bottomStyle">
        <p>{{ currentRemarks }}</p>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { CloseOutlined, SoundOutlined, AudioMutedOutlined } from '@ant-design/icons-vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  items: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  hasMore: { type: Boolean, default: false },
  total: { type: Number, default: 0 },
  // 底部导航栏等悬浮层高度：流内底部 UI 上移避让
  bottomInset: { type: Number, default: 0 }
})
const emit = defineEmits(['update:visible', 'load-more'])

const rootRef = ref(null)
const index = ref(0)
const dragOffset = ref(0)
const dragging = ref(false)
const muted = ref(true)
const videoErrorId = ref(null)
const retryTokens = ref({})
const loadMoreFailed = ref(false)

const SWIPE_THRESHOLD = 60
const WHEEL_THRESHOLD = 60

const videoEls = new Map()
let touchStartX = 0
let touchStartY = 0
let touchAxis = null
let wheelAcc = 0
let wheelTimer = null
let animTimer = null
let isAnimating = false
let savedScrollY = 0
let loadMorePending = false
let tailLenAtRequest = 0

const windowItems = computed(() => {
  const out = []
  for (let i = Math.max(0, index.value - 1); i <= Math.min(props.items.length - 1, index.value + 1); i++) {
    out.push({ i, item: props.items[i] })
  }
  return out
})

const currentRemarks = computed(() => {
  const item = props.items[index.value]
  return item?.remarks ? String(item.remarks).trim() : ''
})

const isAtTail = computed(() => props.items.length > 0 && index.value >= props.items.length - 1)

const bottomStyle = computed(() => ({ marginBottom: `${props.bottomInset}px` }))

const videoSrc = (item) => {
  const url = item?.url || ''
  if (!url) return ''
  return item?.thumb ? url : `${url}#t=0.1`
}

const slideStyle = (i) => {
  const offset = (i - index.value) * 100
  const dy = dragOffset.value
  // 拖拽跟手零延迟响应，松手切换/回弹走 0.3s 过渡
  const transition = dragging.value
    ? 'none'
    : (isAnimating ? 'transform 0.3s cubic-bezier(0.22, 0.61, 0.36, 1)' : 'none')
  return {
    transform: `translateY(calc(${offset}% + ${dy}px))`,
    transition
  }
}

const setVideoRef = (i, el) => {
  if (el) videoEls.set(i, el)
  else videoEls.delete(i)
}

const currentVideo = () => videoEls.get(index.value)

const playCurrent = () => {
  const v = currentVideo()
  if (!v) return
  v.muted = muted.value
  const p = v.play()
  if (p && p.catch) p.catch(() => {})
}

const pauseOthers = () => {
  videoEls.forEach((v, i) => {
    if (i !== index.value && v && !v.paused) v.pause()
  })
}

const clearError = () => { videoErrorId.value = null }

const goTo = (nextIndex) => {
  const clamped = Math.max(0, Math.min(props.items.length - 1, nextIndex))
  if (clamped === index.value) return false
  isAnimating = true
  clearTimeout(animTimer)
  animTimer = setTimeout(() => { isAnimating = false }, 320)
  const prevEl = currentVideo()
  if (prevEl && !prevEl.paused) prevEl.pause()
  index.value = clamped
  dragOffset.value = 0
  clearError()
  nextTick(() => {
    pauseOthers()
    playCurrent()
  })
  return true
}

const goNext = () => {
  if (index.value < props.items.length - 1) return goTo(index.value + 1)
  if (props.hasMore && !props.loading) requestLoadMore()
  return false
}

const goPrev = () => goTo(index.value - 1)

const requestLoadMore = () => {
  if (loadMorePending) return
  loadMorePending = true
  loadMoreFailed.value = false
  tailLenAtRequest = props.items.length
  emit('load-more')
}

// 分页结束（成功追加或失败）后判定：长度未增长即失败，显示重试
watch(() => props.loading, (loading) => {
  if (loading) return
  if (!loadMorePending) return
  loadMorePending = false
  if (props.items.length <= tailLenAtRequest) loadMoreFailed.value = true
})

// ---- 触摸滑动 ----
const onTouchStart = (e) => {
  if (isAnimating) return
  const t = e.touches[0]
  touchStartX = t.clientX
  touchStartY = t.clientY
  touchAxis = null
}

const onTouchMove = (e) => {
  if (isAnimating) return
  const t = e.touches[0]
  const dx = t.clientX - touchStartX
  const dy = t.clientY - touchStartY
  if (!touchAxis) {
    if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return
    touchAxis = Math.abs(dy) > Math.abs(dx) ? 'y' : 'x'
    if (touchAxis === 'y') dragging.value = true
  }
  if (touchAxis !== 'y') return
  e.preventDefault()
  // 首条继续下拉 / 末条继续上拉施加阻尼
  const atTop = index.value === 0 && dy > 0
  const atBottom = index.value === props.items.length - 1 && dy < 0
  dragOffset.value = (atTop || atBottom) ? dy * 0.3 : dy
}

const onTouchEnd = () => {
  if (touchAxis !== 'y') { touchAxis = null; return }
  const dy = dragOffset.value
  dragging.value = false
  touchAxis = null
  isAnimating = true
  clearTimeout(animTimer)
  animTimer = setTimeout(() => { isAnimating = false }, 320)
  if (Math.abs(dy) >= SWIPE_THRESHOLD) {
    dy < 0 ? goNext() : goPrev()
  }
  dragOffset.value = 0
}

// ---- 桌面滚轮 ----
const onWheel = (e) => {
  if (props.visible) e.preventDefault()
  if (isAnimating || dragging.value) return
  wheelAcc += e.deltaY
  clearTimeout(wheelTimer)
  wheelTimer = setTimeout(() => { wheelAcc = 0 }, 200)
  if (Math.abs(wheelAcc) >= WHEEL_THRESHOLD) {
    const dir = wheelAcc > 0 ? 1 : -1
    wheelAcc = 0
    dir > 0 ? goNext() : goPrev()
  }
}

// ---- 键盘 ----
const onKeydown = (e) => {
  if (!props.visible) return
  if (e.key === 'Escape') { e.preventDefault(); close() }
  else if (e.key === 'ArrowDown' || e.key === 'PageDown') { e.preventDefault(); goNext() }
  else if (e.key === 'ArrowUp' || e.key === 'PageUp') { e.preventDefault(); goPrev() }
  else if (e.key === ' ') { e.preventDefault(); togglePlay() }
}

// ---- 播放控制 ----
const togglePlay = () => {
  const v = currentVideo()
  if (!v || videoErrorId.value) return
  if (v.paused) playCurrent()
  else v.pause()
}

const toggleMute = () => {
  muted.value = !muted.value
  const v = currentVideo()
  if (v) v.muted = muted.value
  if (!muted.value) playCurrent()
}

const onVideoError = (i) => {
  if (i === index.value) videoErrorId.value = props.items[i]?._id || 'error'
}

const retryCurrent = () => {
  const item = props.items[index.value]
  if (!item) return
  clearError()
  retryTokens.value = { ...retryTokens.value, [item._id]: (retryTokens.value[item._id] || 0) + 1 }
  nextTick(() => playCurrent())
}

// 播完自动切下一条；末条且无下一页停留结尾画面
const onEnded = () => {
  if (index.value < props.items.length - 1) {
    goNext()
  } else if (props.hasMore) {
    requestLoadMore()
  }
}

// ---- 打开 / 关闭 ----
const close = () => {
  const v = currentVideo()
  if (v) v.pause()
  emit('update:visible', false)
}

const lockScroll = () => {
  savedScrollY = window.scrollY
  document.body.style.overflow = 'hidden'
}

const unlockScroll = () => {
  document.body.style.overflow = ''
  window.scrollTo(0, savedScrollY)
}

watch(() => props.visible, (open) => {
  if (open) {
    lockScroll()
    index.value = 0
    dragOffset.value = 0
    clearError()
    nextTick(() => playCurrent())
  } else {
    unlockScroll()
    pauseOthers()
  }
})

// items 追加/刷新：按 _id 校准当前条，空列表归零
watch(() => props.items.length, (len, oldLen) => {
  if (!len) { index.value = 0; return }
  if (index.value > len - 1) index.value = len - 1
  if (len > oldLen && loadMoreFailed.value) loadMoreFailed.value = false
  nextTick(() => { pauseOthers(); playCurrent() })
})

// 深度刷新（切换视图重载列表）：锚定首条
watch(() => props.items, (list, oldList) => {
  if (!list?.length) { index.value = 0; return }
  const cur = oldList?.[index.value]
  if (!cur) { index.value = 0; return }
  const idx = list.findIndex((x) => x._id === cur._id)
  index.value = idx >= 0 ? idx : 0
  nextTick(() => { pauseOthers(); playCurrent() })
})

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  clearTimeout(wheelTimer)
  clearTimeout(animTimer)
  document.body.style.overflow = ''
})

defineExpose({ close })
</script>

<style scoped>
.film-feed {
  position: fixed;
  inset: 0;
  z-index: 1200;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  background: #000;
  overflow: hidden;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}

.film-fade-enter-active,
.film-fade-leave-active {
  transition: opacity 0.22s ease;
}
.film-fade-enter-from,
.film-fade-leave-to {
  opacity: 0;
}

.ff-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: calc(env(safe-area-inset-top, 0px) + 12px) 16px 12px;
  background: linear-gradient(to bottom, rgba(0, 0, 0, 0.55), transparent);
}

.ff-btn {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
  font-size: 18px;
  cursor: pointer;
  backdrop-filter: blur(4px);
}

.ff-btn:active {
  transform: scale(0.92);
}

.ff-index {
  color: rgba(255, 255, 255, 0.92);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.5);
}

.ff-stage {
  position: absolute;
  inset: 0;
  overflow: hidden;
}

.ff-slide {
  position: absolute;
  inset: 0;
  will-change: transform;
}

.ff-video {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #000;
  display: block;
}

.ff-error,
.ff-empty {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: rgba(255, 255, 255, 0.85);
  background: rgba(0, 0, 0, 0.72);
  font-size: 14px;
  z-index: 5;
}

.ff-empty {
  background: #000;
}

.ff-empty-btn {
  padding: 8px 22px;
  border: 1px solid rgba(255, 255, 255, 0.4);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-size: 14px;
  cursor: pointer;
}

.ff-tail {
  position: absolute;
  left: 50%;
  bottom: calc(env(safe-area-inset-bottom, 0px) + 86px);
  transform: translateX(-50%);
  z-index: 8;
}

.ff-tail :deep(.ant-spin-text) {
  color: rgba(255, 255, 255, 0.8);
}

.ff-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 9;
  padding: 40px 16px calc(env(safe-area-inset-bottom, 0px) + 20px);
  background: linear-gradient(to top, rgba(0, 0, 0, 0.6), transparent);
  pointer-events: none;
}

.ff-bottom p {
  margin: 0;
  color: rgba(255, 255, 255, 0.95);
  font-size: 14px;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.6);
}

@media screen and (min-width: 769px) {
  .ff-video {
    max-width: min(100vw, calc(100dvh * 9 / 16));
    margin: 0 auto;
  }
}
</style>
