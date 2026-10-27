const FAVORITES_KEY = 'mini_favorites'
const HISTORY_KEY = 'mini_history'
const MAX_ITEMS = 30

function readList(key) {
  const value = wx.getStorageSync(key)
  return Array.isArray(value) ? value : []
}

function writeList(key, items) {
  wx.setStorageSync(key, items.slice(0, MAX_ITEMS))
}

function albumKey(album) {
  return Number(album.bindingId || album.binding_id || album.id || 0)
}

function toRecord(album) {
  return {
    bindingId: albumKey(album),
    albumName: album.albumName || album.album_name || '未命名相册',
    updatedAt: Date.now()
  }
}

function recordHistory(album) {
  const record = toRecord(album)
  if (!record.bindingId) return
  const rest = readList(HISTORY_KEY).filter((item) => albumKey(item) !== record.bindingId)
  writeList(HISTORY_KEY, [record].concat(rest))
}

function readHistory() {
  return readList(HISTORY_KEY)
}

function clearHistory() {
  wx.removeStorageSync(HISTORY_KEY)
}

function readFavorites() {
  return readList(FAVORITES_KEY)
}

function isFavorite(bindingId) {
  return readList(FAVORITES_KEY).some((item) => albumKey(item) === Number(bindingId))
}

function toggleFavorite(album) {
  const record = toRecord(album)
  if (!record.bindingId) return false
  const current = readList(FAVORITES_KEY)
  const exists = current.some((item) => albumKey(item) === record.bindingId)
  if (exists) {
    writeList(FAVORITES_KEY, current.filter((item) => albumKey(item) !== record.bindingId))
    return false
  }
  writeList(FAVORITES_KEY, [record].concat(current))
  return true
}

module.exports = {
  recordHistory,
  readHistory,
  clearHistory,
  readFavorites,
  isFavorite,
  toggleFavorite
}
