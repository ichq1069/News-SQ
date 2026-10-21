interface DomainAlbum {
  _id: string;
  name: string;
  permission: string;
  owner?: string;
}

let cachedHost = '';
let cachedAlbum: DomainAlbum | null = null;
let cachedAt = 0;

const CACHE_TTL = 60 * 1000;

const siteHostOf = (siteUrl?: string) => {
  try {
    return siteUrl ? new URL(siteUrl).hostname.toLowerCase() : '';
  } catch {
    return '';
  }
};

export async function resolveDomainAlbum(siteUrl?: string): Promise<DomainAlbum | null> {
  if (typeof window === 'undefined') return null;
  const host = window.location.hostname.toLowerCase();
  if (!host || host === siteHostOf(siteUrl) || host === 'localhost' || /^\d+\.\d+\.\d+\.\d+$/.test(host)) {
    return null;
  }
  if (cachedHost === host && Date.now() - cachedAt < CACHE_TTL) return cachedAlbum;
  try {
    const res = await fetch(`/api/public/albums/by-domain?domain=${encodeURIComponent(host)}`, {
      headers: { Accept: 'application/json' }
    });
    if (!res.ok) {
      cachedHost = host;
      cachedAlbum = null;
      cachedAt = Date.now();
      return null;
    }
    const data = (await res.json()) as { album?: DomainAlbum };
    cachedHost = host;
    cachedAlbum = data.album || null;
    cachedAt = Date.now();
    return cachedAlbum;
  } catch {
    return null;
  }
}
