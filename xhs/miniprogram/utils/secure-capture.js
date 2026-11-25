// 敏感页截屏防护：微信小程序无官方「禁止截屏」API。
// App 级常驻监听（页面 onHide 不卸载，避免截屏瞬间先 hide 导致丢事件）。
// 检测到截屏：控制台日志 + 弹窗示警 + 上报服务端留痕。
const { request } = require('./api')

let enabled = false
let guarding = false
let lastReportAt = 0

function report(page) {
  const now = Date.now()
  if (now - lastReportAt < 1500) return
  lastReportAt = now
  try {
    request('/capture-report', {
      method: 'POST',
      data: { page: page || '', ts: now },
      auth: true
    }).catch(() => null)
  } catch (e) { /* noop */ }
}

function warn(page) {
  report(page)
  if (guarding) return
  guarding = true
  try {
    console.log('[secure-capture] detected', Date.now(), page || '')
  } catch (e) { /* noop */ }
  wx.showModal({
    title: '安全提示',
    content: '检测到截屏。本页内容受保护，请勿外传、截图或分享给他人。',
    confirmText: '我知道了',
    showCancel: false,
    success: () => {
      guarding = false
    },
    fail: () => {
      guarding = false
    }
  })
}

function onCapture() {
  let page = ''
  try {
    const pages = getCurrentPages()
    if (pages && pages.length) {
      const cur = pages[pages.length - 1]
      page = (cur && cur.route) || ''
    }
  } catch (e) { /* noop */ }
  warn(page)
}

function enable() {
  if (enabled) return
  if (typeof wx.onUserCaptureScreen !== 'function') {
    try {
      console.log('[secure-capture] API unsupported', wx.canIUse && wx.canIUse('onUserCaptureScreen'))
    } catch (e) { /* noop */ }
    return
  }
  wx.onUserCaptureScreen(onCapture)
  enabled = true
  try {
    console.log('[secure-capture] enabled', Date.now())
  } catch (e) { /* noop */ }
}

// App 生命周期内不卸载；页面层不再调用 disable
function disable() {
  /* intentionally no-op: keep listener for whole session */
}

function isEnabled() {
  return enabled
}

module.exports = {
  enable,
  disable,
  isEnabled
}
