<template>
  <div class="media-cell" :style="cellStyle" @click="$emit('click', item)">
    <video
      v-if="isVideo"
      class="media-cell-video"
      :src="videoSrc"
      preload="metadata"
      muted
      playsinline
    ></video>
    <img
      v-else
      class="media-cell-image"
      :class="{ 'is-loaded': loaded }"
      :src="imageSrc"
      alt=""
      loading="lazy"
      decoding="async"
      referrerpolicy="no-referrer"
      draggable="false"
      @load="onLoad"
      @error="onImgError"
    />
    <span v-if="isVideo" class="media-cell-play" aria-hidden="true">
      <svg viewBox="0 0 48 48" width="28" height="28">
        <circle cx="24" cy="24" r="22" fill="rgba(0,0,0,0.55)" />
        <path d="M19 15.5v17l14-8.5z" fill="#fff" />
      </svg>
    </span>
    <span v-if="isVideo && durationLabel" class="media-cell-duration">{{ durationLabel }}</span>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useUserStore } from '@/stores/user'
import { displayImageUrl, resolveImageUrl, thumbWidth } from '@/stores/url'
import { advanceImageFallback } from '@/stores/imageFallback'

const props = defineProps({
  item: { type: Object, required: true },
  width: { type: Number, default: 0 }
})
defineEmits(['click'])

const userStore = useUserStore()

const isVideo = computed(() => props.item?.mediaType === 'video')

const imageSrc = computed(() =>
  displayImageUrl(userStore.config?.site?.url, props.item?.thumb || props.item?.url, props.width || thumbWidth('list'))
)

const loaded = ref(false)

watch(imageSrc, () => {
  loaded.value = false
})

const onLoad = () => {
  loaded.value = true
}

// 缩略图失败先落主图，主图失败按 原始地址 → Tele → R2 → 主存储 继续回退
const onImgError = (event) => {
  loaded.value = false
  advanceImageFallback(event, props.item, userStore.config?.site?.url)
}

// #t=0.1 让浏览器 seek 到首帧并渲染出来，替代缺失的视频缩略图
const videoSrc = computed(() => {
  const url = resolveImageUrl(userStore.config?.site?.url, props.item?.url)
  return url ? `${url}#t=0.1` : ''
})

// 父容器高度为 auto 时（网格/卡片封面），用原始宽高锁定占位比例，避免视频塌成默认 150px
const cellStyle = computed(() => {
  const w = Number(props.item?.width)
  const h = Number(props.item?.height)
  return w > 0 && h > 0 ? { aspectRatio: `${w} / ${h}` } : undefined
})

const durationLabel = computed(() => {
  const d = props.item?.duration
  if (!d || !isFinite(d)) return ''
  const total = Math.round(d)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const ss = String(s).padStart(2, '0')
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`
})
</script>

<style scoped>
.media-cell {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: #14181f;
  cursor: pointer;
}

.media-cell-video,
.media-cell-image {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  filter: blur(18px);
  transform: scale(1.04);
  opacity: 0;
  transition:
    filter 0.45s ease,
    transform 0.45s ease,
    opacity 0.3s ease;
}

.media-cell-image.is-loaded {
  filter: none;
  transform: none;
  opacity: 1;
}

@media (prefers-reduced-motion: reduce) {
  .media-cell-image {
    filter: none;
    transform: none;
    opacity: 1;
    transition: none;
  }
}

.media-cell-image {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.media-cell-play {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
}

.media-cell-duration {
  position: absolute;
  right: 6px;
  bottom: 6px;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.65);
  color: #fff;
  font-size: 12px;
  line-height: 1.6;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
}
</style>
