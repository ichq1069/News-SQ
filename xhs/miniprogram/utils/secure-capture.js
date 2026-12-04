// 敏感页内容防护（全局常驻，页面 onHide 不卸载）：
// 1) setVisualEffectOnCapture(hidden) — 截屏/录屏瞬间隐藏画面（平台增强，非全端保证）
// 2) onUserCaptureScreen — 截屏检测：警告 + 上报
// 3) onScreenRecordingStateChanged — 录屏检测（仅 iOS）：start 遮罩 / stop 恢复
// Android 无录屏监听；截屏无法在小程序内真正阻断。
const { request } = require('./api')
const { appId } = require('../config')

const ALLOWED_KEY = 'capture_allowed'

let enabled = false
let allowed = false
let guarding = false
let recording = false
let lastReportAt = 0

try {
  allowed = wx.getStorageSync(ALLOWED_KEY) === true
} catch (e) { /* noop */ }

function currentPage() {
  try {
    const pages = getCurrentPages()
    if (pages && pages.length) {
      const cur = pages[pages.length - 1]
      return (cur && cur.route) || ''
    }
  } catch (e) { /* noop */ }
  return ''
}

function report(page, kind) {
  const now = Date.now()
  if (now - lastReportAt < 1500) return
  lastReportAt = now
  try {
    request('/capture-report', {
      method: 'POST',
      data: { page: page || '', kind: kind || 'screenshot', ts: now },
      auth: true
    }).catch(() => null)
  } catch (e) { /* noop */ }
}

function showOverlay(reason) {
  try {
    wx.showModal({
      title: '安全提示',
      content: reason === 'recording'
        ? '检测到录屏。画面已进入保护状态，请勿录制、外传本页内容。'
        : '检测到截屏。本页内容受保护，请勿外传、截图或分享给他人。',
      confirmText: '我知道了',
      showCancel: false,
      success: () => { guarding = false },
      fail: () => { guarding = false }
    })
  } catch (e) { /* noop */ }
}

function warn(page, kind) {
  report(page, kind)
  if (guarding) return
  guarding = true
  try {
    console.log('[secure-capture]', kind, Date.now(), page || '')
  } catch (e) { /* noop */ }
  showOverlay(kind === 'recording' ? 'recording' : 'screenshot')
}

function applyVisualEffect(effect) {
  if (typeof wx.setVisualEffectOnCapture !== 'function') return false
  try {
    wx.setVisualEffectOnCapture({
      visualEffect: effect,
      success: () => {
        try {
          console.log('[secure-capture] visualEffect', effect)
        } catch (e) { /* noop */ }
      },
      fail: (err) => {
        try {
          console.log('[secure-capture] visualEffect fail', effect, err && err.errMsg)
        } catch (e) { /* noop */ }
      }
    })
    return true
  } catch (e) {
    return false
  }
}

function onCapture() {
  warn(currentPage(), 'screenshot')
}

function onRecording(state) {
  const st = state === 'start' || state === 'on'
  recording = st
  if (st) {
    applyVisualEffect('hidden')
    warn(currentPage(), 'recording')
  } else {
    applyVisualEffect('hidden')
  }
  try {
    console.log('[secure-capture] recording', state, Date.now())
  } catch (e) { /* noop */ }
}

function enable() {
  if (allowed || enabled) return

  // 全局：截屏/录屏时隐藏画面
  applyVisualEffect('hidden')

  // 截屏检测（全端，能知道截了；拦不住）
  if (typeof wx.onUserCaptureScreen === 'function') {
    try {
      wx.onUserCaptureScreen(onCapture)
      enabled = true
    } catch (e) { /* noop */ }
  } else {
    try {
      console.log('[secure-capture] onUserCaptureScreen unsupported')
    } catch (e) { /* noop */ }
  }

  // 录屏检测：仅 iOS
  if (typeof wx.onScreenRecordingStateChanged === 'function') {
    try {
      wx.onScreenRecordingStateChanged(onRecording)
      enabled = true
    } catch (e) { /* noop */ }
  }

  // 进入时若已在录屏，主动查询一次（仅 iOS）
  if (typeof wx.getScreenRecordingState === 'function') {
    try {
      wx.getScreenRecordingState({
        success: (res) => {
          if (res && (res.state === 'on' || res.state === 'start')) {
            onRecording('start')
          }
        },
        fail: () => { /* noop */ }
      })
    } catch (e) { /* noop */ }
  }

  try {
    console.log('[secure-capture] enabled', Date.now(), {
      visual: typeof wx.setVisualEffectOnCapture === 'function',
      capture: typeof wx.onUserCaptureScreen === 'function',
      record: typeof wx.onScreenRecordingStateChanged === 'function'
    })
  } catch (e) { /* noop */ }
}

function disable() {
  try {
    if (typeof wx.offUserCaptureScreen === 'function') wx.offUserCaptureScreen(onCapture)
  } catch (e) { /* noop */ }
  try {
    if (typeof wx.offScreenRecordingStateChanged === 'function') {
      wx.offScreenRecordingStateChanged(onRecording)
    }
  } catch (e) { /* noop */ }
  applyVisualEffect('none')
  enabled = false
  guarding = false
}

function applyAllowed(next) {
  const value = next === true
  if (value === allowed) return
  allowed = value
  try {
    wx.setStorageSync(ALLOWED_KEY, allowed)
  } catch (e) { /* noop */ }
  if (allowed) {
    disable()
  } else {
    enable()
  }
}

function refresh() {
  return request(`/capture-policy?app_id=${encodeURIComponent(appId || '')}`, { auth: true })
    .then((data) => {
      applyAllowed(!!(data && data.allowed))
      return allowed
    })
    .catch(() => allowed)
}

function isAllowed() {
  return allowed
}

function isEnabled() {
  return enabled
}

function isRecording() {
  return recording
}

module.exports = {
  enable,
  disable,
  refresh,
  isAllowed,
  isEnabled,
  isRecording
}
