/**
 * Wallpaper mockup render engine.
 *
 * Pure canvas drawing: takes a config + loaded images and paints one frame.
 * Shared by the web page (ESM) and ported to the mini program (CommonJS copy),
 * so keep it free of DOM/browser-only globals except through `deps`.
 */

const MODES = [
  { key: 'lock', label: '锁屏' },
  { key: 'home', label: '桌面' },
  { key: 'chat', label: '聊天' },
  { key: 'redpacket', label: '红包' },
  { key: 'bare', label: '仅样机' }
];

const TIME_STYLES = [
  { key: 'regular', label: '常规' },
  { key: 'broken', label: '断线' },
  { key: 'multiline', label: '多线' },
  { key: 'rainbow', label: '彩虹' },
  { key: 'glass', label: '玻璃质感' }
];

const DATE_STYLES = [
  { key: 'cn', label: '国历' },
  { key: 'lunar', label: '农历' },
  { key: 'en', label: '英文' }
];

const PHONE_BUTTONS = [
  { side: 'left', from: 0.19, h: 0.03 },
  { side: 'left', from: 0.25, h: 0.05 },
  { side: 'left', from: 0.315, h: 0.05 },
  { side: 'right', from: 0.26, h: 0.075 }
];

/** Device frames drawn in logical design units; screen w/h + bezel define the body. */
const DEVICES = {
  iphone: {
    key: 'iphone', label: 'iPhone', kind: 'phone',
    w: 393, h: 852, bezel: 12, screenRadius: 52, bodyRadius: 64,
    notch: 'island', islandW: 0.31, buttons: PHONE_BUTTONS
  },
  duo: {
    key: 'duo', label: 'iPhone Duo 展开竖屏', kind: 'phone',
    w: 940, h: 1180, bezel: 14, screenRadius: 34, bodyRadius: 46,
    notch: 'punch', crease: true, buttons: PHONE_BUTTONS
  },
  ipad: {
    key: 'ipad', label: 'iPad 横向', kind: 'tablet',
    w: 1180, h: 820, bezel: 22, screenRadius: 22, bodyRadius: 34,
    notch: 'camera'
  },
  ipadPortrait: {
    key: 'ipadPortrait', label: 'iPad 竖向', kind: 'tablet',
    w: 820, h: 1180, bezel: 22, screenRadius: 22, bodyRadius: 34,
    notch: 'camera'
  },
  mac: {
    key: 'mac', label: 'MacBook Pro 16', kind: 'laptop',
    w: 1512, h: 982, bezel: 16, screenRadius: 18, bodyRadius: 26,
    notch: 'camera', baseH: 0.055, baseWiden: 0.045, baseNotch: true
  },
  display: {
    key: 'display', label: 'Pro Display XDR', kind: 'display',
    w: 1600, h: 900, bezel: 14, screenRadius: 6, bodyRadius: 12,
    notch: 'camera', stand: true
  },
  watch: {
    key: 'watch', label: 'Apple Watch', kind: 'watch',
    w: 184, h: 224, bezel: 14, screenRadius: 46, bodyRadius: 58,
    notch: 'none', band: true, buttons: [{ side: 'right', from: 0.3, h: 0.09 }]
  },
  avatar: {
    key: 'avatar', label: '头像', kind: 'avatar',
    w: 512, h: 512, bezel: 22, screenRadius: 256, bodyRadius: 256,
    notch: 'none'
  }
};

/**
 * Real-photo mockup templates: the device body is a photo, the screen area is a
 * quad (4 corners in template-image pixel space, order: tl, tr, br, bl).
 * Caller must load `template.image` into assets.template before render.
 */
const PHOTO_TEMPLATES = {
  hand: {
    key: 'hand', label: '手持实拍', kind: 'photo',
    image: '/subpackages/mockup/assets/hand.jpg',
    w: 900, h: 1200,
    quad: [[247, 62], [659, 62], [659, 934], [247, 934]],
    screenW: 412, screenH: 872, screenRadius: 36
  },
  desk: {
    key: 'desk', label: '桌面斜置', kind: 'photo',
    image: '/subpackages/mockup/assets/desk.jpg',
    w: 900, h: 1200,
    quad: [[365, 296], [715, 361], [581, 1113], [230, 1043]],
    screenW: 357, screenH: 761, screenRadius: 28
  },
  float: {
    key: 'float', label: '悬浮正面', kind: 'photo',
    image: '/subpackages/mockup/assets/float.jpg',
    w: 900, h: 1200,
    quad: [[227, 117], [672, 117], [672, 1083], [227, 1083]],
    screenW: 445, screenH: 966, screenRadius: 38
  }
};

const PHOTO_DEVICE_LIST = Object.values(PHOTO_TEMPLATES);

// 实拍模板暂时下线：贴图在真机上仍未对齐，先在设备列表隐藏，渲染代码保留
const DEVICE_LIST = Object.values(DEVICES);

function isPhotoDevice(key) {
  return Boolean(PHOTO_TEMPLATES[key]);
}

function getDevice(key) {
  return DEVICES[key] || PHOTO_TEMPLATES[key] || DEVICES.iphone;
}

const DEFAULT_CONFIG = {
  device: 'iphone',
  mode: 'lock',
  wallpaper: { fit: 'contain', scale: 1, offsetX: 0, offsetY: 0 },
  background: {
    blur: true,
    blurRadius: 48,
    color: '#0d0f14',
    overlay: { enabled: false, color: '#000000', opacity: 0.35 }
  },
  colors: { auto: false, system: '#ffffff', custom: '#ffffff', customSet: false },
  lock: {
    showDate: true,
    dateStyle: 'cn',
    dateText: '',
    time: { text: '', bold: true, padZero: true, style: 'regular', size: 1 },
    widgets: [{ text: '今天也要加油' }],
    notify: { enabled: false, app: '微信', title: '新消息', body: '在吗' },
    carrier: '中国移动',
    deviceName: 'iPhone',
    foreground: false
  },
  export: { scale: 1, name: '', withQr: true },
  v: 2
};

const FONT = '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif';

function createDefaultConfig() {
  return JSON.parse(JSON.stringify(DEFAULT_CONFIG));
}

/** Deep-merge a stored config over defaults so old templates keep working. */
function mergeConfig(stored) {
  const base = createDefaultConfig();
  if (!stored || typeof stored !== 'object') return base;
  const merged = { ...base, ...stored };
  if (isPhotoDevice(merged.device)) merged.device = base.device;
  merged.wallpaper = { ...base.wallpaper, ...(stored.wallpaper || {}) };
  // v2: 默认改为「整张」显示，避免照片被铺满裁切；用户手动改过后不再覆盖。
  if (Number(stored.v || 0) < 2) merged.wallpaper.fit = 'contain';
  merged.background = { ...base.background, ...(stored.background || {}) };
  merged.background.overlay = {
    ...base.background.overlay,
    ...((stored.background && stored.background.overlay) || {})
  };
  merged.colors = { ...base.colors, ...(stored.colors || {}) };
  merged.lock = { ...base.lock, ...(stored.lock || {}) };
  merged.lock.time = { ...base.lock.time, ...((stored.lock && stored.lock.time) || {}) };
  merged.lock.notify = { ...base.lock.notify, ...((stored.lock && stored.lock.notify) || {}) };
  merged.export = { ...base.export, ...(stored.export || {}) };
  if (!Array.isArray(merged.lock.widgets)) merged.lock.widgets = base.lock.widgets;
  return merged;
}

function defaultOffscreen(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
}

function resolveDeps(deps) {
  return { createOffscreen: (deps && deps.createOffscreen) || defaultOffscreen };
}

/** Design-space size of one device's canvas including margin (used to size the canvas). */
function designSize(deviceKey) {
  if (isPhotoDevice(deviceKey)) {
    const tpl = PHOTO_TEMPLATES[deviceKey];
    return { w: tpl.w, h: tpl.h };
  }
  const dev = DEVICES[deviceKey] || DEVICES.iphone;
  const bw = dev.w + dev.bezel * 2;
  const bh = dev.h + dev.bezel * 2;
  const baseH = dev.baseH ? bh * dev.baseH : dev.stand ? bh * 0.16 : 0;
  const margin = Math.max(bw, bh + baseH) * 0.06;
  // watch straps extend past the body and must stay inside the canvas
  const bandPad = dev.band ? bh * 0.58 : 0;
  return {
    w: Math.round(bw + margin * 2),
    h: Math.round(bh + baseH + margin * 2 + bandPad * 2)
  };
}

function computeGeometry(dev, size) {
  const bw = dev.w + dev.bezel * 2;
  const bh = dev.h + dev.bezel * 2;
  const baseH = dev.baseH ? bh * dev.baseH : dev.stand ? bh * 0.16 : 0;
  const margin = Math.max(bw, bh + baseH) * 0.06;
  const bandPad = dev.band ? bh * 0.58 : 0;
  const designW = bw + margin * 2;
  const designH = bh + baseH + margin * 2 + bandPad * 2;
  const scale = Math.min(size.w / designW, size.h / designH);
  return {
    scale,
    ox: (size.w - designW * scale) / 2,
    oy: (size.h - designH * scale) / 2,
    margin,
    bw,
    bh,
    baseH,
    bx: margin,
    by: margin + bandPad,
    sx: margin + dev.bezel,
    sy: margin + bandPad + dev.bezel,
    sw: dev.w,
    sh: dev.h,
    screenRadius: dev.screenRadius
  };
}

function roundRectPath(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

/** Draw an image fitted into a rect: cover/contain + scale + fractional offset. */
function drawFitted(ctx, img, x, y, w, h, opts = {}) {
  if (!img || !img.width || !img.height) return;
  const fit = opts.fit || 'cover';
  const iw = img.width;
  const ih = img.height;
  let k = fit === 'contain' ? Math.min(w / iw, h / ih) : Math.max(w / iw, h / ih);
  k *= opts.scale || 1;
  const dw = iw * k;
  const dh = ih * k;
  const dx = x + (w - dw) / 2 + (opts.offsetX || 0) * w;
  const dy = y + (h - dh) / 2 + (opts.offsetY || 0) * h;
  ctx.drawImage(img, dx, dy, dw, dh);
}

/** 背景虚化工作画布短边 = 目标短边 / 该系数；系数越大越省性能、虚化越强 */
const BLUR_WORK_DIVISOR = 5;
const BLUR_MIN_WORK = 48;
const BLUR_MAX_WORK = 200;
/** box 模糊迭代次数：3 次已非常接近高斯，继续增加收益递减 */
const BLUR_PASSES = 3;
/** 模糊结果缓存，避免拖动滑块时重复计算（每张图最多缓存 4 种尺寸/半径组合） */
const BLUR_CACHE = new WeakMap();
const BLUR_CACHE_MAX = 4;

function blurCacheGet(img, key) {
  try {
    const bucket = BLUR_CACHE.get(img);
    return (bucket && bucket.get(key)) || null;
  } catch (e) {
    return null;
  }
}

function blurCacheSet(img, key, canvas) {
  try {
    let bucket = BLUR_CACHE.get(img);
    if (!bucket) {
      bucket = new Map();
      BLUR_CACHE.set(img, bucket);
    }
    if (!bucket.has(key) && bucket.size >= BLUR_CACHE_MAX) {
      bucket.delete(bucket.keys().next().value);
    }
    bucket.set(key, canvas);
  } catch (e) { /* noop */ }
}

/**
 * 可分离 box 模糊（RGBA 原地多通道），横向 + 纵向各一次算一轮。
 * 多轮叠加后接近高斯模糊，且每轮是 O(像素数)，不会出现采样网格或马赛克。
 * @returns 结果缓冲区（可能是传入的 src，也可能是内部缓冲）
 */
function boxBlurRGBA(src, width, height, radius, passes) {
  if (!src || radius < 1 || width < 2 || height < 2) return src;
  const r = Math.min(radius, Math.max(1, Math.floor((Math.min(width, height) - 1) / 2)));
  const len = width * height * 4;
  const rowStride = width * 4;
  const win = r * 2 + 1;
  let cur = src;
  let next = new Uint8ClampedArray(len);
  for (let pass = 0; pass < passes; pass += 1) {
    // 横向：滑动窗口累加，边缘按复制延伸处理
    for (let yy = 0; yy < height; yy += 1) {
      const row = yy * rowStride;
      let s0 = 0, s1 = 0, s2 = 0, s3 = 0;
      for (let k = -r; k <= r; k += 1) {
        const xx = k < 0 ? 0 : (k >= width ? width - 1 : k);
        const i = row + xx * 4;
        s0 += cur[i]; s1 += cur[i + 1]; s2 += cur[i + 2]; s3 += cur[i + 3];
      }
      for (let xx = 0; xx < width; xx += 1) {
        const o = row + xx * 4;
        next[o] = s0 / win;
        next[o + 1] = s1 / win;
        next[o + 2] = s2 / win;
        next[o + 3] = s3 / win;
        const xOut = xx - r < 0 ? 0 : xx - r;
        const xIn = xx + r + 1 >= width ? width - 1 : xx + r + 1;
        const iOut = row + xOut * 4;
        const iIn = row + xIn * 4;
        s0 += cur[iIn] - cur[iOut];
        s1 += cur[iIn + 1] - cur[iOut + 1];
        s2 += cur[iIn + 2] - cur[iOut + 2];
        s3 += cur[iIn + 3] - cur[iOut + 3];
      }
    }
    // 横向结果换入 cur，纵向在另一块缓冲上算，避免覆盖横向结果
    let swapBuf = cur;
    cur = next;
    next = swapBuf;
    // 纵向
    for (let xx = 0; xx < width; xx += 1) {
      const col = xx * 4;
      let s0 = 0, s1 = 0, s2 = 0, s3 = 0;
      for (let k = -r; k <= r; k += 1) {
        const yy = k < 0 ? 0 : (k >= height ? height - 1 : k);
        const i = yy * rowStride + col;
        s0 += cur[i]; s1 += cur[i + 1]; s2 += cur[i + 2]; s3 += cur[i + 3];
      }
      for (let yy = 0; yy < height; yy += 1) {
        const o = yy * rowStride + col;
        next[o] = s0 / win;
        next[o + 1] = s1 / win;
        next[o + 2] = s2 / win;
        next[o + 3] = s3 / win;
        const yOut = yy - r < 0 ? 0 : yy - r;
        const yIn = yy + r + 1 >= height ? height - 1 : yy + r + 1;
        const iOut = yOut * rowStride + col;
        const iIn = yIn * rowStride + col;
        s0 += cur[iIn] - cur[iOut];
        s1 += cur[iIn + 1] - cur[iOut + 1];
        s2 += cur[iIn + 2] - cur[iOut + 2];
        s3 += cur[iIn + 3] - cur[iOut + 3];
      }
    }
    swapBuf = cur;
    cur = next;
    next = swapBuf;
  }
  return cur;
}

/** 把源图画满到指定尺寸的离屏画布 */
function drawCoverCanvas(d, source, cw, ch) {
  const canvas = d.createOffscreen(cw, ch);
  const g = canvas.getContext('2d');
  g.imageSmoothingEnabled = true;
  g.imageSmoothingQuality = 'high';
  drawFitted(g, source, 0, 0, cw, ch, { fit: 'cover' });
  return canvas;
}

/**
 * 背景虚化：多次 box 模糊近似高斯虚化（微信 canvas 不支持 ctx.filter）。
 *
 * 流程：
 *   1. 原图按 cover 盖满一张小工作画布（短边约为目标的 1/5，分两步缩减更平滑）
 *   2. 在工作画布上做 3 轮可分离 box 模糊，半径由 blurRadius 换算
 *   3. 平滑放大回目标矩形，过渡均匀、无分块与采样纹理
 *
 * blurRadius 越大，box 半径越大，虚化越强；性能只与工作画布尺寸相关，与 radius 无关。
 *
 * 旧方案（回滚用）：
 *   先把图片缩到目标短边的 1/30 左右，再分两级放大。
 *   缺点：放大幅度大，容易出现块状与采样纹理。
 *
 *   const r = Math.max(6, Math.min(80, Number(radius) || 48));
 *   const destShort = Math.max(1, Math.min(w, h));
 *   const srcShort = Math.max(1, Math.min(img.width, img.height));
 *   const targetShort = Math.max(8, Math.round(destShort / Math.max(10, r / 1.6)));
 *   const ratio = Math.min(1, targetShort / srcShort);
 *   let photo = img;
 *   if (ratio < 0.98) {
 *     const mid = Math.sqrt(ratio);
 *     photo = shrink(photo, mid);
 *     photo = shrink(photo, ratio / mid);
 *   }
 *   drawFitted(ctx, photo, x, y, w, h, { fit: 'cover' });
 */
function drawBlurredCover(ctx, img, x, y, w, h, radius, deps) {
  if (!img || !img.width || !img.height) return;
  const d = resolveDeps(deps);
  const r = Math.max(6, Math.min(120, Number(radius) || 48));
  const destShort = Math.max(1, Math.min(w, h));
  const workShort = Math.max(
    BLUR_MIN_WORK,
    Math.min(BLUR_MAX_WORK, Math.round(destShort / BLUR_WORK_DIVISOR))
  );
  const scale = workShort / destShort;
  const workW = Math.max(2, Math.round(w * scale));
  const workH = Math.max(2, Math.round(h * scale));
  const boxR = Math.max(1, Math.round((r * scale) / 2));
  const cacheKey = `${workW}x${workH}x${boxR}`;

  let work = blurCacheGet(img, cacheKey);
  if (!work) {
    // 两次缩减，避免大比例一次性缩放的锯齿被放大
    const midW = Math.max(workW, Math.round(workW * 2));
    const midH = Math.max(workH, Math.round(workH * 2));
    const mid = drawCoverCanvas(d, img, midW, midH);
    work = drawCoverCanvas(d, mid, workW, workH);
    const g = work.getContext('2d');
    try {
      const imageData = g.getImageData(0, 0, workW, workH);
      const blurred = boxBlurRGBA(imageData.data, workW, workH, boxR, BLUR_PASSES);
      if (blurred !== imageData.data) imageData.data.set(blurred);
      g.putImageData(imageData, 0, 0);
    } catch (e) {
      // 环境不支持像素读写时，退化为纯缩放虚化（仍有平滑过渡）
    }
    blurCacheSet(img, cacheKey, work);
  }

  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  drawFitted(ctx, work, x, y, w, h, { fit: 'cover' });
}

/**
 * Paint the wallpaper into a screen rect. When fitting the whole image
 * ('contain'), fill the leftover area with a blurred copy so the screen never
 * shows bare letterbox bars.
 */
function drawWallpaperFill(ctx, img, x, y, w, h, opts, deps) {
  const o = opts || {};
  if ((o.fit || 'cover') !== 'contain') {
    drawFitted(ctx, img, x, y, w, h, o);
    return;
  }
  drawBlurredCover(ctx, img, x, y, w, h, 64, resolveDeps(deps));
  ctx.save();
  ctx.fillStyle = 'rgba(0,0,0,0.28)';
  ctx.fillRect(x, y, w, h);
  ctx.restore();
  drawFitted(ctx, img, x, y, w, h, o);
}

/** Photo-template wallpaper: draws only real image sources so the warp transform stays reliable. */
function drawPhotoWallpaper(ctx, img, x, y, w, h, opts) {
  if (!img) return
  const source = img.sourceImage || img
  if (!source.width || !source.height) return
  const o = opts || {}
  if ((o.fit || 'cover') !== 'contain') {
    drawFitted(ctx, source, x, y, w, h, o)
    return
  }
  let native = false
  try {
    ctx.filter = 'blur(32px)'
    native = !!ctx.filter && ctx.filter !== 'none'
  } catch (e) {
    native = false
  }
  drawFitted(ctx, source, x - 48, y - 48, w + 96, h + 96, { fit: 'cover' })
  try {
    ctx.filter = 'none'
  } catch (e) { /* noop */ }
  ctx.save()
  ctx.fillStyle = 'rgba(0,0,0,0.28)'
  ctx.fillRect(x, y, w, h)
  ctx.restore()
  drawFitted(ctx, source, x, y, w, h, {
    fit: 'contain',
    scale: o.scale,
    offsetX: o.offsetX,
    offsetY: o.offsetY
  })
}

function drawBackground(ctx, config, assets, size, deps) {
  const bg = config.background;
  ctx.fillStyle = bg.color || '#0d0f14';
  ctx.fillRect(0, 0, size.w, size.h);
  if (bg.blur && assets.wallpaper) {
    ctx.save();
    drawBlurredCover(ctx, assets.wallpaper, 0, 0, size.w, size.h, bg.blurRadius || 48, deps);
    ctx.restore();
  }
  if (bg.overlay && bg.overlay.enabled) {
    ctx.save();
    ctx.globalAlpha = Math.max(0, Math.min(1, Number(bg.overlay.opacity) || 0));
    ctx.fillStyle = bg.overlay.color || '#000000';
    ctx.fillRect(0, 0, size.w, size.h);
    ctx.restore();
  }
}

function resolveColor(config, sampled) {
  if (config.colors.auto && sampled) return sampled;
  if (config.colors.customSet && config.colors.custom) return config.colors.custom;
  return config.colors.system || '#ffffff';
}

const CN_DIGITS = ['零', '一', '二', '三', '四', '五', '六', '七', '八', '九'];

function cnDay(day) {
  if (day <= 10) return `初${CN_DIGITS[day]}`;
  if (day < 20) return `十${CN_DIGITS[day - 10]}`;
  if (day === 20) return '二十';
  if (day < 30) return `廿${CN_DIGITS[day - 20]}`;
  if (day === 30) return '三十';
  return `三${CN_DIGITS[day - 30]}`;
}

function lunarDayText(date) {
  try {
    const parts = new Intl.DateTimeFormat('zh-CN-u-ca-chinese', {
      month: 'long',
      day: 'numeric'
    }).formatToParts(date);
    const month = (parts.find(p => p.type === 'month') || {}).value || '';
    const day = Number((parts.find(p => p.type === 'day') || {}).value || 0);
    if (month && day) return `${month}${cnDay(day)}`;
  } catch (err) {
    // environment lacks chinese calendar: fall through to solar format
  }
  return '';
}

function formatDate(style, date, customText) {
  if (customText) return customText;
  const d = date || new Date();
  if (style === 'en') {
    try {
      return new Intl.DateTimeFormat('en-US', {
        weekday: 'long',
        month: 'long',
        day: 'numeric'
      }).format(d);
    } catch (err) {
      return `${d.getMonth() + 1}/${d.getDate()}`;
    }
  }
  if (style === 'lunar') {
    const text = lunarDayText(d);
    if (text) {
      let weekday = '';
      try {
        weekday = new Intl.DateTimeFormat('zh-CN', { weekday: 'short' }).format(d);
      } catch (err) {
        weekday = '';
      }
      return weekday ? `${text} ${weekday}` : text;
    }
  }
  const weekday = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()];
  return `${d.getMonth() + 1}月${d.getDate()}日 星期${weekday}`;
}

function formatTime(cfg, date) {
  if (cfg.text) return cfg.text;
  const d = date || new Date();
  const pad = n => (cfg.padZero ? String(n).padStart(2, '0') : String(n));
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Dominant color of an image (quantized); returns hex or null when tainted/empty. */
function sampleColor(image, deps) {
  const d = resolveDeps(deps);
  if (!image || !image.width || !image.height) return null;
  try {
    const size = 64;
    const c = d.createOffscreen(size, size);
    const ctx = c.getContext('2d', { willReadFrequently: true });
    drawFitted(ctx, image, 0, 0, size, size, { fit: 'cover' });
    const data = ctx.getImageData(0, 0, size, size).data;
    const buckets = new Map();
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4);
      const cur = buckets.get(key) || { count: 0, r: 0, g: 0, b: 0 };
      cur.count += 1;
      cur.r += r;
      cur.g += g;
      cur.b += b;
      buckets.set(key, cur);
    }
    let best = null;
    let bestScore = -1;
    buckets.forEach(cur => {
      const r = cur.r / cur.count;
      const g = cur.g / cur.count;
      const b = cur.b / cur.count;
      const max = Math.max(r, g, b);
      const min = Math.min(r, g, b);
      const sat = max === 0 ? 0 : (max - min) / max;
      const lum = (r + g + b) / 3;
      if (lum < 28 || lum > 236) return;
      const score = cur.count * (0.6 + sat * 1.4);
      if (score > bestScore) {
        bestScore = score;
        best = { r, g, b };
      }
    });
    if (!best) return null;
    const hex = n => Math.round(n).toString(16).padStart(2, '0');
    return `#${hex(best.r)}${hex(best.g)}${hex(best.b)}`;
  } catch (err) {
    return null;
  }
}

function drawStatusBar(ctx, geo, config) {
  const { sw, sh, sx, sy } = geo;
  const color = '#ffffff';
  ctx.save();
  ctx.fillStyle = color;
  ctx.textBaseline = 'middle';
  ctx.font = `600 ${Math.round(sh * 0.019)}px ${FONT}`;
  ctx.textAlign = 'left';
  ctx.globalAlpha = 0.92;
  ctx.fillText(config.lock.carrier || '', sx + sw * 0.06, sy + sh * 0.028);
  ctx.textAlign = 'right';
  ctx.fillText(config.lock.deviceName || '', sx + sw * 0.94, sy + sh * 0.028);
  ctx.restore();
}

function drawTime(ctx, text, cx, cy, fontSize, color, style, bold) {
  ctx.save();
  ctx.font = `${bold ? 700 : 500} ${fontSize}px ${FONT}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  if (style === 'broken') {
    ctx.setLineDash([fontSize * 0.16, fontSize * 0.11]);
    ctx.lineWidth = Math.max(2, fontSize * 0.04);
    ctx.strokeStyle = color;
    ctx.strokeText(text, cx, cy);
    ctx.setLineDash([]);
  } else if (style === 'multiline') {
    ctx.lineWidth = Math.max(1, fontSize * 0.012);
    for (let i = -2; i <= 2; i += 1) {
      ctx.globalAlpha = i === 0 ? 0.95 : 0.55;
      ctx.strokeStyle = color;
      ctx.strokeText(text, cx, cy + i * fontSize * 0.07);
    }
  } else if (style === 'rainbow') {
    const w = ctx.measureText(text).width;
    const grad = ctx.createLinearGradient(cx - w / 2, 0, cx + w / 2, 0);
    grad.addColorStop(0, '#ff5f6d');
    grad.addColorStop(0.25, '#ffc371');
    grad.addColorStop(0.5, '#5ee7a5');
    grad.addColorStop(0.75, '#4facfe');
    grad.addColorStop(1, '#c471ed');
    ctx.fillStyle = grad;
    ctx.fillText(text, cx, cy);
  } else if (style === 'glass') {
    const w = ctx.measureText(text).width;
    const grad = ctx.createLinearGradient(0, cy - fontSize * 0.5, 0, cy + fontSize * 0.5);
    grad.addColorStop(0, 'rgba(255,255,255,0.55)');
    grad.addColorStop(1, 'rgba(255,255,255,0.18)');
    ctx.fillStyle = grad;
    ctx.fillText(text, cx, cy);
    ctx.lineWidth = Math.max(1.5, fontSize * 0.018);
    ctx.strokeStyle = 'rgba(255,255,255,0.85)';
    ctx.strokeText(text, cx, cy);
    ctx.shadowColor = 'rgba(255,255,255,0.55)';
    ctx.shadowBlur = fontSize * 0.12;
    ctx.strokeText(text, cx, cy);
    ctx.shadowBlur = 0;
  } else {
    ctx.fillStyle = color;
    ctx.fillText(text, cx, cy);
  }
  ctx.restore();
}

function drawLockContent(ctx, geo, config, color, now) {
  const { sw, sh, sx, sy } = geo;
  drawStatusBar(ctx, geo, config);

  const lock = config.lock;
  let cursorY = sy + sh * 0.135;
  if (lock.showDate) {
    ctx.save();
    ctx.fillStyle = color;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.globalAlpha = 0.95;
    ctx.font = `600 ${Math.round(sh * 0.032)}px ${FONT}`;
    ctx.fillText(formatDate(lock.dateStyle, now, lock.dateText), sx + sw / 2, cursorY);
    ctx.restore();
    cursorY += sh * 0.028;
  }

  const tCfg = lock.time || {};
  const fontSize = sh * 0.125 * (Number(tCfg.size) || 1);
  const timeY = cursorY + fontSize * 0.55;
  drawTime(
    ctx,
    formatTime(tCfg, now),
    sx + sw / 2,
    timeY,
    fontSize,
    color,
    tCfg.style || 'regular',
    tCfg.bold !== false
  );
  cursorY = timeY + fontSize * 0.55 + sh * 0.02;

  const widgets = (lock.widgets || []).slice(0, 5);
  widgets.forEach(item => {
    if (!item || !String(item.text || '').trim()) return;
    const fs = Math.round(sh * 0.021);
    ctx.save();
    ctx.font = `500 ${fs}px ${FONT}`;
    const text = String(item.text);
    const tw = ctx.measureText(text).width;
    const pw = Math.min(sw * 0.8, tw + fs * 2.4);
    const ph = fs * 2.1;
    roundRectPath(ctx, sx + (sw - pw) / 2, cursorY, pw, ph, ph / 2);
    ctx.fillStyle = 'rgba(255,255,255,0.2)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.35)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.globalAlpha = 0.95;
    ctx.fillText(text, sx + sw / 2, cursorY + ph / 2 + 1);
    ctx.restore();
    cursorY += ph + sh * 0.014;
  });

  if (lock.notify && lock.notify.enabled) {
    const nw = sw * 0.84;
    const nh = sh * 0.082;
    const ny = Math.max(cursorY + sh * 0.03, sy + sh * 0.5);
    ctx.save();
    roundRectPath(ctx, sx + (sw - nw) / 2, ny, nw, nh, nh * 0.22);
    ctx.fillStyle = 'rgba(255,255,255,0.24)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.3)';
    ctx.lineWidth = 1;
    ctx.stroke();
    const padX = nw * 0.05;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.font = `500 ${Math.round(nh * 0.16)}px ${FONT}`;
    ctx.fillText(String(lock.notify.app || ''), sx + (sw - nw) / 2 + padX, ny + nh * 0.24);
    ctx.fillStyle = '#ffffff';
    ctx.font = `600 ${Math.round(nh * 0.2)}px ${FONT}`;
    ctx.fillText(String(lock.notify.title || ''), sx + (sw - nw) / 2 + padX, ny + nh * 0.5);
    ctx.fillStyle = 'rgba(255,255,255,0.88)';
    ctx.font = `400 ${Math.round(nh * 0.18)}px ${FONT}`;
    ctx.fillText(String(lock.notify.body || ''), sx + (sw - nw) / 2 + padX, ny + nh * 0.76);
    ctx.restore();
  }
}

function drawHomeContent(ctx, geo) {
  const { sw, sh, sx, sy } = geo;
  const cols = 4;
  const rows = 5;
  const size = sw * 0.15;
  const gapX = (sw - cols * size) / (cols + 1);
  const gapY = sh * 0.035;
  const startY = sy + sh * 0.09;
  ctx.save();
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const x = sx + gapX + c * (size + gapX);
      const y = startY + r * (size + gapY);
      roundRectPath(ctx, x, y, size, size, size * 0.26);
      ctx.fillStyle = `rgba(255,255,255,${0.18 + ((r + c) % 3) * 0.05})`;
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.25)';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,0.75)';
      ctx.fillRect(x + size * 0.2, y + size + size * 0.1, size * 0.6, size * 0.06);
    }
  }
  const dockH = sh * 0.115;
  const dockY = sy + sh - dockH - sh * 0.03;
  roundRectPath(ctx, sx + sw * 0.05, dockY, sw * 0.9, dockH, dockH * 0.32);
  ctx.fillStyle = 'rgba(255,255,255,0.2)';
  ctx.fill();
  const dockIcon = dockH * 0.62;
  for (let i = 0; i < 4; i += 1) {
    const x = sx + sw * 0.05 + sw * 0.9 * ((i + 0.5) / 4) - dockIcon / 2;
    roundRectPath(ctx, x, dockY + (dockH - dockIcon) / 2, dockIcon, dockIcon, dockIcon * 0.26);
    ctx.fillStyle = `rgba(255,255,255,${0.3 + i * 0.04})`;
    ctx.fill();
  }
  ctx.restore();
}

function drawChatContent(ctx, geo) {
  const { sw, sh, sx, sy } = geo;
  const navH = sh * 0.065;
  ctx.save();
  ctx.fillStyle = 'rgba(20,20,22,0.72)';
  ctx.fillRect(sx, sy, sw, navH);
  ctx.fillStyle = '#ffffff';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = `600 ${Math.round(navH * 0.36)}px ${FONT}`;
  ctx.fillText('聊天预览', sx + sw / 2, sy + navH / 2);

  const messages = [
    { own: false, text: '壁纸样机生成器真不错' },
    { own: true, text: '是啊，锁屏效果一键生成' },
    { own: false, text: '把这张设成壁纸了' }
  ];
  const bubbleH = sh * 0.052;
  let y = sy + sh * 0.16;
  messages.forEach(msg => {
    ctx.font = `400 ${Math.round(bubbleH * 0.42)}px ${FONT}`;
    const tw = ctx.measureText(msg.text).width;
    const bw = tw + bubbleH * 0.8;
    const x = msg.own ? sx + sw * 0.92 - bw : sx + sw * 0.08;
    roundRectPath(ctx, x, y, bw, bubbleH, bubbleH * 0.3);
    ctx.fillStyle = msg.own ? 'rgba(149,236,105,0.92)' : 'rgba(255,255,255,0.9)';
    ctx.fill();
    ctx.fillStyle = msg.own ? '#1a1a1a' : '#222222';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(msg.text, x + bubbleH * 0.4, y + bubbleH / 2 + 1);
    y += bubbleH + sh * 0.03;
  });

  const inputH = sh * 0.06;
  const inputY = sy + sh - inputH - sh * 0.03;
  roundRectPath(ctx, sx + sw * 0.06, inputY, sw * 0.88, inputH, inputH / 2);
  ctx.fillStyle = 'rgba(255,255,255,0.85)';
  ctx.fill();
  ctx.fillStyle = 'rgba(120,120,120,0.9)';
  ctx.textAlign = 'left';
  ctx.font = `400 ${Math.round(inputH * 0.36)}px ${FONT}`;
  ctx.fillText('发消息…', sx + sw * 0.1, inputY + inputH / 2 + 1);
  ctx.restore();
}

function drawRedpacketContent(ctx, geo) {
  const { sw, sh, sx, sy } = geo;
  const panelH = sh * 0.4;
  const panelY = sy + sh - panelH;
  ctx.save();
  const grad = ctx.createLinearGradient(0, panelY, 0, sy + sh);
  grad.addColorStop(0, '#F5564A');
  grad.addColorStop(1, '#E23B2E');
  ctx.fillStyle = grad;
  ctx.fillRect(sx, panelY, sw, panelH);

  ctx.fillStyle = '#FFD98A';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = `600 ${Math.round(sh * 0.036)}px ${FONT}`;
  ctx.fillText('恭喜发财 大吉大利', sx + sw / 2, panelY + panelH * 0.2);

  const btnR = sw * 0.13;
  const btnY = panelY + panelH * 0.6;
  ctx.beginPath();
  ctx.arc(sx + sw / 2, btnY, btnR, 0, Math.PI * 2);
  ctx.fillStyle = '#FFD08A';
  ctx.fill();
  ctx.fillStyle = '#C33427';
  ctx.font = `600 ${Math.round(btnR * 0.78)}px ${FONT}`;
  ctx.fillText('开', sx + sw / 2, btnY + 2);
  ctx.restore();
}

function drawScreenContent(ctx, geo, config, color, assets, now, deps) {
  const { sw, sh, sx, sy } = geo;
  ctx.save();
  roundRectPath(ctx, sx, sy, sw, sh, geo.screenRadius || 40);
  ctx.clip();

  ctx.fillStyle = '#000000';
  ctx.fillRect(sx, sy, sw, sh);
  if (config.mode !== 'bare' || assets.wallpaper) {
    drawWallpaperFill(ctx, assets.wallpaper, sx, sy, sw, sh, {
      fit: config.wallpaper.fit,
      scale: config.wallpaper.scale,
      offsetX: config.wallpaper.offsetX,
      offsetY: config.wallpaper.offsetY
    }, deps);
  }

  if (config.mode === 'lock') {
    drawLockContent(ctx, geo, config, color, now);
    if (config.lock.foreground && assets.foreground) {
      drawFitted(ctx, assets.foreground, sx, sy, sw, sh, { fit: 'cover' });
    }
  } else if (config.mode === 'home') {
    drawHomeContent(ctx, geo);
  } else if (config.mode === 'chat') {
    drawChatContent(ctx, geo);
  } else if (config.mode === 'redpacket') {
    drawRedpacketContent(ctx, geo);
  }

  ctx.restore();
  return geo.screenRadius > sw * 0.4;
}

function drawNotch(ctx, geo, dev) {
  const { sw, sh, sx, sy } = geo;
  ctx.save();
  ctx.fillStyle = '#050505';
  if (dev.notch === 'island') {
    const iw = sw * (dev.islandW || 0.31);
    const ih = iw * 0.26;
    roundRectPath(ctx, sx + (sw - iw) / 2, sy + sh * 0.014, iw, ih, ih / 2);
    ctx.fill();
  } else if (dev.notch === 'punch') {
    const r = sw * 0.016;
    ctx.beginPath();
    ctx.arc(sx + sw / 2, sy + sh * 0.022, r, 0, Math.PI * 2);
    ctx.fill();
  } else if (dev.notch === 'camera') {
    const r = Math.max(3, sw * 0.008);
    ctx.beginPath();
    ctx.arc(sx + sw / 2, sy + dev.bezel / 2, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawHomeIndicator(ctx, geo) {
  const { sw, sh, sx, sy } = geo;
  const w = sw * 0.34;
  const h = Math.max(4, sw * 0.012);
  ctx.save();
  roundRectPath(ctx, sx + (sw - w) / 2, sy + sh - h * 2.4, w, h, h / 2);
  ctx.fillStyle = 'rgba(255,255,255,0.85)';
  ctx.fill();
  ctx.restore();
}

function drawBody(ctx, geo, dev) {
  const { bx, by, bw, bh, baseH } = geo;
  ctx.save();
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = Math.max(10, bw * 0.03);
  ctx.shadowOffsetY = Math.max(4, bw * 0.012);
  roundRectPath(ctx, bx, by, bw, bh, dev.bodyRadius);
  const grad = ctx.createLinearGradient(bx, by, bx, by + bh);
  if (dev.kind === 'tablet' || dev.kind === 'laptop' || dev.kind === 'display') {
    grad.addColorStop(0, '#E3E5E9');
    grad.addColorStop(1, '#C6C9CF');
  } else {
    grad.addColorStop(0, '#3A3D45');
    grad.addColorStop(1, '#1B1D22');
  }
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;

  if (dev.baseH || dev.stand) {
    const widen = dev.baseWiden || 0;
    if (dev.stand) {
      const neckW = bw * 0.14;
      const neckH = baseH * 0.62;
      roundRectPath(ctx, bx + (bw - neckW) / 2, by + bh, neckW, neckH, bw * 0.01);
      ctx.fillStyle = '#B9BCC3';
      ctx.fill();
      const footW = bw * 0.36;
      roundRectPath(ctx, bx + (bw - footW) / 2, by + bh + neckH, footW, baseH - neckH, (baseH - neckH) * 0.4);
      ctx.fillStyle = '#CACDD3';
      ctx.fill();
    } else {
      const w = bw * (1 + widen * 2);
      const x = bx - bw * widen;
      const y = by + bh;
      roundRectPath(ctx, x, y, w, baseH, baseH * 0.35);
      const bg = ctx.createLinearGradient(0, y, 0, y + baseH);
      bg.addColorStop(0, '#D8DADF');
      bg.addColorStop(1, '#AEB2B9');
      ctx.fillStyle = bg;
      ctx.fill();
      if (dev.baseNotch) {
        const nw = bw * 0.14;
        roundRectPath(ctx, bx + (bw - nw) / 2, y, nw, baseH * 0.5, 0);
        ctx.fillStyle = '#9DA1A9';
        ctx.fill();
      }
    }
  }

  if (dev.band) {
    const bandW = bw * 0.66;
    const bandH = bh * 0.5;
    roundRectPath(ctx, bx + (bw - bandW) / 2, by - bandH + bh * 0.02, bandW, bandH, bw * 0.08);
    ctx.fillStyle = '#26262B';
    ctx.fill();
    roundRectPath(ctx, bx + (bw - bandW) / 2, by + bh - bh * 0.02, bandW, bandH, bw * 0.08);
    ctx.fillStyle = '#26262B';
    ctx.fill();
  }

  if (dev.crease) {
    const cg = ctx.createLinearGradient(bx + bw / 2 - bw * 0.02, 0, bx + bw / 2 + bw * 0.02, 0);
    cg.addColorStop(0, 'rgba(255,255,255,0)');
    cg.addColorStop(0.5, 'rgba(0,0,0,0.16)');
    cg.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = cg;
    ctx.fillRect(bx + bw / 2 - bw * 0.02, geo.sy, bw * 0.04, bh);
  }

  (dev.buttons || []).forEach(btn => {
    const x = btn.side === 'left' ? bx - 3 : bx + bw - 3;
    const y = by + bh * btn.from;
    const h = bh * btn.h;
    roundRectPath(ctx, x, y, 6, h, 3);
    ctx.fillStyle = dev.kind === 'phone' ? '#4A4D55' : '#9EA2AA';
    ctx.fill();
  });
  ctx.restore();
}

/**
 * Warp a source canvas/image onto an arbitrary quad using two-triangle affine.
 * quad = [[x,y] x4] in destination pixel space (tl, tr, br, bl).
 */
function drawWarped(ctx, src, quad, srcW, srcH) {
  warpQuad(ctx, quad, srcW, srcH, (target) => {
    target.drawImage(src, 0, 0, srcW, srcH);
  });
}

/** Run drawContent in screen space (0..srcW, 0..srcH) mapped onto a quad. */
function warpQuad(ctx, quad, srcW, srcH, drawContent) {
  const [tl, tr, br, bl] = quad;
  function tri(d0, d1, d2, s0, s1, s2) {
    const dx1 = d1[0] - d0[0];
    const dy1 = d1[1] - d0[1];
    const dx2 = d2[0] - d0[0];
    const dy2 = d2[1] - d0[1];
    const det = dx1 * dy2 - dx2 * dy1;
    if (!det) return;
    const sx1 = s1[0] - s0[0];
    const sy1 = s1[1] - s0[1];
    const sx2 = s2[0] - s0[0];
    const sy2 = s2[1] - s0[1];
    const a = (dy2 * sx1 - dy1 * sx2) / det;
    const b = (dy2 * sy1 - dy1 * sy2) / det;
    const c = (dx1 * sx2 - dx2 * sx1) / det;
    const d = (dx1 * sy2 - dx2 * sy1) / det;
    const e = d0[0] - a * s0[0] - c * s0[1];
    const f = d0[1] - b * s0[0] - d * s0[1];
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(d0[0], d0[1]);
    ctx.lineTo(d1[0], d1[1]);
    ctx.lineTo(d2[0], d2[1]);
    ctx.closePath();
    ctx.clip();
    ctx.setTransform(a, b, c, d, e, f);
    drawContent(ctx);
    ctx.restore();
  }
  // split quad along tl-br diagonal
  tri(tl, tr, br, [0, 0], [srcW, 0], [srcW, srcH]);
  tri(tl, br, bl, [0, 0], [srcW, srcH], [0, srcH]);
}

/** Render photo-template mockup: wallpaper+content warped into the screen quad. */
function renderPhoto(ctx, config, assets, size, deps, sampledColor, tpl) {
  const color = resolveColor(config, sampledColor);
  const now = new Date();
  ctx.clearRect(0, 0, size.w, size.h);

  // scale template image to canvas (cover-fit by height; quads scale uniformly)
  const scale = Math.min(size.w / tpl.w, size.h / tpl.h);
  const ox = (size.w - tpl.w * scale) / 2;
  const oy = (size.h - tpl.h * scale) / 2;

  // draw the photo body
  if (assets.template && assets.template.width) {
    ctx.drawImage(assets.template, ox, oy, tpl.w * scale, tpl.h * scale);
  } else {
    ctx.fillStyle = '#1a1a1e';
    ctx.fillRect(0, 0, size.w, size.h);
  }

  const sw = tpl.screenW;
  const sh = tpl.screenH;
  const geo = { sx: 0, sy: 0, sw, sh, screenRadius: tpl.screenRadius };
  const quad = tpl.quad.map(p => [ox + p[0] * scale, oy + p[1] * scale]);

  // Draw screen content directly under the quad transform so text stays sharp
  // and is not lost when an offscreen bitmap is used as a drawImage source.
  warpQuad(ctx, quad, sw, sh, (target) => {
    target.save();
    roundRectPath(target, 0, 0, sw, sh, tpl.screenRadius || 28);
    target.clip();
    target.fillStyle = '#000000';
    target.fillRect(0, 0, sw, sh);
    if (config.mode !== 'bare' || assets.wallpaper) {
      drawPhotoWallpaper(target, assets.wallpaper, 0, 0, sw, sh, {
        fit: config.wallpaper.fit,
        scale: config.wallpaper.scale,
        offsetX: config.wallpaper.offsetX,
        offsetY: config.wallpaper.offsetY
      });
    }
    if (config.mode === 'lock') {
      drawLockContent(target, geo, config, color, now);
      if (config.lock.foreground && assets.foreground) {
        drawFitted(target, assets.foreground.sourceImage || assets.foreground, 0, 0, sw, sh, { fit: 'cover' });
      }
    } else if (config.mode === 'home') {
      drawHomeContent(target, geo);
    } else if (config.mode === 'chat') {
      drawChatContent(target, geo);
    } else if (config.mode === 'redpacket') {
      drawRedpacketContent(target, geo);
    }
    target.restore();
  });
}

/**
 * Render one mockup frame.
 *
 * @param ctx canvas 2d context
 * @param config merged MockupConfig
 * @param assets { wallpaper, foreground } loaded image objects (may be null)
 * @param size { w, h } canvas pixel size
 * @param deps { createOffscreen } platform hook, defaults to document.createElement
 * @param sampledColor optional auto-picked color
 */
function render(ctx, config, assets = {}, size, deps, sampledColor) {
  const d = resolveDeps(deps);
  if (isPhotoDevice(config.device)) {
    renderPhoto(ctx, config, assets, size, d, sampledColor, PHOTO_TEMPLATES[config.device]);
    return;
  }
  const dev = DEVICES[config.device] || DEVICES.iphone;
  const geo = computeGeometry(dev, size);
  const color = resolveColor(config, sampledColor);
  const now = new Date();

  ctx.clearRect(0, 0, size.w, size.h);
  drawBackground(ctx, config, assets, size, d);

  ctx.save();
  ctx.translate(geo.ox, geo.oy);
  ctx.scale(geo.scale, geo.scale);

  drawBody(ctx, geo, dev);
  const circular = drawScreenContent(ctx, geo, config, color, assets, now, d);
  drawNotch(ctx, geo, dev);
  if (!circular && dev.kind !== 'avatar') drawHomeIndicator(ctx, geo);

  ctx.restore();
}

module.exports = {
  MODES,
  TIME_STYLES,
  DATE_STYLES,
  DEVICES,
  PHOTO_TEMPLATES,
  DEVICE_LIST,
  PHOTO_DEVICE_LIST,
  DEFAULT_CONFIG,
  createDefaultConfig,
  mergeConfig,
  designSize,
  formatDate,
  formatTime,
  sampleColor,
  isPhotoDevice,
  getDevice,
  render
};
