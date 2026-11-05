const { request } = require('./api')

const CACHE_KEY = 'ui_theme_v1'
const TTL = 60 * 1000
const FORCE_TTL = 10 * 1000

function readCache() {
  try {
    const cached = wx.getStorageSync(CACHE_KEY)
    if (cached && cached.hash && Date.now() - Number(cached.ts || 0) < TTL) {
      return { enabled: !!cached.enabled, tokens: cached.tokens || {}, hash: cached.hash, ts: Number(cached.ts || 0) }
    }
  } catch (error) { /* noop */ }
  return { enabled: false, tokens: {}, hash: '', ts: 0 }
}

let state = readCache()
let inflight = null

function isDark() {
  const mode = String(wx.getStorageSync('theme_mode') || 'auto')
  if (mode === 'dark') return true
  if (mode === 'light') return false
  try {
    if (wx.getAppBaseInfo) {
      const info = wx.getAppBaseInfo()
      if (info && info.theme) return info.theme === 'dark'
    }
    const info = wx.getSystemInfoSync()
    return !!(info && info.theme === 'dark')
  } catch (error) {
    return false
  }
}

function softColor(hex) {
  const value = String(hex || '').replace('#', '')
  if (value.length !== 6) return 'rgba(24, 120, 243, 0.14)'
  const r = parseInt(value.slice(0, 2), 16)
  const g = parseInt(value.slice(2, 4), 16)
  const b = parseInt(value.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, 0.14)`
}

function styleFrom(tokens) {
  if (!tokens || !tokens.primary) return ''
  const radius = Number(tokens.radius || 24)
  const soft = softColor(tokens.primary)
  return [
    `--primary:${tokens.primary}`,
    `--primary-soft:${soft}`,
    `--bg:${tokens.background}`,
    `--surface:${tokens.surface}`,
    `--surface-2:${tokens.background}`,
    `--card:${tokens.surface}`,
    `--ink:${tokens.ink}`,
    `--ink-2:${tokens.ink}`,
    `--text:${tokens.ink}`,
    `--text-2:${tokens.ink}`,
    `--muted:${tokens.muted}`,
    `--accent:${tokens.primary}`,
    `--accent-soft:${soft}`,
    `--line:${tokens.line}`,
    `--border:${tokens.line}`,
    `--radius-lg:${radius}rpx`,
    `--radius-md:${Math.max(0, radius - 6)}rpx`,
    `--radius-sm:${Math.max(0, radius - 12)}rpx`,
    `--radius:${radius}rpx`,
    `--page-x:${Number(tokens.page_x || 32)}rpx`
  ].join(';')
}

function currentStyle() {
  if (!state.enabled || isDark()) return ''
  return styleFrom(state.tokens)
}

function luminance(hex) {
  const value = String(hex || '').replace('#', '')
  if (value.length !== 6) return 0
  const rgb = [0, 2, 4].map((index) => parseInt(value.slice(index, index + 2), 16) / 255)
  const channels = rgb.map((channel) => (channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4)))
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

function applyChrome() {
  if (!state.enabled || isDark()) return
  const tokens = state.tokens || {}
  try {
    wx.setNavigationBarColor({
      frontColor: luminance(tokens.background) > 0.5 ? '#000000' : '#ffffff',
      backgroundColor: tokens.background
    })
  } catch (error) { /* noop */ }
  try {
    if (wx.setTabBarStyle) {
      wx.setTabBarStyle({
        color: tokens.muted,
        selectedColor: tokens.primary,
        backgroundColor: tokens.surface,
        borderStyle: 'white'
      })
    }
  } catch (error) { /* noop */ }
}

function ensure(force) {
  const age = Date.now() - state.ts
  if (state.hash && age < (force ? FORCE_TTL : TTL)) return Promise.resolve(currentStyle())
  if (inflight) return inflight
  inflight = request('/ui', { auth: false, timeout: 8000 })
    .then((config) => {
      const tokens = (config && config.tokens) || {}
      state = {
        enabled: !!(config && config.enabled),
        tokens,
        hash: String((config && config.hash) || ''),
        ts: Date.now()
      }
      try { wx.setStorageSync(CACHE_KEY, state) } catch (error) { /* noop */ }
      applyChrome()
      return currentStyle()
    })
    .catch(() => currentStyle())
    .then((style) => {
      inflight = null
      return style
    })
  return inflight
}

function currentLoading() {
  const tokens = (state.enabled && state.tokens) || {}
  return {
    style: tokens.loading_style || 'spinner'
  }
}

module.exports = { ensure, currentStyle, applyChrome, styleFrom, currentLoading }
