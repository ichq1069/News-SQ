const { request } = require('./api')

const TOKEN_KEY = 'mini_token'
const CACHE_TTL_MS = 5 * 60 * 1000

let cached = false
let cachedToken = ''
let cachedValue = false
let cachedAt = 0
let pending = null

// 当前账号是否审核员：结果按 token 缓存，非审核员页面不再盲调管理接口
function isReviewer(force) {
  const token = wx.getStorageSync(TOKEN_KEY) || ''
  if (!force && cached && cachedToken === token && Date.now() - cachedAt < CACHE_TTL_MS) {
    return Promise.resolve(cachedValue)
  }
  if (pending) return pending
  pending = request('/status', { silent: true })
    .then((data) => {
      cached = true
      cachedToken = wx.getStorageSync(TOKEN_KEY) || ''
      cachedValue = Boolean(data && data.is_reviewer)
      cachedAt = Date.now()
      pending = null
      return cachedValue
    })
    .catch((error) => {
      pending = null
      throw error
    })
  return pending
}

function clearReviewerCache() {
  cached = false
  cachedToken = ''
  cachedValue = false
  cachedAt = 0
  pending = null
}

module.exports = { isReviewer, clearReviewerCache }
