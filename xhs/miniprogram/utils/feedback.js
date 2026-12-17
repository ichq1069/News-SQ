// 小程序统一报错 / 快速反馈：自动附带用户、页面、设备和错误上下文，
// 通过独立 wx.request 上报，自身失败不再递归触发 request 包装层。
const { apiBase, version } = require('../config')

const TOKEN_KEY = 'mini_token'
const MAX_PER_SESSION = 40
const DEDUPE_MS = 60000

let sentCount = 0
let recent = {}
let networkType = ''
let inited = false

function safeCall(fn, fallback) {
  try {
    return fn()
  } catch (e) {
    return fallback
  }
}

function currentPageInfo() {
  const pages = safeCall(() => getCurrentPages(), []) || []
  const page = pages[pages.length - 1]
  if (!page) return { route: '', options: {}, state: {} }
  const route = String(page.route || '')
  const options = {}
  const rawOptions = page.options || {}
  Object.keys(rawOptions).slice(0, 20).forEach((key) => {
    const value = rawOptions[key]
    options[key] = String(value === undefined || value === null ? '' : value).slice(0, 200)
  })
  const state = {}
  const data = page.data || {}
  const allow = [
    'bindingId', 'albumName', 'tab', 'mode', 'sortField', 'sortDir', 'filterDay', 'filterDayLabel',
    'loading', 'loadingMore', 'listRefreshing', 'error', 'locked', 'hasMore', 'cutoffLabel',
    'validUntil', 'previewOpen', 'previewFailed', 'previewIsThumb', 'total', 'page', 'pageSize'
  ]
  allow.forEach((key) => {
    const value = data[key]
    if (value === undefined || value === null) return
    if (typeof value === 'string') state[key] = value.slice(0, 300)
    else if (typeof value === 'number' || typeof value === 'boolean') state[key] = value
  })
  return { route, options, state }
}

function deviceInfo() {
  return safeCall(() => {
    const sys = wx.getSystemInfoSync ? wx.getSystemInfoSync() : {}
    const device = wx.getDeviceInfo ? wx.getDeviceInfo() : {}
    const model = String(device.model || sys.model || '')
    const system = String(sys.system || device.system || '')
    const wechat = String(sys.version || device.version || '')
    const sdk = String(sys.SDKVersion || '')
    return {
      platform: String(sys.platform || device.platform || ''),
      system: (system + (model ? ' ' + model : '') + (wechat ? ' 微信' + wechat : '') + (sdk ? ' 基础库' + sdk : '')).slice(0, 128)
    }
  }, { platform: '', system: '' })
}

function currentUser() {
  return safeCall(() => {
    const app = getApp()
    const result = (app && app.globalData && app.globalData.loginResult) || {}
    const profile = result.profile || {}
    const uid = String(profile.uid || result.uid || '')
    const id = Number(profile.id || result.user_id || 0) || 0
    const nickname = String(profile.nickname || '')
    if (!uid && !id && !nickname) return null
    return { uid, id, nickname }
  }, null)
}

function errorDetail(error) {
  if (!error) return {}
  if (typeof error === 'string') return { text: error.slice(0, 1500) }
  return {
    name: String(error.name || ''),
    message: String(error.message || error.errMsg || '').slice(0, 800),
    stack: String(error.stack || '').slice(0, 1500),
    statusCode: error.statusCode === undefined ? null : error.statusCode,
    errMsg: String(error.errMsg || '').slice(0, 500)
  }
}

function init() {
  if (inited) return
  inited = true
  try {
    wx.getNetworkType({
      success: (res) => {
        networkType = String((res && res.networkType) || '')
      }
    })
    if (wx.onNetworkStatusChange) {
      wx.onNetworkStatusChange((res) => {
        networkType = String((res && res.networkType) || networkType || '')
      })
    }
  } catch (e) {
    // ignore
  }
}

function report(type, message, detail, extra) {
  try {
    if (!inited) init()
    const page = currentPageInfo()
    const device = deviceInfo()
    const app = safeCall(() => getApp(), null)
    const globalData = (app && app.globalData) || {}
    const errType = String(type || 'error').slice(0, 32)
    const msg = String(message || '').slice(0, 2000)
    const now = Date.now()
    const fp = extra && extra.fingerprint
      ? errType + '|' + page.route + '|' + String(extra.fingerprint).slice(0, 120)
      : errType + '|' + page.route + '|' + msg.slice(0, 120)
    if (recent[fp] && now - recent[fp] < DEDUPE_MS) return Promise.resolve(null)
    recent[fp] = now
    if (Object.keys(recent).length > 120) recent = {}
    if (sentCount >= MAX_PER_SESSION) return Promise.resolve(null)
    sentCount += 1
    const payload = {
      type: errType,
      message: msg,
      detail: detail === undefined ? null : detail,
      page: page.route,
      query: page.options,
      state: page.state,
      scene: String(globalData.entryScene || '').slice(0, 128),
      launch_scene: String(globalData.launchScene || ''),
      app_version: String(version || globalData.appVersion || ''),
      platform: device.platform || '',
      system: device.system || '',
      network: networkType || '',
      client_time: String(now),
      user: currentUser()
    }
    return new Promise((resolve) => {
      const header = { 'content-type': 'application/json' }
      const token = safeCall(() => wx.getStorageSync(TOKEN_KEY), '')
      if (token) header['X-Mini-Token'] = token
      try {
        wx.request({
          url: apiBase + '/api/wechat/mini/feedback',
          method: 'POST',
          data: payload,
          header,
          timeout: 8000,
          success: (res) => resolve((res && res.data) || null),
          fail: () => resolve(null)
        })
      } catch (e) {
        resolve(null)
      }
    })
  } catch (e) {
    return Promise.resolve(null)
  }
}

function reportRequest(path, method, error, extra) {
  const detail = {
    path: String(path || '').slice(0, 200),
    method: String(method || 'GET'),
    statusCode: error && error.statusCode !== undefined ? error.statusCode : null,
    message: String((error && error.message) || '').slice(0, 500),
    raw: String((error && (error.rawMessage || error.errMsg)) || '').slice(0, 500),
    response: extra && extra.response !== undefined ? extra.response : (error && error.detail)
  }
  return report('request_error', detail.message || '请求失败', detail)
}

function submitManual(content, extra) {
  const text = String(content || '').trim()
  if (!text) return Promise.resolve(null)
  return report('manual', text.slice(0, 1000), Object.assign({ source: 'manual' }, extra || {}))
}

module.exports = {
  init,
  report,
  reportRequest,
  submitManual,
  errorDetail,
  currentPageInfo
}
