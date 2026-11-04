<script setup lang="ts">
import { ref } from 'vue';
import { CheckCircleOutlined, DoubleRightOutlined, LockOutlined, UnlockOutlined } from '@ant-design/icons-vue';

defineOptions({
  name: 'DragVerify'
});

interface Props {
  value?: boolean;
  successText?: string;
  startText?: string;
}

const props = withDefaults(defineProps<Props>(), {
  value: false,
  successText: '验证成功',
  startText: '请按住滑块，拖动到最右边'
});

const emit = defineEmits<{ 'update:value': [value: boolean] }>();

const verifyResult = ref(props.value);
const isTouch = 'ontouchstart' in document.documentElement;
const moveEvent = isTouch ? 'touchmove' : 'mousemove';
const upEvent = isTouch ? 'touchend' : 'mouseup';

function pointerX(ev: MouseEvent | TouchEvent): number {
  if ('clientX' in ev) {
    return ev.clientX;
  }
  return ev.touches[0]?.pageX ?? 0;
}

function onStart(ev: MouseEvent | TouchEvent) {
  let disX = 0;
  const iconWidth = 40;
  const ele = document.querySelector('.drag-verify .block') as HTMLElement | null;
  if (!ele) return;
  const startX = pointerX(ev);
  const parentWidth = ele.offsetWidth;
  const MaxX = parentWidth - iconWidth;
  if (verifyResult.value) return;

  const onMove = (e: MouseEvent | TouchEvent) => {
    const endX = pointerX(e);
    disX = endX - startX;
    if (disX <= 0) disX = 0;
    if (disX >= MaxX - iconWidth) disX = MaxX;
    ele.style.transition = '.1s all';
    ele.style.transform = `translate3d(${disX}px, 0, 0)`;
  };

  const onEnd = () => {
    if (disX !== MaxX) {
      ele.style.transition = '.5s all';
      ele.style.transform = 'translate3d(0, 0, 0)';
    } else {
      verifyResult.value = true;
      emit('update:value', verifyResult.value);
    }
    document.removeEventListener(moveEvent, onMove);
    document.removeEventListener(upEvent, onEnd);
  };

  document.addEventListener(moveEvent, onMove);
  document.addEventListener(upEvent, onEnd);
}
</script>

<template>
  <div class="drag-verify">
    <div class="range" :class="verifyResult ? 'success' : ''">
      <div class="block" @mousedown="onStart" @touchstart.passive="onStart">
        <span>
          <CheckCircleOutlined v-if="verifyResult" />
          <DoubleRightOutlined v-else />
        </span>
      </div>
      <span v-if="verifyResult" class="text">
        <UnlockOutlined />
        {{ props.successText }}
      </span>
      <span v-else class="text">
        <LockOutlined />
        {{ props.startText }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.drag-verify {
  width: 100%;
}

.drag-verify .range {
  background-color: #ececee;
  position: relative;
  border-radius: 4px;
  transition: 1s all;
  user-select: none;
  color: #666;
  overflow: hidden;
  display: flex;
  justify-content: center;
  align-items: center;
  height: 40px;
  border: #d9d9d9 solid 1px;
}

.drag-verify .range.success {
  background-color: rgb(118, 198, 29);
  color: #fff;
}

.drag-verify .range.success .text {
  position: relative;
  z-index: 1;
}

.drag-verify .range.success .block span {
  color: rgb(118, 198, 29);
}

.drag-verify .range .block {
  display: block;
  position: absolute;
  left: calc(-100% + 40px);
  width: 100%;
  height: 100%;
  background: rgb(118, 198, 29);
  overflow: hidden;
  border-radius: 0 4px 4px 0;
}

.drag-verify .range .block span {
  position: absolute;
  right: 0;
  width: 40px;
  height: 100%;
  font-size: 20px;
  color: var(--stb-text-3);
  background-color: var(--stb-surface);
  cursor: pointer;
  display: flex;
  justify-content: center;
  align-items: center;
  border-radius: 0 4px 4px 0;
}
</style>
