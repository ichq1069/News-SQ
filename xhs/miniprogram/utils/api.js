const { apiBase, appId } = require('../config')
const feedback = require('./feedback')

const TOKEN_KEY = 'mini_token'

let authLoginPromise = null

// 单飞登录：并发 401 / 无凭证请求共享同一次重新登录
function ensureAuthLogin() {
  if (!authLoginPromise) {
    authLoginPromise = login().then(
      (result) => {
        authLoginPromise = null
        return result
      },
      (error) => {
        authLoginPromise = null
        throw error
      }
    )
  }
  return authLoginPromise
}

// 把非 2xx 响应统一翻成可读文案：业务错误取 detail.message，网关错误/422 不再只显示“请求失败”
function resolveErrorMessage(statusCode, body) {
  const detail = body && typeof body === 'object' ? body.detail : ''
  if (typeof detail === 'string' && detail) return detail
  if (detail && detail.message) return String(detail.message)
  if (statusCode === 422) return '请求参数异常，请稍后重试'
  if (statusCode === 502 || statusCode === 503 || statusCode === 504) return '系统正在升级维护中，请稍后再试'
  if (statusCode >= 500) return '服务开小差了，请稍后重试'
  return '请求失败'
}

// 网络层错误（连接被中断/超时/DNS）翻成可读文案；原始 errMsg 保留在 err.rawMessage 便于排障
function friendlyNetworkError(raw) {
  const text = String(raw || '')
  if (/ERR_CONNECTION_ABORTED|ERR_CONNECTION_RESET|ERR_CONNECTION_CLOSED|ERR_CONNECTION_REFUSED|ERR_EMPTY_RESPONSE/i.test(text)) {
    return '网络连接被中断，请检查网络后重试'
  }
  if (/timeout|timed out/i.test(text)) return '网络超时，请检查网络后重试'
  if (/ERR_NAME_NOT_RESOLVED|ERR_INTERNET_DISCONNECTED|ERR_NETWORK_CHANGED/i.test(text)) {
    return '网络不可用，请检查网络连接'
  }
  return text || '网络请求失败'
}

function request(path, options = {}) {
  const { method = 'GET', data = {}, auth = true, timeout = 15000, silent = false } = options
  // GET 遇到连接被中断/瞬时失败自动重试一次（微信 Android 上 CDN 边缘偶发 abort）；POST 不自动重试避免重复提交
  const retries = typeof options.retries === 'number' ? Math.max(0, options.retries) : (method === 'GET' ? 1 : 0)
  const send = (retried, attempt = 0) =>
    new Promise((resolve, reject) => {
      const header = { 'content-type': 'application/json' }
      const token = wx.getStorageSync(TOKEN_KEY)
      if (auth && token) header['X-Mini-Token'] = token
      wx.request({
        url: `${apiBase}/api/wechat/mini${path}`,
        method,
        data,
        header,
        timeout,
        success(res) {
          if (res.statusCode >= 200 && res.statusCode < 300) {
            feedback.flushMaintenanceHits()
            return resolve(res.data)
          }
          if (
            res.statusCode === 502 ||
            res.statusCode === 503 ||
            res.statusCode === 504 ||
            (res.data && res.data.maintenance)
          ) {
            feedback.recordMaintenanceHit({ path, method, status: res.statusCode })
          }
          if (res.statusCode === 401) {
            wx.removeStorageSync(TOKEN_KEY)
            if (auth && !retried) {
              ensureAuthLogin()
                .then(() => resolve(send(true)))
                .catch((error) => reject(error))
              return
            }
          }
          const detail = res.data && res.data.detail
          const message = resolveErrorMessage(res.statusCode, res.data)
          const error = new Error(message)
          error.statusCode = res.statusCode
          error.detail = detail
          error.transient = res.statusCode >= 500
          if (!silent && path.indexOf('/feedback') !== 0) {
            feedback.reportRequest(path, method, error, { response: detail })
          }
          reject(error)
        },
        fail(error) {
          const raw = (error && (error.errMsg || error.message)) || '网络请求失败'
          if (attempt < retries) {
            setTimeout(() => resolve(send(retried, attempt + 1)), 400 * (attempt + 1))
            return
          }
          const err = new Error(friendlyNetworkError(raw))
          err.statusCode = 0
          err.transient = true
          err.rawMessage = raw
          if (!silent && path.indexOf('/feedback') !== 0) {
            feedback.reportRequest(path, method, err)
          }
          reject(err)
        }
      })
    })
  // 本地无凭证（首启竞态或被 401 清空）：先完成登录再发请求，避免「缺少小程序登录凭证」
  if (auth && !wx.getStorageSync(TOKEN_KEY)) {
    return ensureAuthLogin().then(() => send(false))
  }
  return send(false)
}

let uploadFileDisabled = false

const BASE64_MAX_LEN = 6 * 1024 * 1024

function isUploadDomainError(error) {
  const message = (error && (error.message || error.errMsg)) || ''
  return message.indexOf('domain list') >= 0 || message.indexOf('not in domain') >= 0
}

function readFileBase64(filePath) {
  return new Promise((resolve, reject) => {
    wx.getFileSystemManager().readFile({
      filePath,
      encoding: 'base64',
      success: (res) => resolve((res && res.data) || ''),
      fail: () => reject(new Error('读取图片失败'))
    })
  })
}

function compressToBase64(filePath, quality) {
  return new Promise((resolve, reject) => {
    if (!wx.compressImage) return reject(new Error('无法压缩图片'))
    wx.compressImage({
      src: filePath,
      quality,
      success: (res) => {
        readFileBase64(res.tempFilePath).then(resolve).catch(reject)
      },
      fail: () => reject(new Error('无法压缩图片'))
    })
  })
}

function encodeAlbumImage(filePath) {
  return readFileBase64(filePath).then((raw) => {
    if (!raw || raw.length <= BASE64_MAX_LEN) return raw
    const qualities = [80, 60, 40]
    let index = 0
    const next = () => {
      if (index >= qualities.length) return Promise.resolve(raw)
      const quality = qualities[index]
      index += 1
      return compressToBase64(filePath, quality)
        .then((compressed) => {
          if (compressed && compressed.length <= BASE64_MAX_LEN) return compressed
          return next()
        })
        .catch(() => next())
    }
    return next()
  })
}

function uploadAlbumImageBase64(bindingId, filePath) {
  return encodeAlbumImage(filePath).then((data) => {
    if (!data) throw new Error('读取图片失败')
    return request(`/albums/${bindingId}/upload-base64`, {
      method: 'POST',
      data: { data, filename: '' },
      timeout: 180000
    })
  })
}

function uploadAlbumImage(bindingId, filePath, retried) {
  if (uploadFileDisabled) {
    return uploadAlbumImageBase64(bindingId, filePath)
  }
  if (!wx.getStorageSync(TOKEN_KEY) && !retried) {
    return ensureAuthLogin().then(() => uploadAlbumImage(bindingId, filePath, true))
  }
  return new Promise((resolve, reject) => {
    const token = wx.getStorageSync(TOKEN_KEY)
    const header = {}
    if (token) header['X-Mini-Token'] = token
    wx.uploadFile({
      url: `${apiBase}/api/wechat/mini/albums/${bindingId}/upload`,
      filePath,
      name: 'file',
      header,
      timeout: 180000,
      success(res) {
        let data = {}
        try {
          data = typeof res.data === 'string' ? JSON.parse(res.data) : res.data || {}
        } catch (error) {
          data = {}
        }
        if (res.statusCode >= 200 && res.statusCode < 300) return resolve(data)
        if (res.statusCode === 401) {
          wx.removeStorageSync(TOKEN_KEY)
          if (!retried) {
            ensureAuthLogin()
              .then(() => resolve(uploadAlbumImage(bindingId, filePath, true)))
              .catch((error) => reject(error))
            return
          }
        }
        const detail = data && data.detail
        const message = (detail && (detail.message || detail)) || '上传失败'
        const error = new Error(typeof message === 'string' ? message : '上传失败')
        error.statusCode = res.statusCode
        reject(error)
      },
      fail(error) {
        const message = (error && (error.errMsg || error.message)) || '上传失败'
        reject(new Error(message))
      }
    })
  }).catch((error) => {
    if (!isUploadDomainError(error)) throw error
    // 未配置 uploadFile 合法域名时，回退到走 request 域名的 base64 上传
    uploadFileDisabled = true
    return uploadAlbumImageBase64(bindingId, filePath)
  })
}

function uploadProfileAvatar(filePath) {
  // wx.uploadFile 需要单独配置 uploadFile 合法域名，走 request 域名上传 base64 更稳
  return new Promise((resolve, reject) => {
    wx.getFileSystemManager().readFile({
      filePath,
      encoding: 'base64',
      success(res) {
        request('/profile/avatar/base64', {
          method: 'POST',
          data: { data: res.data },
          timeout: 30000
        })
          .then(resolve)
          .catch((error) => reject(new Error((error && error.message) || '头像上传失败')))
      },
      fail(error) {
        const message = (error && (error.errMsg || error.message)) || '读取头像失败'
        reject(new Error(message))
      }
    })
  })
}

function uploadProfileBackground(filePath) {
  return new Promise((resolve, reject) => {
    wx.getFileSystemManager().readFile({
      filePath,
      encoding: 'base64',
      success(res) {
        request('/profile/background/base64', {
          method: 'POST',
          data: { data: res.data },
          timeout: 60000
        })
          .then(resolve)
          .catch((error) => reject(new Error((error && error.message) || '背景上传失败')))
      },
      fail(error) {
        const message = (error && (error.errMsg || error.message)) || '读取图片失败'
        reject(new Error(message))
      }
    })
  })
}

function clearProfileBackground() {
  return request('/profile/background', { method: 'DELETE' })
}

function updateProfile(nickname, extra) {
  const data = Object.assign({ nickname }, extra || {})
  return request('/profile', { method: 'PATCH', data })
}

function updateProfileFields(customFields) {
  return request('/profile', { method: 'PATCH', data: { custom_fields: customFields } })
}

function updateProfileCredentials(payload) {
  return request('/profile', { method: 'PATCH', data: payload })
}

function login() {
  return new Promise((resolve, reject) => {
    wx.login({
      success: ({ code }) => {
        if (!code) return reject(new Error('获取登录凭证失败'))
        let scene = ''
        let launchScene = ''
        try {
          const app = getApp()
          const globalData = (app && app.globalData) || {}
          scene = String(globalData.entryScene || '')
          launchScene = String(globalData.launchScene || '')
        } catch (e) { /* noop */ }
        request('/login', { method: 'POST', data: { code, app_id: appId, scene, launch_scene: launchScene }, auth: false })
          .then((data) => {
            wx.setStorageSync(TOKEN_KEY, data.token)
            resolve(data)
          })
          .catch(reject)
      },
      fail: reject
    })
  })
}

function subscribe(items, page = '', buttonKey = '') {
  const data = { items, page }
  if (buttonKey) data.button_key = buttonKey
  return request('/subscribe', { method: 'POST', data })
}

function fetchNotifyBindings() {
  return request('/notify/bindings')
}

function fetchComebackSubscribe() {
  return request('/notify/comeback')
}

function redeemAlbumCode(code) {
  return request('/album-unlock/redeem', { method: 'POST', data: { code } })
}

function resetSubscribe() {
  return request('/subscribe/reset', { method: 'POST' })
}

function claimInvite(inviterUid) {
  return request('/invite/claim', { method: 'POST', data: { inviter_uid: inviterUid } })
}

function fetchSpendItems() {
  return request('/points/spend-items')
}

function spendPoints(itemId, quantity) {
  return request('/points/spend', { method: 'POST', data: { item_id: itemId, quantity } })
}

function switchUserGroup(groupId) {
  return request('/groups/switch', { method: 'POST', data: { group_id: groupId } })
}

function fetchTasks() {
  return request('/tasks')
}

function fetchPointState() {
  return request('/points')
}

function fetchCheckinCalendar(month) {
  const suffix = month ? '?month=' + encodeURIComponent(month) : ''
  return request('/points/calendar' + suffix)
}

function makeupCheckin(date, source, adNonce) {
  return request('/points/checkin/makeup', {
    method: 'POST',
    data: { date, source, ad_nonce: adNonce || '' }
  })
}

function reportTask(taskId, payload) {
  return request('/tasks/report', { method: 'POST', data: { task_id: taskId, payload: payload || {} } })
}

function fetchMedalWall() {
  return request('/medals')
}

function fetchFrameList() {
  return request('/frames')
}

function unlockFrame(frameId) {
  return request('/frames/' + Number(frameId || 0) + '/unlock', { method: 'POST' })
}

function equipFrame(frameId) {
  return request('/frames/equip', { method: 'POST', data: { frame_id: Number(frameId || 0) } })
}

function fetchNotices(params) {
  return request('/notices', { data: params || {} })
}
function fetchNoticeUnread() {
  return request('/notices/unread-count')
}

function fetchNoticePopup(bindingId) {
  const data = {}
  if (bindingId) data.binding_id = bindingId
  return request('/notices/popup', { data })
}

function fetchAlbumNotices(bindingId) {
  return request(`/notices/album/${bindingId}`, { auth: false })
}

function readNotice(noticeId) {
  return request(`/notices/${noticeId}/read`, { method: 'POST' })
}

function dismissNotice(noticeId) {
  return request(`/notices/${noticeId}/dismiss`, { method: 'POST' })
}

function readAllNotices() {
  return request('/notices/read-all', { method: 'POST' })
}

function confirmAppLogin(scene) {
  return request('/login-qrcode/confirm', { method: 'POST', data: { scene } })
}

function createAppLoginQrcode() {
  return request('/login-qrcode/create', { method: 'POST', data: {} })
}

// 只探测远端图片体积（服务端 HEAD），避免为取大小而整包下载原图
function mediaSize(url) {
  return new Promise((resolve) => {
    if (!url) {
      resolve(0)
      return
    }
    wx.request({
      url: `${apiBase}/api/media/size`,
      method: 'GET',
      data: { url },
      timeout: 8000,
      success(res) {
        const size = Number(res && res.data && res.data.size) || 0
        resolve(size > 0 ? size : 0)
      },
      fail() {
        resolve(0)
      }
    })
  })
}


module.exports = {
  request,
  login,
  ensureAuthLogin,
  mediaSize,
  confirmAppLogin,
  createAppLoginQrcode,
  subscribe,
  fetchNotifyBindings,
  fetchComebackSubscribe,
  redeemAlbumCode,
  resetSubscribe,
  claimInvite,
  fetchSpendItems,
  spendPoints,
  fetchTasks,
  fetchPointState,
  fetchCheckinCalendar,
  makeupCheckin,
  reportTask,
  fetchNotices,
  fetchMedalWall,
  fetchFrameList,
  unlockFrame,
  equipFrame,
  fetchNoticeUnread,
  fetchNoticePopup,
  fetchAlbumNotices,
  readNotice,
  dismissNotice,
  readAllNotices,
  switchUserGroup,
  uploadAlbumImage,
  uploadProfileAvatar,
  uploadProfileBackground,
  clearProfileBackground,
  updateProfile,
  updateProfileFields,
  updateProfileCredentials,
  TOKEN_KEY
}
