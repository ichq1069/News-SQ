<template>
  <teleport to="body">
    <transition name="glb-fade">
      <div v-if="visible" class="glb-root" role="dialog" aria-modal="true">
        <!-- 顶栏：计数 + 关闭 -->
        <div class="glb-top">
          <span class="glb-counter">{{ index + 1 }} / {{ images.length }}</span>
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

        <!-- 大图舞台 -->
        <div class="glb-stage" @click.self="close" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
          <div v-if="loading" class="glb-loading">
            <a-spin size="large" />
          </div>
          <img
            v-if="currentSrc"
            :key="currentSrc"
            class="glb-img"
            :class="{ 'is-loaded': !loading }"
            :src="currentSrc"
            alt=""
            draggable="false"
            @load="loading = false"
            @error="loading = false"
          />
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
            <img :src="item.thumb || item.src" alt="" loading="lazy" draggable="false" />
          </button>
        </div>
      </div>
    </transition>
  </teleport>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { CloseOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons-vue'

const props = defineProps({
  images: { type: Array, default: () => [] },
  visible: { type: Boolean, default: false },
  index: { type: Number, default: 0 }
})
const emit = defineEmits(['update:visible', 'update:index', 'close'])

const loading = ref(true)
const stripRef = ref(null)

const currentSrc = computed(() => props.images[props.index]?.src || '')

// 切换图片时进入加载态，并预加载相邻原图，翻页即显
watch(() => props.index, () => {
  loading.value = true
  preloadNeighbours()
  scrollStripToActive()
}, { immediate: false })

watch(() => props.visible, (val) => {
  if (val) {
    loading.value = true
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
  if (!item?.src) return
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
const prev = () => go(props.index - 1)
const next = () => go(props.index + 1)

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

.glb-img.is-loaded {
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

.glb-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  pointer-events: none;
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
