// STB 后端访问 XHS_ALL_IN_ONE（FastAPI）的封装
// 配置：XHS_API_BASE（服务地址）、XHS_SERVICE_TOKEN（服务账号 JWT，优先）
//   或 XHS_SERVICE_USERNAME + XHS_SERVICE_PASSWORD（自动登录并缓存 Token，过期自动刷新一次）
// 前端不直连 XHS 服务；所有请求限速由调用方控制（commit 侧 ≥3s/页）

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

// 单篇笔记详情：返回 normalized note（含 image_urls）
export const resolveNote = ({ account_id, url }) =>
  xhsFetch('/api/xhs/pc/notes/detail', {
    body: { account_id, url },
    timeout: 20000
  })

// 主页单页笔记：返回 { items: NormalizedNote[], next_cursor, has_more }
export const resolveUserPage = ({ account_id, user_url, cursor = '' }) =>
  xhsFetch('/api/xhs/crawl/user-notes-page', {
    body: { account_id, user_url, cursor },
    timeout: 30000
  })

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
