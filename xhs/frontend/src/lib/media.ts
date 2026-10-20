const DIRECT_MEDIA_HOSTS = ["stbfile.wo58.cn", "wo58.cn"];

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
