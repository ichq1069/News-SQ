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

module.exports = { request, login, subscribe, TOKEN_KEY }
