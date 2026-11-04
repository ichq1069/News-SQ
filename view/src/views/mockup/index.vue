<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import type { UploadFileInfo } from 'naive-ui';
import axios from '@/stores/axios';
import qs from 'qs';
import { useUserStore } from '@/stores/user';
import { displayImageUrl, resolveImageUrl, thumbWidth } from '@/stores/url';
import {
  DATE_STYLES,
  DEVICES,
  DEVICE_LIST,
  MODES,
  PHOTO_TEMPLATES,
  TIME_STYLES,
  createDefaultConfig,
  designSize,
  getDevice,
  isPhotoDevice,
  mergeConfig,
  render,
  sampleColor
} from '@/utils/mockup/engine';
import type { MockupConfig } from '@/utils/mockup/engine';

defineOptions({ name: 'MockupPage' });

interface TemplateItem {
  id: string;
  name: string;
  createdAt: number;
  config: MockupConfig;
}

interface GalleryImage {
  _id: string;
  url?: string;
  thumb?: string;
  filename?: string;
  [key: string]: any;
}

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();

const config = reactive<MockupConfig>(createDefaultConfig());
const canvasRef = ref<HTMLCanvasElement | null>(null);
const sampledColor = ref('');
const wallpaperImg = ref<HTMLImageElement | null>(null);
const foregroundImg = ref<HTMLImageElement | null>(null);
const templateImg = ref<HTMLImageElement | null>(null);
const wallpaperSource = ref('');
const rendering = ref(false);
const exporting = ref(false);
const batchTotal = ref(0);
const batchDone = ref(0);
const errorMsg = ref('');
const warnings = ref<string[]>([]);

const deviceOptions = computed(() =>
  DEVICE_LIST.map(d => ({ label: d.label, value: d.key }))
);

const currentDevice = computed(() => getDevice(config.device));

/* ---------- 图片加载 ---------- */

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(src));
    img.src = src;
  });
}

/** 跨域原图失败时走同源 display 代理，代理仍失败才报错 */
async function loadImageWithFallback(url: string): Promise<HTMLImageElement> {
  try {
    return await loadImage(url);
  } catch {
    const proxy = displayImageUrl(url);
    if (proxy && proxy !== url) return await loadImage(proxy);
    throw new Error(url);
  }
}

async function ensureTemplateImage() {
  if (!isPhotoDevice(config.device)) {
    templateImg.value = null;
    return;
  }
  const tpl = PHOTO_TEMPLATES[config.device];
  if (!tpl) return;
  try {
    templateImg.value = await loadImage(tpl.image);
  } catch {
    templateImg.value = null;
  }
}

async function setWallpaperUrl(url: string) {
  errorMsg.value = '';
  try {
    wallpaperImg.value = await loadImageWithFallback(url);
    wallpaperSource.value = url;
    await refreshSampledColor();
    scheduleRender();
  } catch (err) {
    errorMsg.value = '壁纸加载失败，可改用本地上传';
    window.$message?.error(errorMsg.value);
  }
}

function handleWallpaperUpload(options: { file: UploadFileInfo }) {
  const raw = options.file.file as File | undefined;
  if (!raw) return false;
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      wallpaperImg.value = await loadImage(String(reader.result));
      wallpaperSource.value = `本地:${raw.name}`;
      await refreshSampledColor();
      scheduleRender();
    } catch (err) {
      window.$message?.error('本地图片解析失败');
    }
  };
  reader.readAsDataURL(raw);
  return false;
}

function handleForegroundUpload(options: { file: UploadFileInfo }) {
  const raw = options.file.file as File | undefined;
  if (!raw) return false;
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      foregroundImg.value = await loadImage(String(reader.result));
      config.lock.foreground = true;
      scheduleRender();
    } catch (err) {
      window.$message?.error('前景图解析失败');
    }
  };
  reader.readAsDataURL(raw);
  return false;
}

async function refreshSampledColor() {
  if (!config.colors.auto || !wallpaperImg.value) {
    sampledColor.value = '';
    return;
  }
  sampledColor.value = sampleColor(wallpaperImg.value) || '';
}

/* ---------- 我的图片选择器 ---------- */

const pickerOpen = ref(false);
const pickerMode = ref<'wallpaper' | 'batch'>('wallpaper');
const pickerImages = ref<GalleryImage[]>([]);
const pickerLoading = ref(false);
const pickerPage = ref(1);
const pickerTotal = ref(0);
const selectedIds = ref<string[]>([]);

const pickerPages = computed(() => Math.max(1, Math.ceil(pickerTotal.value / 24)));

async function fetchPicker(page = 1) {
  pickerPage.value = page;
  pickerLoading.value = true;
  try {
    const { data } = await axios.post(
      '/api/auth/my',
      qs.stringify({ page, limit: 24 })
    );
    pickerImages.value = data.images || [];
    pickerTotal.value = data.total || 0;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取图片失败');
  } finally {
    pickerLoading.value = false;
  }
}

function openPicker(mode: 'wallpaper' | 'batch') {
  if (!userStore.token) {
    window.$message?.warning('请先登录后再从图库选择');
    router.push('/login');
    return;
  }
  pickerMode.value = mode;
  selectedIds.value = [];
  pickerOpen.value = true;
  fetchPicker(1);
}

function thumbOf(item: GalleryImage) {
  return displayImageUrl(
    userStore.config?.site?.url,
    item.thumb || item.url,
    thumbWidth('select')
  );
}

async function chooseWallpaper(item: GalleryImage) {
  const full = resolveImageUrl(userStore.config?.site?.url, item.url);
  pickerOpen.value = false;
  await setWallpaperUrl(full);
}

function toggleSelect(id: string) {
  const i = selectedIds.value.indexOf(id);
  if (i >= 0) selectedIds.value.splice(i, 1);
  else selectedIds.value.push(id);
}

/* ---------- 渲染 ---------- */

let renderPending = false;
function scheduleRender() {
  if (renderPending) return;
  renderPending = true;
  requestAnimationFrame(() => {
    renderPending = false;
    drawPreview();
  });
}

function drawPreview(target?: HTMLCanvasElement, scale = 1) {
  const canvas = target || canvasRef.value;
  if (!canvas) return;
  const size = designSize(config.device);
  const dpr = target ? scale : Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(size.w * dpr);
  canvas.height = Math.round(size.h * dpr);
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  rendering.value = true;
  try {
    render(
      ctx,
      config,
      { wallpaper: wallpaperImg.value, foreground: foregroundImg.value, template: templateImg.value },
      { w: canvas.width, h: canvas.height },
      undefined,
      sampledColor.value || undefined
    );
  } finally {
    rendering.value = false;
  }
}

watch(
  () => [config.device, config.mode],
  async () => {
    if (isPhotoDevice(config.device)) await ensureTemplateImage();
    nextTick(scheduleRender);
  }
);

watch(
  () => JSON.stringify(config),
  () => scheduleRender()
);

watch(
  () => config.colors.auto,
  async () => {
    await refreshSampledColor();
    scheduleRender();
  }
);

/* ---------- 导出 ---------- */

function exportName(index?: number) {
  const base =
    config.export.name.trim() ||
    `mockup-${config.device}-${Date.now().toString(36)}`;
  if (index === undefined) return base;
  return `${base}-${String(index).padStart(2, '0')}`;
}

function downloadCanvas(canvas: HTMLCanvasElement, name: string): Promise<void> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(blob => {
      if (!blob) {
        reject(new Error('toBlob failed'));
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${name}.png`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      resolve();
    }, 'image/png');
  });
}

async function exportCurrent() {
  if (exporting.value) return;
  exporting.value = true;
  try {
    const size = designSize(config.device);
    const scale = Number(config.export.scale) || 1;
    const canvas = document.createElement('canvas');
    drawPreview(canvas, scale);
    await downloadCanvas(canvas, exportName());
    window.$message?.success('已导出 PNG');
  } catch (err) {
    window.$message?.error('导出失败：图片跨域限制，请改用本地上传');
  } finally {
    exporting.value = false;
  }
}

async function exportBatch() {
  const items = pickerImages.value.filter(i => selectedIds.value.includes(i._id));
  if (!items.length) {
    window.$message?.warning('请先勾选图片');
    return;
  }
  pickerOpen.value = false;
  exporting.value = true;
  batchTotal.value = items.length;
  batchDone.value = 0;
  const failed: number[] = [];
  const scale = Number(config.export.scale) || 1;
  const size = designSize(config.device);
  const canvas = document.createElement('canvas');
  const savedWallpaper = wallpaperImg.value;
  try {
    for (let i = 0; i < items.length; i += 1) {
      try {
        const full = resolveImageUrl(userStore.config?.site?.url, items[i].url);
        wallpaperImg.value = await loadImageWithFallback(full);
        canvas.width = Math.round(size.w * scale);
        canvas.height = Math.round(size.h * scale);
        const ctx = canvas.getContext('2d');
        if (!ctx) throw new Error('no ctx');
        render(
          ctx,
          config,
          { wallpaper: wallpaperImg.value, foreground: foregroundImg.value, template: templateImg.value },
          { w: canvas.width, h: canvas.height },
          undefined,
          sampledColor.value || undefined
        );
        await downloadCanvas(canvas, exportName(i + 1));
      } catch (err) {
        failed.push(i + 1);
      }
      batchDone.value = i + 1;
      await new Promise(r => setTimeout(r, 250));
    }
    if (failed.length) {
      warnings.value = [`批量导出失败第 ${failed.join('、')} 张`];
      window.$message?.warning(warnings.value[0]);
    } else {
      window.$message?.success(`批量导出完成，共 ${items.length} 张`);
    }
  } finally {
    wallpaperImg.value = savedWallpaper;
    exporting.value = false;
    scheduleRender();
  }
}

/* ---------- 模板 ---------- */

const TEMPLATES_KEY = 'stb.mockup.templates';
const templates = ref<TemplateItem[]>([]);
const templateName = ref('');
const storageBroken = ref(false);

function loadTemplates() {
  try {
    const raw = localStorage.getItem(TEMPLATES_KEY);
    templates.value = raw ? JSON.parse(raw) : [];
  } catch (err) {
    storageBroken.value = true;
    templates.value = [];
  }
}

function persistTemplates() {
  try {
    localStorage.setItem(TEMPLATES_KEY, JSON.stringify(templates.value));
    storageBroken.value = false;
  } catch (err) {
    storageBroken.value = true;
    window.$message?.warning('本地存储不可用，模板仅保留在当前会话');
  }
}

function saveTemplate() {
  const name = templateName.value.trim();
  if (!name) {
    window.$message?.warning('请输入模板名称');
    return;
  }
  const existing = templates.value.find(t => t.name === name);
  const snapshot: TemplateItem = {
    id: existing ? existing.id : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
    name,
    createdAt: Date.now(),
    config: mergeConfig(JSON.parse(JSON.stringify(config)))
  };
  if (existing) {
    templates.value = templates.value.map(t => (t.id === existing.id ? snapshot : t));
  } else {
    templates.value.unshift(snapshot);
  }
  templateName.value = '';
  persistTemplates();
  window.$message?.success(existing ? '模板已覆盖' : '模板已保存');
}

function applyTemplate(t: TemplateItem) {
  Object.assign(config, mergeConfig(t.config));
  refreshSampledColor().then(scheduleRender);
  window.$message?.success(`已应用模板「${t.name}」`);
}

function removeTemplate(id: string) {
  templates.value = templates.value.filter(t => t.id !== id);
  persistTemplates();
}

function exportTemplates() {
  const blob = new Blob([JSON.stringify(templates.value, null, 2)], {
    type: 'application/json'
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'mockup-templates.json';
  document.body.appendChild(a);
  a.click();
  document.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function importTemplates(options: { file: UploadFileInfo }) {
  const raw = options.file.file as File | undefined;
  if (!raw) return false;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result));
      if (!Array.isArray(parsed)) throw new Error('not array');
      const valid = parsed.filter(
        (t: any) =>
          t &&
          typeof t.name === 'string' &&
          t.config &&
          (DEVICES[t.config.device] || PHOTO_TEMPLATES[t.config.device]) &&
          MODES.some(m => m.key === t.config.mode)
      );
      if (!valid.length) throw new Error('empty');
      const merged = [...valid, ...templates.value];
      const seen = new Set<string>();
      templates.value = merged.filter(t => {
        const id = t.id || t.name;
        if (seen.has(id)) return false;
        seen.add(id);
        return true;
      });
      persistTemplates();
      window.$message?.success(`已导入 ${valid.length} 个模板`);
    } catch (err) {
      window.$message?.error('模板文件结构非法，导入被拒绝');
    }
  };
  reader.readAsText(raw);
  return false;
}

/* ---------- 小组件 ---------- */

function addWidget() {
  if (config.lock.widgets.length >= 5) return;
  config.lock.widgets.push({ text: '新小组件' });
}

function removeWidget(index: number) {
  config.lock.widgets.splice(index, 1);
}

/* ---------- 生命周期 ---------- */

onMounted(async () => {
  loadTemplates();
  const q = route.query.wallpaper;
  if (typeof q === 'string' && q) await setWallpaperUrl(q);
  await nextTick();
  drawPreview();
});

onBeforeUnmount(() => {
  document.body.style.overflow = '';
});
</script>

<template>
  <div class="mockup-page">
    <div class="mk-layout">
      <!-- 左栏：设备 / 模式 / 模板 -->
      <aside class="mk-side">
        <section class="mk-block">
          <h3 class="mk-title">设备</h3>
          <div class="mk-device-grid">
            <button
              v-for="d in deviceOptions"
              :key="d.value"
              type="button"
              class="mk-chip"
              :class="{ active: config.device === d.value }"
              @click="config.device = d.value"
            >
              {{ d.label }}
            </button>
          </div>
        </section>

        <section class="mk-block">
          <h3 class="mk-title">模式</h3>
          <div class="mk-device-grid">
            <button
              v-for="m in MODES"
              :key="m.key"
              type="button"
              class="mk-chip"
              :class="{ active: config.mode === m.key }"
              @click="config.mode = m.key"
            >
              {{ m.label }}
            </button>
          </div>
        </section>

        <section class="mk-block mk-templates">
          <h3 class="mk-title">模板</h3>
          <div class="mk-template-save">
            <NInput
              v-model:value="templateName"
              size="small"
              placeholder="模板名称"
              maxlength="30"
              @keyup.enter="saveTemplate"
            />
            <NButton size="small" type="primary" @click="saveTemplate">保存</NButton>
          </div>
          <div class="mk-template-actions">
            <NButton size="tiny" quaternary @click="exportTemplates">导出 JSON</NButton>
            <NUpload
              :show-file-list="false"
              accept=".json"
              @before-upload="importTemplates"
            >
              <NButton size="tiny" quaternary>导入模板</NButton>
            </NUpload>
          </div>
          <NEmpty
            v-if="!templates.length"
            description="还没有模板"
            size="small"
          />
          <div v-else class="mk-template-list">
            <div v-for="t in templates" :key="t.id" class="mk-template-item">
              <span class="mk-template-name" @click="applyTemplate(t)">{{ t.name }}</span>
              <NButton size="tiny" quaternary @click="applyTemplate(t)">应用</NButton>
              <NPopconfirm @positive-click="removeTemplate(t.id)">
                <template #trigger>
                  <NButton size="tiny" quaternary type="error">删除</NButton>
                </template>
                删除模板「{{ t.name }}」？
              </NPopconfirm>
            </div>
          </div>
        </section>
      </aside>

      <!-- 中栏：预览 + 导出 -->
      <main class="mk-stage">
        <div class="mk-canvas-wrap">
          <canvas ref="canvasRef" class="mk-canvas" />
        </div>
        <div class="mk-export-bar">
          <div class="mk-export-field">
            <label>倍率</label>
            <NSelect
              v-model:value="config.export.scale"
              size="small"
              class="mk-scale-select"
              :options="[
                { label: '1x', value: 1 },
                { label: '2x', value: 2 }
              ]"
            />
          </div>
          <div class="mk-export-field mk-grow">
            <label>文件名</label>
            <NInput
              v-model:value="config.export.name"
              size="small"
              placeholder="留空则自动命名"
            />
          </div>
          <NButton size="small" type="primary" :loading="exporting" @click="exportCurrent">
            导出 PNG
          </NButton>
          <NButton size="small" :disabled="exporting" @click="openPicker('batch')">
            批量导出
          </NButton>
        </div>
        <div v-if="exporting && batchTotal" class="mk-batch-progress">
          批量导出中 {{ batchDone }} / {{ batchTotal }}
        </div>
        <div v-if="errorMsg" class="mk-error">{{ errorMsg }}</div>
        <div v-for="(w, i) in warnings" :key="i" class="mk-warn">{{ w }}</div>
        <div class="mk-hint">
          当前机型：{{ currentDevice.label }}（{{ designSize(config.device).w }}×{{
            designSize(config.device).h
          }}px @1x）
        </div>
      </main>

      <!-- 右栏：参数 -->
      <aside class="mk-panel">
        <NTabs size="small" type="line" animated>
          <NTabPane name="wallpaper" tab="壁纸">
            <div class="mk-field">
              <NButton size="small" block @click="openPicker('wallpaper')">从图库选择</NButton>
            </div>
            <div class="mk-field">
              <NUpload :show-file-list="false" accept="image/*" @before-upload="handleWallpaperUpload">
                <NButton size="small" block>本地上传壁纸</NButton>
              </NUpload>
            </div>
            <div class="mk-field">
              <label>适配方式</label>
              <NRadioGroup v-model:value="config.wallpaper.fit" size="small">
                <NRadioButton value="cover" label="铺满裁切" />
                <NRadioButton value="contain" label="完整显示" />
              </NRadioGroup>
            </div>
            <div class="mk-field">
              <label>缩放 {{ config.wallpaper.scale.toFixed(2) }}</label>
              <NSlider
                v-model:value="config.wallpaper.scale"
                :min="0.5"
                :max="3"
                :step="0.01"
              />
            </div>
            <div class="mk-field">
              <label>水平偏移 {{ config.wallpaper.offsetX.toFixed(2) }}</label>
              <NSlider
                v-model:value="config.wallpaper.offsetX"
                :min="-0.5"
                :max="0.5"
                :step="0.01"
              />
            </div>
            <div class="mk-field">
              <label>垂直偏移 {{ config.wallpaper.offsetY.toFixed(2) }}</label>
              <NSlider
                v-model:value="config.wallpaper.offsetY"
                :min="-0.5"
                :max="0.5"
                :step="0.01"
              />
            </div>
          </NTabPane>

          <NTabPane name="lock" tab="锁屏">
            <div class="mk-field">
              <div class="mk-row">
                <label>显示日期</label>
                <NSwitch v-model:value="config.lock.showDate" />
              </div>
            </div>
            <div class="mk-field">
              <label>日期格式</label>
              <NSelect v-model:value="config.lock.dateStyle" size="small" :options="DATE_STYLES.map(d => ({ label: d.label, value: d.key }))" />
            </div>
            <div class="mk-field">
              <label>自定义日期（留空自动）</label>
              <NInput v-model:value="config.lock.dateText" size="small" placeholder="如：10月1日 星期四" />
            </div>
            <div class="mk-field">
              <label>自定义时间（留空取当前时间）</label>
              <NInput v-model:value="config.lock.time.text" size="small" placeholder="如：08:08" />
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>时间加粗</label>
                <NSwitch v-model:value="config.lock.time.bold" />
              </div>
              <div class="mk-row">
                <label>时间补零</label>
                <NSwitch v-model:value="config.lock.time.padZero" />
              </div>
            </div>
            <div class="mk-field">
              <label>时间字体</label>
              <NSelect v-model:value="config.lock.time.style" size="small" :options="TIME_STYLES.map(t => ({ label: t.label, value: t.key }))" />
            </div>
            <div class="mk-field">
              <label>时间大小 {{ config.lock.time.size.toFixed(2) }}</label>
              <NSlider v-model:value="config.lock.time.size" :min="0.6" :max="1.6" :step="0.05" />
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>小组件（{{ config.lock.widgets.length }}/5）</label>
                <NButton size="tiny" :disabled="config.lock.widgets.length >= 5" @click="addWidget">添加</NButton>
              </div>
              <div
                v-for="(w, i) in config.lock.widgets"
                :key="i"
                class="mk-widget-row"
              >
                <NInput
                  v-model:value="w.text"
                  size="small"
                  placeholder="小组件文案"
                  maxlength="20"
                />
                <NButton size="tiny" quaternary type="error" @click="removeWidget(i)">删</NButton>
              </div>
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>消息通知</label>
                <NSwitch v-model:value="config.lock.notify.enabled" />
              </div>
              <template v-if="config.lock.notify.enabled">
                <NInput v-model:value="config.lock.notify.app" size="small" class="mk-gap" placeholder="应用名" maxlength="12" />
                <NInput v-model:value="config.lock.notify.title" size="small" class="mk-gap" placeholder="标题" maxlength="20" />
                <NInput v-model:value="config.lock.notify.body" size="small" class="mk-gap" placeholder="内容" maxlength="30" />
              </template>
            </div>
            <div class="mk-field">
              <label>运营商</label>
              <NInput v-model:value="config.lock.carrier" size="small" maxlength="12" />
            </div>
            <div class="mk-field">
              <label>设备名</label>
              <NInput v-model:value="config.lock.deviceName" size="small" maxlength="16" />
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>景深前景</label>
                <NSwitch
                  :value="config.lock.foreground"
                  @update:value="(v: boolean) => { config.lock.foreground = v; scheduleRender(); }"
                />
              </div>
              <NUpload
                :show-file-list="false"
                accept="image/*"
                class="mk-gap"
                @before-upload="handleForegroundUpload"
              >
                <NButton size="small" block :disabled="!config.lock.foreground">上传前景图（PNG 抠图）</NButton>
              </NUpload>
            </div>
          </NTabPane>

          <NTabPane name="background" tab="背景">
            <div class="mk-field">
              <div class="mk-row">
                <label>背景模糊</label>
                <NSwitch v-model:value="config.background.blur" />
              </div>
            </div>
            <div class="mk-field">
              <label>模糊度 {{ config.background.blurRadius }}</label>
              <NSlider v-model:value="config.background.blurRadius" :min="8" :max="120" :step="4" :disabled="!config.background.blur" />
            </div>
            <div class="mk-field">
              <label>底色</label>
              <NColorPicker v-model:value="config.background.color" :show-alpha="false" :modes="['hex']" size="small" />
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>蒙层</label>
                <NSwitch v-model:value="config.background.overlay.enabled" />
              </div>
            </div>
            <div class="mk-field">
              <label>蒙层颜色</label>
              <NColorPicker v-model:value="config.background.overlay.color" :show-alpha="false" :modes="['hex']" size="small" :disabled="!config.background.overlay.enabled" />
            </div>
            <div class="mk-field">
              <label>蒙层不透明度 {{ config.background.overlay.opacity.toFixed(2) }}</label>
              <NSlider
                v-model:value="config.background.overlay.opacity"
                :min="0"
                :max="1"
                :step="0.05"
                :disabled="!config.background.overlay.enabled"
              />
            </div>
            <NDivider dashed>文字颜色</NDivider>
            <div class="mk-field">
              <div class="mk-row">
                <label>自动取色</label>
                <NSwitch v-model:value="config.colors.auto" />
              </div>
              <div v-if="config.colors.auto" class="mk-sampled">
                取色结果：{{ sampledColor || '暂无（请先上传壁纸）' }}
              </div>
            </div>
            <div class="mk-field">
              <label>系统色</label>
              <NColorPicker v-model:value="config.colors.system" :show-alpha="false" :modes="['hex']" size="small" :disabled="config.colors.auto" />
            </div>
            <div class="mk-field">
              <div class="mk-row">
                <label>个性化颜色</label>
                <NSwitch
                  :value="config.colors.customSet"
                  @update:value="(v: boolean) => { config.colors.customSet = v; config.colors.auto = false; scheduleRender(); }"
                />
              </div>
              <NColorPicker
                v-model:value="config.colors.custom"
                :show-alpha="false"
                :modes="['hex']"
                size="small"
                class="mk-gap"
                :disabled="!config.colors.customSet || config.colors.auto"
              />
            </div>
            <NDivider dashed>壁纸来源</NDivider>
            <div class="mk-source">{{ wallpaperSource || '尚未选择壁纸（可从 ?wallpaper= 带入）' }}</div>
          </NTabPane>
        </NTabs>
      </aside>
    </div>

    <!-- 图库选择器 -->
    <NModal
      v-model:show="pickerOpen"
      class="mk-picker"
      preset="card"
      :title="pickerMode === 'batch' ? '选择要批量导出的图片' : '选择壁纸'"
      style="width: min(860px, 94vw)"
    >
      <NSpin :show="pickerLoading">
        <div class="mk-picker-grid">
          <div
            v-for="item in pickerImages"
            :key="item._id"
            class="mk-picker-item"
            :class="{ selected: selectedIds.includes(item._id) }"
            @click="pickerMode === 'batch' ? toggleSelect(item._id) : chooseWallpaper(item)"
          >
            <img v-img-fade :src="thumbOf(item)" :alt="item.filename || ''" loading="lazy" />
            <span v-if="pickerMode === 'batch'" class="mk-picker-check">
              {{ selectedIds.includes(item._id) ? '✓' : '' }}
            </span>
          </div>
        </div>
        <NEmpty v-if="!pickerImages.length && !pickerLoading" description="还没有图片" />
        <div class="mk-picker-footer">
          <NPagination
            v-if="pickerPages > 1"
            :page-count="pickerPages"
            :page="pickerPage"
            size="small"
            @update:page="fetchPicker"
          />
          <div class="mk-picker-actions">
            <span v-if="pickerMode === 'batch'" class="mk-picker-count">
              已选 {{ selectedIds.length }} 张
            </span>
            <NButton
              v-if="pickerMode === 'batch'"
              size="small"
              type="primary"
              :disabled="!selectedIds.length || exporting"
              @click="exportBatch"
            >
              开始批量导出
            </NButton>
          </div>
        </div>
      </NSpin>
    </NModal>
  </div>
</template>

<style lang="scss" scoped>
.mockup-page {
  padding: 16px;
}

.mk-layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr) 300px;
  gap: 16px;
  align-items: start;
}

.mk-side,
.mk-panel {
  background: var(--card-color, #fff);
  border: 1px solid var(--line-color, rgba(15, 23, 42, 0.08));
  border-radius: 12px;
  padding: 14px;
}

.mk-block + .mk-block {
  margin-top: 18px;
}

.mk-title {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 600;
}

.mk-device-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.mk-chip {
  padding: 5px 10px;
  font-size: 12px;
  color: var(--text-color-1, #334155);
  background: var(--body-color, #f8fafc);
  border: 1px solid var(--line-color, rgba(15, 23, 42, 0.1));
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.15s ease;

  &:hover {
    border-color: rgb(var(--primary-color, 22 113 255));
  }

  &.active {
    color: #fff;
    background: rgb(var(--primary-color, 22 113 255));
    border-color: rgb(var(--primary-color, 22 113 255));
  }
}

.mk-template-save {
  display: flex;
  gap: 6px;
  margin-bottom: 6px;
}

.mk-template-actions {
  display: flex;
  gap: 4px;
  margin-bottom: 6px;
}

.mk-template-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 240px;
  overflow: auto;
}

.mk-template-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 6px;
  border-radius: 8px;
  background: var(--body-color, #f8fafc);

  &:hover {
    background: var(--hover-color, #eef2ff);
  }
}

.mk-template-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.mk-stage {
  min-width: 0;
  padding: 14px;
  background: var(--card-color, #fff);
  border: 1px solid var(--line-color, rgba(15, 23, 42, 0.08));
  border-radius: 12px;
}

.mk-canvas-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 460px;
  padding: 12px;
  overflow: hidden;
  background:
    radial-gradient(600px 300px at 20% 0%, rgba(79, 140, 255, 0.08), transparent 60%),
    var(--body-color, #f1f5f9);
  border-radius: 10px;
}

.mk-canvas {
  max-width: 100%;
  max-height: 66vh;
  object-fit: contain;
  border-radius: 6px;
  box-shadow: 0 18px 48px -24px rgba(15, 23, 42, 0.55);
}

.mk-export-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  flex-wrap: wrap;
}

.mk-export-field {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;

  &.mk-grow {
    flex: 1;
    min-width: 180px;
  }

  label {
    flex: none;
    color: var(--text-color-2, #64748b);
  }
}

.mk-scale-select {
  width: 84px;
}

.mk-batch-progress {
  margin-top: 8px;
  font-size: 13px;
  color: rgb(var(--primary-color, 22 113 255));
}

.mk-error {
  margin-top: 8px;
  font-size: 13px;
  color: #ef4444;
}

.mk-warn {
  margin-top: 6px;
  font-size: 13px;
  color: #d97706;
}

.mk-hint {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-color-3, #94a3b8);
}

.mk-field {
  margin-bottom: 12px;

  > label {
    display: block;
    margin-bottom: 4px;
    font-size: 13px;
    color: var(--text-color-2, #64748b);
  }
}

.mk-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
  font-size: 13px;
}

.mk-widget-row {
  display: flex;
  gap: 6px;
  margin-top: 6px;
}

.mk-gap {
  margin-top: 6px;
}

.mk-sampled {
  font-size: 12px;
  color: var(--text-color-3, #94a3b8);
}

.mk-source {
  font-size: 12px;
  color: var(--text-color-3, #94a3b8);
  word-break: break-all;
}

:global(.mk-picker) {
  max-height: 84vh;
  overflow: auto;
}

.mk-picker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 8px;
}

.mk-picker-item {
  position: relative;
  overflow: hidden;
  aspect-ratio: 1;
  border: 2px solid transparent;
  border-radius: 8px;
  cursor: pointer;
  background: var(--body-color, #f1f5f9);

  &.selected {
    border-color: rgb(var(--primary-color, 22 113 255));
  }

  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
}

.mk-picker-check {
  position: absolute;
  top: 4px;
  right: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  font-size: 13px;
  color: #fff;
  background: rgb(var(--primary-color, 22 113 255));
  border-radius: 50%;
}

.mk-picker-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
  flex-wrap: wrap;
}

.mk-picker-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.mk-picker-count {
  font-size: 13px;
  color: var(--text-color-2, #64748b);
}

@media (max-width: 1100px) {
  .mk-layout {
    grid-template-columns: 1fr;
  }
}
</style>
