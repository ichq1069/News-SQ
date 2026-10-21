const HOST_RE = /^(?!-)(?:[a-z0-9-]{1,63}\.)+[a-z]{2,}$/
const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,30})[a-z0-9]$/
const RESERVED_SLUGS = new Set([
  'admin',
  'api',
  'a',
  'album',
  'albums',
  'assets',
  'login',
  'register',
  'settings',
  'uploads',
  'user',
  'users'
])

export const normalizeHost = input => {
  const raw = String(input || '')
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, '')
    .replace(/\/.*$/, '')
    .replace(/:\d+$/, '')
    .replace(/\.$/, '')
    .replace(/^www\./, '')
  if (!raw) return ''
  return HOST_RE.test(raw) ? raw : null
}

export const normalizeSlug = input => {
  const raw = String(input || '')
    .trim()
    .toLowerCase()
    .replace(/^\/+|\/+$/g, '')
  if (!raw) return ''
  if (!SLUG_RE.test(raw) || RESERVED_SLUGS.has(raw)) return null
  return raw
}
