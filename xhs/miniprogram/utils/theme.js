const uiTheme = require('./ui-theme')

const KEY = 'theme_mode'
const MODES = ['auto', 'light', 'dark']

function readMode() {
  const value = String(wx.getStorageSync(KEY) || 'auto')
  return MODES.includes(value) ? value : 'auto'
}

function systemTheme() {
  try {
    if (wx.getAppBaseInfo) {
      const info = wx.getAppBaseInfo()
      if (info && info.theme) return info.theme
    }
    const info = wx.getSystemInfoSync()
    return info && info.theme === 'dark' ? 'dark' : 'light'
  } catch (error) {
    return 'light'
  }
}

function resolve(mode) {
  const current = MODES.includes(mode) ? mode : readMode()
  if (current === 'dark' || current === 'light') return current
  return systemTheme()
}

function initialClass() {
  return resolve(readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
}

function apply(mode) {
  const current = MODES.includes(mode) ? mode : readMode()
  const resolved = resolve(current)
  const dark = resolved === 'dark'
  wx.setNavigationBarColor({
    frontColor: dark ? '#ffffff' : '#000000',
    backgroundColor: dark ? '#000000' : '#F8F8F8'
  })
  if (wx.setBackgroundColor) {
    wx.setBackgroundColor({
      backgroundColor: dark ? '#000000' : '#F8F8F8',
      backgroundColorTop: dark ? '#000000' : '#F8F8F8',
      backgroundColorBottom: dark ? '#000000' : '#F8F8F8'
    })
  }
  const pages = getCurrentPages ? getCurrentPages() : []
  const page = pages[pages.length - 1]
  if (page && page.data && typeof page.setData === 'function') {
    const patch = {}
    if (page.data.themeClass !== undefined) patch.themeClass = dark ? 'theme-dark' : 'theme-light'
    if (page.data.diyThemeClass !== undefined) patch.diyThemeClass = dark ? 'theme-dark' : 'theme-light'
    if (page.data.uiStyle !== undefined) patch.uiStyle = uiTheme.currentStyle()
    if (Object.keys(patch).length) page.setData(patch)
  }
  if (!dark) uiTheme.applyChrome()
  if (page && typeof page.getTabBar === 'function') {
    const tabBar = page.getTabBar()
    if (tabBar) tabBar.setData({ theme: resolved })
  }
  return resolved
}

function setMode(mode) {
  const next = MODES.includes(mode) ? mode : 'auto'
  wx.setStorageSync(KEY, next)
  return apply(next)
}

function label(mode) {
  if (mode === 'light') return '浅色模式'
  if (mode === 'dark') return '深色模式'
  return '跟随系统'
}

function nextMode(mode) {
  const index = MODES.indexOf(mode)
  return MODES[(index + 1) % MODES.length]
}

module.exports = { KEY, MODES, readMode, resolve, initialClass, apply, setMode, label, nextMode }
