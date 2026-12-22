const DIRECT_MEDIA_HOSTS = ["stbfile.wo58.cn", "wo58.cn"];
const THUMB_CDN_BASE = "https://xhs-down.dhso.top";

function thumbCdnPath(path: string): string {
  if (!THUMB_CDN_BASE) return path;
  if (typeof window !== "undefined" && /^(localhost|127\.0\.0\.1)$/.test(window.location.hostname)) return path;
  return `${THUMB_CDN_BASE}${path}`;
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
  const value = (host || "").toLowerCase().replace(/\.$/, "");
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
  const key = String(platform || "").toLowerCase();
  const w = Math.min(1600, Math.max(96, Math.round(width)));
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
