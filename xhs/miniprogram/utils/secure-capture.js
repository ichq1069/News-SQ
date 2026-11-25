// 敏感页截屏防护：微信小程序无官方「禁止截屏」API，
// 统一走 onUserCaptureScreen 检测 + 金融级弹窗示警（iOS 无法阻断时同样生效）。
let enabled = false
let guarding = false

function warn() {
  if (guarding) return
  guarding = true
  try {
    console.log('[secure-capture] detected', Date.now())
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
  warn()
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

function disable() {
  if (!enabled) return
  if (typeof wx.offUserCaptureScreen === 'function') {
    wx.offUserCaptureScreen(onCapture)
  }
  enabled = false
  guarding = false
}

module.exports = {
  enable,
  disable
}
