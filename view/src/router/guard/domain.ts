interface DomainAlbum {
  _id: string;
  name: string;
  permission: string;
  owner?: string;
  slug?: string;
  baseDomain?: string;
}

const HOST_RE = /^(?!-)(?:[a-z0-9-]{1,63}\.)+[a-z]{2,}$/;
const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,30})[a-z0-9]$/;

const cache = new Map<string, { album: DomainAlbum | null; at: number }>();
const CACHE_TTL = 60 * 1000;

export function normalizeHost(input?: string): string {
  const raw = String(input || '')
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, '')
    .replace(/\/.*$/, '')
    .replace(/:\d+$/, '')
    .replace(/\.$/, '')
    .replace(/^www\./, '');
  return HOST_RE.test(raw) ? raw : '';
}

export function albumDomainHosts(albumDomain?: string, albumDomains?: string[]): string[] {
  const list = [albumDomain, ...(Array.isArray(albumDomains) ? albumDomains : [])]
    .map(item => normalizeHost(item))
    .filter(Boolean);
  return [...new Set(list)];
}

export function isAlbumDomainHost(albumDomain?: string, albumDomains?: string[]): boolean {
  if (typeof window === 'undefined') return false;
  const hosts = albumDomainHosts(albumDomain, albumDomains);
  if (!hosts.length) return false;
  return hosts.includes(normalizeHost(window.location.hostname));
}

export function albumDomainSlug(): string {
  if (typeof window === 'undefined') return '';
  const raw = decodeURIComponent(window.location.pathname.split('/').filter(Boolean)[0] || '').toLowerCase();
  return SLUG_RE.test(raw) ? raw : '';
}

export async function resolveDomainAlbum(albumDomain?: string, albumDomains?: string[]): Promise<DomainAlbum | null> {
  if (typeof window === 'undefined') return null;
  if (!isAlbumDomainHost(albumDomain, albumDomains)) return null;
  const slug = albumDomainSlug();
  if (!slug) return null;
  const host = normalizeHost(window.location.hostname);
  const key = `${host}/${slug}`;
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < CACHE_TTL) return hit.album;
  try {
    const res = await fetch(
      `/api/public/albums/by-domain?domain=${encodeURIComponent(host)}&slug=${encodeURIComponent(slug)}`,
      { headers: { Accept: 'application/json' } }
    );
    const data = res.ok ? ((await res.json()) as { album?: DomainAlbum }) : {};
    const album = data.album || null;
    cache.set(key, { album, at: Date.now() });
    return album;
  } catch {
    return null;
  }
}
