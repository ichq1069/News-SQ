const DIRECT_MEDIA_HOSTS = ["stbfile.wo58.cn", "wo58.cn"];
const THUMB_CDN_BASE = "https://img.dhso.top";
const EDGE_IMAGE_BASE = "https://b2img.dhso.top";
const EDGE_IMAGE_HOST = "b2img.dhso.top";
const B2_IMAGE_HOSTS = new Set(["b2.gcore.dhso.top", "xhs-b2.wo58.cn", "b2.wo58.cn"]);
const B2_IMAGE_PATH_RE = /^\/file\/[^/]+\/.+/;
const B2_BUCKET_ORIGIN_HOSTS: Record<string, string> = {
  "xhs-down": "https://xhs-b2.wo58.cn",
};
const B2_DEFAULT_ORIGIN = "https://b2.gcore.dhso.top";

function thumbCdnPath(path: string): string {
  if (!THUMB_CDN_BASE) return path;
  if (typeof window !== "undefined" && /^(localhost|127\.0\.0\.1)$/.test(window.location.hostname)) return path;
  return `${THUMB_CDN_BASE}${path}`;
}

function clampThumbWidth(width: number): number {
  return Math.min(1600, Math.max(96, Math.round(width)));
}

function parseHttpUrl(value?: string | null): URL | null {
  const text = (value || "").trim();
  if (!/^https?:\/\//i.test(text)) return null;
  try {
    return new URL(text);
  } catch {
    return null;
  }
}

function normalizeHost(host: string): string {
  return (host || "").toLowerCase().replace(/\.$/, "");
}

/** B2 原图走 EdgeOne 图片处理直出 WebP 缩略图；非 B2 地址返回空串。 */
export function edgeImageThumbUrl(url?: string | null, width = 480): string {
  const parsed = parseHttpUrl(url);
  if (!parsed) return "";
  if (!B2_IMAGE_HOSTS.has(normalizeHost(parsed.hostname))) return "";
  if (!B2_IMAGE_PATH_RE.test(parsed.pathname)) return "";
  const w = clampThumbWidth(width);
  return `${EDGE_IMAGE_BASE}${parsed.pathname}?eo-img.resize=w/${w}&eo-img.format=webp`;
}

function b2OriginForPath(pathname: string): string {
  const bucket = pathname.split("/")[2] || "";
  return `${B2_BUCKET_ORIGIN_HOSTS[bucket] || B2_DEFAULT_ORIGIN}${pathname}`;
}

/** EdgeOne 缩略图加载失败时的回退地址：原图 + 现有后端缩略图接口。 */
export function edgeImageFallback(value: string): { fallbackUrl: string; sourceUrl: string } | null {
  let parsed: URL;
  try {
    parsed = new URL(value, typeof window !== "undefined" ? window.location.href : "https://localhost/");
  } catch {
    return null;
  }
  if (normalizeHost(parsed.hostname) !== EDGE_IMAGE_HOST) return null;
  if (!B2_IMAGE_PATH_RE.test(parsed.pathname)) return null;
  const resize = parsed.searchParams.get("eo-img.resize") || "";
  const match = /w\/(\d+)/.exec(resize);
  const width = clampThumbWidth(match ? Number(match[1]) : 480);
  const sourceUrl = b2OriginForPath(parsed.pathname);
  const fallbackUrl = thumbCdnPath(`/api/notes/assets/thumb?url=${encodeURIComponent(sourceUrl)}&w=${width}`);
  return { fallbackUrl, sourceUrl };
}

export type ThumbKind = "small" | "select" | "list" | "cover" | "detail" | "large";

const THUMB_DEFAULTS: Record<ThumbKind, number> = {
  small: 160,
  select: 240,
  list: 480,
  cover: 640,
  detail: 960,
  large: 1600,
};

const THUMB_KEYS: Record<ThumbKind, string> = {
  small: "smallWidth",
  select: "selectWidth",
  list: "listWidth",
  cover: "coverWidth",
  detail: "detailWidth",
  large: "largeWidth",
};

let thumbSettings: Record<string, unknown> = {};

export function setThumbSettings(next: Record<string, unknown> | null | undefined) {
  thumbSettings = next && typeof next === "object" ? next : {};
}

export async function loadThumbSettings() {
  try {
    const response = await fetch("/api/notes/thumb-settings", { credentials: "include", cache: "no-store" });
    if (!response.ok) return;
    setThumbSettings((await response.json()) as Record<string, unknown>);
  } catch {
    // 配置读取失败时使用默认宽度
  }
}

export function thumbWidth(kind: ThumbKind): number {
  const value = Number(thumbSettings[THUMB_KEYS[kind]]);
  if (Number.isFinite(value) && value >= 64) return Math.round(value);
  return THUMB_DEFAULTS[kind];
}

export function thumbEnabled(): boolean {
  return thumbSettings.enabled !== false;
}

function hostIsDirect(host: string): boolean {
  const value = normalizeHost(host);
  if (!value) return false;
  return DIRECT_MEDIA_HOSTS.some((item) => value === item || value.endsWith(`.${item}`));
}

export function proxiedMediaUrl(url?: string | null, platform?: string | null): string {
  const value = (url || "").trim();
  if (!value) return "";
  const key = (platform || "").toLowerCase();
  if (key !== "x" && key !== "ins") return value;
  if (!/^https?:\/\//i.test(value)) return value;
  try {
    const parsed = new URL(value);
    if (hostIsDirect(parsed.hostname)) return value;
  } catch {
    return value;
  }
  return `/api/media/proxy?url=${encodeURIComponent(value)}&platform=${key}`;
}

export function thumbMediaUrl(
  url?: string | null,
  platform?: string | null,
  width = 480,
): string {
  const value = (url || "").trim();
  if (!value) return "";
  if (!thumbEnabled()) return value;
  const w = clampThumbWidth(width);
  const edgeThumb = edgeImageThumbUrl(value, w);
  if (edgeThumb) return edgeThumb;
  const key = String(platform || "").toLowerCase();
  if (value.startsWith("/api/files/media/")) {
    return thumbCdnPath(`/api/notes/assets/thumb?url=${encodeURIComponent(value)}&w=${w}`);
  }
  if (!/^https?:\/\//i.test(value)) return value;
  const params = new URLSearchParams({ url: value, w: String(w) });
  if (key === "x" || key === "ins") params.set("platform", key);
  return thumbCdnPath(`/api/notes/assets/thumb?${params.toString()}`);
}

export function videoThumbMediaUrl(url?: string | null, width = 480): string {
  const value = (url || "").trim();
  if (!value || !/^https?:\/\//i.test(value)) return "";
  if (!thumbEnabled()) return "";
  const w = Math.min(1200, Math.max(160, Math.round(width)));
  return thumbCdnPath(`/api/notes/assets/video-thumb?url=${encodeURIComponent(value)}&w=${w}`);
}
