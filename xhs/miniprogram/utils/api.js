const { apiBase, appId } = require('../config')

const TOKEN_KEY = 'mini_token'

function request(path, options = {}) {
  const { method = 'GET', data = {}, auth = true, timeout = 15000 } = options
  return new Promise((resolve, reject) => {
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
        if (res.statusCode >= 200 && res.statusCode < 300) return resolve(res.data)
        if (res.statusCode === 401) wx.removeStorageSync(TOKEN_KEY)
        const detail = res.data && res.data.detail
        const message = (detail && (detail.message || detail)) || '请求失败'
        const error = new Error(typeof message === 'string' ? message : '请求失败')
        error.statusCode = res.statusCode
        reject(error)
      },
      fail: reject
    })
  })
}

function uploadAlbumImage(bindingId, filePath, qq) {
  return new Promise((resolve, reject) => {
    const token = wx.getStorageSync(TOKEN_KEY)
    const header = {}
    if (token) header['X-Mini-Token'] = token
    const formData = {}
    if (qq) formData.qq = qq
    wx.uploadFile({
      url: `${apiBase}/api/wechat/mini/albums/${bindingId}/upload`,
      filePath,
      name: 'file',
      formData,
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
        if (res.statusCode === 401) wx.removeStorageSync(TOKEN_KEY)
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

function updateProfile(nickname) {
  return request('/profile', { method: 'PATCH', data: { nickname } })
}

function login() {
  return new Promise((resolve, reject) => {
    wx.login({
      success: ({ code }) => {
        if (!code) return reject(new Error('获取登录凭证失败'))
        request('/login', { method: 'POST', data: { code, app_id: appId }, auth: false })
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

function subscribe(items, page = '') {
  return request('/subscribe', { method: 'POST', data: { items, page } })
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

function fetchTasks() {
  return request('/tasks')
}

function reportTask(taskId, payload) {
  return request('/tasks/report', { method: 'POST', data: { task_id: taskId, payload: payload || {} } })
}

module.exports = {
  request,
  login,
  subscribe,
  resetSubscribe,
  claimInvite,
  fetchSpendItems,
  spendPoints,
  fetchTasks,
  reportTask,
  uploadAlbumImage,
  uploadProfileAvatar,
  updateProfile,
  TOKEN_KEY
}
