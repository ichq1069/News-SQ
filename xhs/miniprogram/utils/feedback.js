// 小程序统一报错 / 快速反馈：自动附带用户、页面、设备和错误上下文，
// 通过独立 wx.request 上报，自身失败不再递归触发 request 包装层。
const { apiBase, version } = require('../config')

const TOKEN_KEY = 'mini_token'
const MAX_PER_SESSION = 40
const DEDUPE_MS = 60000
const MAINT_HITS_KEY = 'mini_maint_hits'
const MAINT_MAX_HITS = 20
// 预期内的业务提示（如未解锁、App 专属、无审核权限）不当作异常上报，避免日志噪音
const EXPECTED_BUSINESS_MESSAGES = [
  '今日尚未解锁该相册',
  '该相册仅限 App 查看',
  '当前账号无审核权限'
]
// 后台统计类请求的网络失败不打扰用户，也不上报
const QUIET_NETWORK_PATHS = ['/tasks/report', '/heartbeat', '/album-stay']

let sentCount = 0
let recent = {}
let networkType = ''
let inited = false
let maintFlushing = false
let lastMaintFlush = 0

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
  const requestPath = String(path || '')
  const message = String((error && error.message) || '')
  if (EXPECTED_BUSINESS_MESSAGES.some((text) => message.indexOf(text) >= 0)) {
    return Promise.resolve(null)
  }
  if (
    error &&
    error.statusCode === 0 &&
    QUIET_NETWORK_PATHS.some((item) => requestPath === item || requestPath.indexOf(item + '?') === 0)
  ) {
    return Promise.resolve(null)
  }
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

function readMaintHits() {
  return safeCall(() => {
    const raw = wx.getStorageSync(MAINT_HITS_KEY)
    return Array.isArray(raw) ? raw : []
  }, [])
}

function writeMaintHits(list) {
  safeCall(() => wx.setStorageSync(MAINT_HITS_KEY, (list || []).slice(-MAINT_MAX_HITS)))
}

// 维护/502/503/504 期间本地记录一次，等后端恢复后通过 feedback 上报给后台统计受影响用户
function recordMaintenanceHit(info) {
  try {
    const page = currentPageInfo()
    const hits = readMaintHits()
    const path = String((info && info.path) || '').slice(0, 160)
    const method = String((info && info.method) || 'GET').slice(0, 8)
    const status = Number((info && info.status) || 0) || 0
    const now = Date.now()
    const last = hits[hits.length - 1]
    if (last && last.path === path && now - Number(last.t || 0) < 5000) return
    hits.push({ t: now, path, method, status, page: String(page.route || '').slice(0, 128) })
    writeMaintHits(hits)
  } catch (e) {
    // ignore
  }
}

function flushMaintenanceHits(force) {
  try {
    const hits = readMaintHits()
    if (!hits.length || maintFlushing) return Promise.resolve(null)
    const now = Date.now()
    if (!force && now - lastMaintFlush < 10000) return Promise.resolve(null)
    const token = safeCall(() => wx.getStorageSync(TOKEN_KEY), '')
    if (!token) return Promise.resolve(null)
    maintFlushing = true
    lastMaintFlush = now
    const page = currentPageInfo()
    const device = deviceInfo()
    const app = safeCall(() => getApp(), null)
    const globalData = (app && app.globalData) || {}
    const payload = {
      type: 'maintenance_hit',
      message: '系统升级维护期间请求失败',
      detail: { hits, count: hits.length },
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
      const done = (ok) => {
        maintFlushing = false
        if (ok) {
          const sent = {}
          hits.forEach((item) => { sent[String(item.t) + '|' + String(item.path)] = 1 })
          const remain = readMaintHits().filter((item) => !sent[String(item.t) + '|' + String(item.path)])
          writeMaintHits(remain)
        }
        resolve(ok || null)
      }
      try {
        wx.request({
          url: apiBase + '/api/wechat/mini/feedback',
          method: 'POST',
          data: payload,
          header: { 'content-type': 'application/json', 'X-Mini-Token': token },
          timeout: 8000,
          success: (res) => done(Boolean(res && res.statusCode >= 200 && res.statusCode < 300)),
          fail: () => done(false)
        })
      } catch (e) {
        done(false)
      }
    })
  } catch (e) {
    maintFlushing = false
    return Promise.resolve(null)
  }
}

module.exports = {
  init,
  report,
  reportRequest,
  submitManual,
  recordMaintenanceHit,
  flushMaintenanceHits,
  errorDetail,
  currentPageInfo
}
