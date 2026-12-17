const { request } = require('./api')
const { appId } = require('../config')

const linkCache = {}

function applyShareMenu(enabled) {
  const menus = ['shareAppMessage', 'shareTimeline']
  try {
    if (enabled) {
      if (!wx.showShareMenu) return
      wx.showShareMenu({
        menus,
        fail: () => {
          try {
            wx.showShareMenu({})
          } catch (error) {
            // 忽略
          }
        }
      })
    } else if (wx.hideShareMenu) {
      wx.hideShareMenu({
        menus,
        fail: () => {
          try {
            wx.hideShareMenu({})
          } catch (error) {
            // 忽略
          }
        }
      })
    }
  } catch (error) {
    // 低版本基础库或部分宿主不支持 menus 参数时忽略
  }
}

function isShareEnabled(config) {
  return !config || config.share_enabled !== false
}

function copyText(value, isLink) {
  const text = String(value || '').trim()
  if (!text) return
  wx.setClipboardData({
    data: text,
    success: () => wx.showToast({ title: isLink ? '链接已复制' : '路径已复制', icon: 'none' })
  })
}

function copyPageLink(pageKey, fallbackPath) {
  const key = String(pageKey || 'home')
  const cached = linkCache[key]
  if (cached) {
    copyText(cached.value, cached.isLink)
    return Promise.resolve(cached)
  }
  const pathFallback = '/' + String(fallbackPath || '').replace(/^\/+/, '')
  return request('/page/link', { data: { page_key: key, app_id: appId } })
    .then((result) => {
      const url = String((result && result.url_link) || '').trim()
      const rawPath = String((result && result.path) || fallbackPath || '').replace(/^\/+/, '')
      if (url) {
        const cachedResult = { value: url, isLink: true }
        linkCache[key] = cachedResult
        copyText(url, true)
        return cachedResult
      }
      const value = rawPath ? '/' + rawPath : pathFallback
      copyText(value, false)
      return { value, isLink: false }
    })
    .catch(() => {
      copyText(pathFallback, false)
      return { value: pathFallback, isLink: false }
    })
}

module.exports = {
  applyShareMenu,
  isShareEnabled,
  copyText,
  copyPageLink
}
