// STB 后端访问 XHS_ALL_IN_ONE（FastAPI）的封装
// 配置：XHS_API_BASE（服务地址）、XHS_SERVICE_TOKEN（服务账号 JWT，优先）
//   或 XHS_SERVICE_USERNAME + XHS_SERVICE_PASSWORD（自动登录并缓存 Token，过期自动刷新一次）
// 前端不直连 XHS 服务；所有请求限速由调用方控制（commit 侧 ≥3s/页）

import { isXhsShortUrl, expandXhsShortUrl, classifyXhsUrl } from '../utils/xhsUrl.js'

const apiBase = () => (process.env.XHS_API_BASE || '').trim().replace(/\/+$/, '')
const serviceToken = () => (process.env.XHS_SERVICE_TOKEN || '').trim()
const serviceUser = () => (process.env.XHS_SERVICE_USERNAME || '').trim()
const servicePass = () => (process.env.XHS_SERVICE_PASSWORD || '').trim()

export const xhsConfigured = () => Boolean(apiBase() && (serviceToken() || (serviceUser() && servicePass())))

let cachedToken = null
let tokenExpiresAt = 0

const login = async () => {
  const base = apiBase()
  if (!serviceUser() || !servicePass()) throw new Error('XHS 服务未配置账号密码（XHS_SERVICE_USERNAME/PASSWORD）')
  const resp = await fetch(`${base}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: serviceUser(), password: servicePass() }),
    signal: AbortSignal.timeout(10000)
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) throw new Error(data.detail || `XHS 登录失败 HTTP ${resp.status}`)
  const token = data.access_token || data.token || ''
  if (!token) throw new Error('XHS 登录响应缺少 access_token')
  cachedToken = token
  tokenExpiresAt = Date.now() + 50 * 60 * 1000
  return token
}

const getAuthToken = async () => {
  if (serviceToken()) return serviceToken()
  if (cachedToken && Date.now() < tokenExpiresAt) return cachedToken
  return login()
}

const xhsFetch = async (pathAndQuery, { method = 'POST', body, timeout = 15000, retried = false } = {}) => {
  if (!apiBase()) throw new Error('服务端未配置 XHS 服务地址（XHS_API_BASE）')
  const token = await getAuthToken()
  let resp
  try {
    resp = await fetch(`${apiBase()}${pathAndQuery}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeout)
    })
  } catch (error) {
    if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
      throw new Error('XHS 服务请求超时')
    }
    throw new Error('无法连接 XHS 服务')
  }
  if (resp.status === 401 && !retried) {
    // Token 过期：清缓存重登一次
    cachedToken = null
    tokenExpiresAt = 0
    return xhsFetch(pathAndQuery, { method, body, timeout, retried: true })
  }
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : (Array.isArray(data.detail) ? data.detail.map(d => d.msg || d.msg).join('; ') : '')
    throw new Error(detail || `XHS 服务返回 HTTP ${resp.status}`)
  }
  return data
}

// 审核结果回传 XHS 小程序：STB 审核通过/拒绝后调用，失败由调用方记录日志
export const notifyMiniReview = async ({ album_id, image_id, image_name, status, reason, uploader_email }) => {
  if (!apiBase()) throw new Error('服务端未配置 XHS 服务地址（XHS_API_BASE）')
  const token = (process.env.STB_SERVICE_TOKEN || '').trim()
  if (!token) throw new Error('服务端未配置 STB_SERVICE_TOKEN')
  let resp
  try {
    resp = await fetch(`${apiBase()}/api/wechat/mini/review-callback`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-STB-Service-Token': token
      },
      body: JSON.stringify({ album_id, image_id, image_name, status, reason, uploader_email }),
      signal: AbortSignal.timeout(8000)
    })
  } catch (error) {
    if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
      throw new Error('XHS 审核回调超时')
    }
    throw new Error('无法连接 XHS 服务')
  }
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) throw new Error(data.detail || `XHS 审核回调 HTTP ${resp.status}`)
  return data
}

// 通用 XHS 后端请求（管理端代理使用），自动附带服务账号鉴权
export const xhsRequest = (pathAndQuery, options) => xhsFetch(pathAndQuery, options)

// 短链 expand：若为 xhslink.cn/xhslink.com 短链，先解析出真实 URL 再返回
// 非短链原样返回。返回 { url, kind } 或抛错
export const expandIfNeeded = async (url) => {
  if (!isXhsShortUrl(url)) {
    return { url, kind: classifyXhsUrl(url) || 'note' }
  }
  const result = await expandXhsShortUrl(url)
  if (result.error) throw new Error(result.error)
  return result
}

// 单篇笔记详情：返回 normalized note（含 image_urls）
// 支持短链：先 expand 再调 XHS
export const resolveNote = async ({ account_id, url }) => {
  const { url: realUrl } = await expandIfNeeded(url)
  return xhsFetch('/api/xhs/pc/notes/detail', {
    body: { account_id, url: realUrl },
    timeout: 20000
  })
}

// 主页单页笔记：返回 { items: NormalizedNote[], next_cursor, has_more }
// 支持短链：先 expand 再调 XHS
export const resolveUserPage = async ({ account_id, user_url, cursor = '' }) => {
  const { url: realUrl } = await expandIfNeeded(user_url)
  return xhsFetch('/api/xhs/crawl/user-notes-page', {
    body: { account_id, user_url: realUrl, cursor },
    timeout: 30000
  })
}

// 取服务账号可用的 PC 平台账号 id（XHS 侧绑定的小红书账号）
// 简化：由部署方在 env 指定 XHS_ACCOUNT_ID；未指定时尝试拉取账号列表第一个
let cachedAccountId = null
export const getXhsAccountId = async () => {
  const envId = Number(process.env.XHS_ACCOUNT_ID) || 0
  if (envId > 0) return envId
  if (cachedAccountId) return cachedAccountId
  const data = await xhsFetch('/api/accounts', { method: 'GET' })
  const items = data.items || data || []
  const first = Array.isArray(items) ? items.find(a => a && a.id) : null
  if (!first) throw new Error('XHS 服务无可用平台账号，请先在 XHS 服务端绑定小红书账号')
  cachedAccountId = first.id
  return first.id
}

// 触发 XHS 主动推送：调 XHS 的 push 端点，XHS 爬完后 POST 到 STB receive 端点
// body: { account_id, url, stb_base_url, stb_push_secret, album_name?, incremental? }
// 返回: { pushed, skipped, failed, notes }
export const triggerPush = ({ account_id, url, stb_base_url, stb_push_secret, album_name, incremental }) =>
  xhsFetch('/api/xhs/crawl/push', {
    body: { account_id, url, stb_base_url, stb_push_secret, album_name, incremental },
    timeout: 120000
  })
