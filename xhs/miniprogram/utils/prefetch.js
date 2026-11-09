const { request } = require('./api')

const ALBUM_TTL = 60 * 1000
const ACCESS_TTL = 45 * 1000
const DETAIL_TTL = 45 * 1000
const ACCESS_PREFETCH_LIMIT = 12

let albumsCache = null
const accessCache = {}
const detailCache = {}
// 通用分页缓存：翻页时先用预取结果，滚到下一页就不必等网络
const pageCache = new Map()
const PAGE_TTL = 30 * 1000
const PAGE_CACHE_MAX = 40

function fresh(entry, ttl) {
  return !!entry && !!entry.promise && Date.now() - entry.ts < ttl
}

function fetchAlbums(force) {
  if (!force && fresh(albumsCache, ALBUM_TTL)) return albumsCache.promise
  const entry = { ts: Date.now(), data: null, promise: null }
  entry.promise = request('/albums')
    .then((data) => {
      entry.data = data
      entry.ts = Date.now()
      return data
    })
    .catch((error) => {
      if (albumsCache === entry) albumsCache = null
      throw error
    })
  albumsCache = entry
  return entry.promise
}

function peekAlbums() {
  return fresh(albumsCache, ALBUM_TTL) ? albumsCache.data : null
}

function prefetchAlbums() {
  return fetchAlbums(false)
    .then((data) => {
      prefetchAccesses((data && data.albums) || [])
      return data
    })
    .catch(() => null)
}

function cacheAlbums(data) {
  if (!data || !Array.isArray(data.albums)) return
  albumsCache = { ts: Date.now(), data: data, promise: Promise.resolve(data) }
}

function prefetchAccess(bindingId) {
  const id = Number(bindingId || 0)
  if (!id) return null
  if (fresh(accessCache[id], ACCESS_TTL)) return accessCache[id].promise
  const entry = { ts: Date.now(), data: null, promise: null }
  entry.promise = request(`/access/${id}`)
    .then((data) => {
      entry.data = data
      entry.ts = Date.now()
      return data
    })
    .catch((error) => {
      if (accessCache[id] === entry) delete accessCache[id]
      throw error
    })
  accessCache[id] = entry
  return entry.promise
}

function prefetchAccesses(albums) {
  ;(albums || [])
    .filter((album) => album && album.unlocked)
    .slice(0, ACCESS_PREFETCH_LIMIT)
    .forEach((album) => {
      prefetchAccess(album.id).catch(() => null)
    })
}

function fetchAccess(bindingId) {
  return prefetchAccess(bindingId)
}

function albumSourceKey(bindingId, scene, extra) {
  const lt = extra && extra.lt ? String(extra.lt) : ''
  const qid = extra && extra.qid ? Number(extra.qid) : 0
  return `${Number(bindingId || 0)}:${scene || ''}:${lt}:${qid}`
}

function prefetchAlbumFirstPage(bindingId, scene, extra) {
  const id = Number(bindingId || 0)
  if (!id) return null
  const lt = extra && extra.lt ? String(extra.lt) : ''
  const qid = extra && extra.qid ? Number(extra.qid) : 0
  const key = albumSourceKey(id, scene, { lt, qid })
  if (fresh(detailCache[key], DETAIL_TTL)) return detailCache[key].promise
  const params = { page: 1, page_size: 30, type: 'image', sort: 'desc', sort_field: 'createdAt' }
  if (scene) params.scene = scene
  if (lt) params.lt = lt
  if (qid) params.qid = qid
  const entry = { ts: Date.now(), data: null, promise: null }
  entry.promise = getApp()
    .whenReady()
    .then((loginResult) => {
      if (!loginResult) throw new Error((getApp().globalData && getApp().globalData.loginError) || '登录失败')
      return request(`/albums/${id}/images`, { data: params })
    })
    .then((data) => {
      entry.data = data
      entry.ts = Date.now()
      return data
    })
    .catch((error) => {
      if (detailCache[key] === entry) delete detailCache[key]
      throw error
    })
  detailCache[key] = entry
  return entry.promise
}

function takeAlbumFirstPage(bindingId, scene, extra) {
  const key = albumSourceKey(bindingId, scene, extra)
  return fresh(detailCache[key], DETAIL_TTL) ? detailCache[key].promise : null
}

function pageKey(bindingId, scene, extra, params) {
  const p = params || {}
  const lt = (extra && extra.lt) || ''
  const qid = Number((extra && extra.qid) || 0) || 0
  return [
    Number(bindingId || 0),
    scene || '',
    lt,
    qid,
    p.type || 'image',
    p.sort || 'desc',
    p.sort_field || p.sortField || 'createdAt',
    p.day || '',
    Number(p.page || 1),
    Number(p.page_size || 30)
  ].join(':')
}

/** 预取相册某一页（同一页只保留一次请求，重复调用复用 promise） */
function prefetchAlbumPage(bindingId, scene, extra, params) {
  const id = Number(bindingId || 0)
  if (!id) return Promise.resolve(null)
  const key = pageKey(id, scene, extra, params)
  const hit = pageCache.get(key)
  if (fresh(hit, PAGE_TTL)) return hit.promise
  const entry = { ts: Date.now(), data: null, promise: null }
  entry.promise = getApp()
    .whenReady()
    .then((loginResult) => {
      if (!loginResult) throw new Error((getApp().globalData && getApp().globalData.loginError) || '登录失败')
      return request(`/albums/${id}/images`, { data: Object.assign({}, params) })
    })
    .then((data) => {
      entry.data = data
      entry.ts = Date.now()
      return data
    })
    .catch((error) => {
      if (pageCache.get(key) === entry) pageCache.delete(key)
      throw error
    })
  pageCache.set(key, entry)
  if (pageCache.size > PAGE_CACHE_MAX) {
    const oldest = pageCache.keys().next().value
    if (oldest !== key) pageCache.delete(oldest)
  }
  return entry.promise
}

/** 取出已预取的某一页；没有或过期返回 null */
function takeAlbumPage(bindingId, scene, extra, params) {
  const key = pageKey(bindingId, scene, extra, params)
  const entry = pageCache.get(key)
  return fresh(entry, PAGE_TTL) ? entry.promise : null
}

/** 相册内容变化（下拉刷新、切排序）后丢弃分页缓存 */
function clearAlbumPages() {
  pageCache.clear()
}

function clearAll() {
  albumsCache = null
  Object.keys(accessCache).forEach((key) => delete accessCache[key])
  Object.keys(detailCache).forEach((key) => delete detailCache[key])
  pageCache.clear()
}

module.exports = {
  fetchAlbums,
  peekAlbums,
  prefetchAlbums,
  cacheAlbums,
  prefetchAccess,
  prefetchAccesses,
  fetchAccess,
  prefetchAlbumFirstPage,
  takeAlbumFirstPage,
  prefetchAlbumPage,
  takeAlbumPage,
  clearAlbumPages,
  clearAll
}
