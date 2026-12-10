import { useUserStore } from './user';

// 展示位默认宽度：与后端 thumbnail 配置项同名，管理员可在后台调整
export type ThumbKind = 'small' | 'select' | 'list' | 'cover' | 'detail' | 'large';

const THUMB_DEFAULTS: Record<ThumbKind, number> = {
  small: 160,
  select: 240,
  list: 480,
  cover: 640,
  detail: 960,
  large: 1600
};

const THUMB_KEYS = {
  small: 'smallWidth',
  select: 'selectWidth',
  list: 'listWidth',
  cover: 'coverWidth',
  detail: 'detailWidth',
  large: 'largeWidth'
} as const satisfies Record<ThumbKind, string>;

// 读取当前站点的展示宽度；配置缺失时回落到默认值
export const thumbWidth = (kind: ThumbKind) => {
  try {
    const settings = useUserStore().config?.thumbnail;
    const value = Number(settings?.[THUMB_KEYS[kind]]);
    if (Number.isFinite(value) && value >= 64) return Math.round(value);
  } catch {
    // 非组件环境（例如单元测试）直接使用默认值
  }
  return THUMB_DEFAULTS[kind];
};

// 统一拼接站点地址与资源路径：绝对 URL 原样返回，避免 site.url 被错误加到完整链接前
export const resolveImageUrl = (base: string | undefined | null, url: string | undefined | null) => {
  if (!url) return '';
  const value = String(url).trim();
  if (/^https?:\/\//i.test(value)) return value;
  // 浏览器序列化后曾出现丢失协议冒号的 https//host/path 形态，修复后返回
  if (/^(https?)(\/\/)/i.test(value)) return value.replace(/^(https?)(\/\/)/i, '$1://');
  // 协议相对 //host/path
  if (/^\/\//.test(value)) return `https:${value}`;
  const origin = String(base || '').replace(/\/+$/, '');
  const path = value.replace(/^\/+/, '');
  if (!origin) return `/${path}`;
  return `${origin}/${path}`;
};

// 列表/瀑布流按展示位宽度请求服务端压缩图，原图地址与数据库记录保持不变
export const displayImageUrl = (base: string | undefined | null, url: string | undefined | null, width = 480) => {
  const full = resolveImageUrl(base, url);
  if (!full) return '';
  if (/\.(gif|svg)(\?|$)/i.test(full)) return full;
  try {
    if (useUserStore().config?.thumbnail?.enabled === false) return full;
  } catch {
    // 非组件环境忽略开关
  }
  if (/^https?:\/\//i.test(full)) {
    try {
      const host = new URL(full).hostname.toLowerCase();
      if (!/(^|\.)wo58\.cn$|(^|\.)dhso\.top$/.test(host)) return full;
    } catch {
      return full;
    }
  }
  const w = Math.min(1920, Math.max(96, Math.round(width)));
  const apiBase = (import.meta.env.VITE_SERVICE_BASE_URL || '/api').replace(/\/+$/, '');
  return `${apiBase}/images/display?url=${encodeURIComponent(full)}&w=${w}`;
};

// Google 图片缩略形态（=w226-h319-no 等）换原图形态（=s0），与服务端 toOriginalImageUrl 保持一致
export const toOriginalImageUrl = (url: string | undefined | null) => {
  const value = String(url || '');
  if (!/\.googleusercontent\.com\//i.test(value)) return value;
  if (!/=[whs]\d+(?:-[a-z0-9]+)*$/i.test(value)) return value;
  return value.replace(/=[whs]\d+(?:-[a-z0-9]+)*$/i, '=s0');
};

// 相册短链：24 位十六进制 ObjectId → 16 字符 base64url，分享链接从 /user/{uid}/album/{aid} 缩到 /a/{code}
export const encodeAlbumId = (id: string | undefined | null) => {
  const hex = String(id || '');
  if (!/^[0-9a-fA-F]{24}$/.test(hex)) return hex;
  const bytes = hex.match(/.{2}/g)!.map(h => parseInt(h, 16));
  let bin = '';
  bytes.forEach(b => {
    bin += String.fromCharCode(b);
  });
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
};

// 短码解回 ObjectId；非法输入返回空串
export const decodeAlbumId = (code: string | undefined | null) => {
  try {
    let s = String(code || '').replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    const bin = atob(s);
    if (bin.length !== 12) return '';
    let hex = '';
    for (let i = 0; i < bin.length; i++) {
      hex += bin.charCodeAt(i).toString(16).padStart(2, '0');
    }
    return /^[0-9a-f]{24}$/.test(hex) ? hex : '';
  } catch {
    return '';
  }
};
