// 服务端访问云端（r2-down）API 的封装
// 适配新版响应 { success, data }、status.items（兼容 tasks）、md5/sha1/sha256 字段
// 密钥仅来自服务端环境变量，不经过任何持久化存储

const cloudBase = () => (process.env.CLOUD_IMPORT_BASE || 'https://r2-down.wo58.cn').replace(/\/+$/, '')
const cloudSecret = () => (process.env.CLOUD_IMPORT_SECRET || '').trim()

export const cloudEnabled = () => Boolean(cloudSecret())

const cloudFetch = async (pathAndQuery, { timeout = 15000, method = 'GET', body } = {}) => {
  if (!cloudEnabled()) throw new Error('服务端未配置云端密钥（CLOUD_IMPORT_SECRET）')
  const url = `${cloudBase()}${pathAndQuery}${pathAndQuery.includes('?') ? '&' : '?'}secret=${encodeURIComponent(cloudSecret())}`
  let resp
  try {
    resp = await fetch(url, {
      method,
      signal: AbortSignal.timeout(timeout),
      ...(body !== undefined
        ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
        : {}),
    })
  } catch (error) {
    if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
      throw new Error('云端请求超时')
    }
    throw new Error('无法连接云端服务')
  }
  const raw = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    const msg = (raw && (raw.error || raw.message)) || `云端服务返回 HTTP ${resp.status}`
    throw new Error(msg)
  }
  // 新版 { success, data }；旧版直接业务字段
  if (raw && typeof raw === 'object' && 'success' in raw) {
    if (raw.success === false) throw new Error(raw.error || '云端返回失败')
    return raw.data && typeof raw.data === 'object' ? raw.data : {}
  }
  return raw || {}
}

// 查询批次进度：统一 tasks/items 两种键，附带 progress/status/file_size/md5/sha1/sha256
export const cloudStatus = async (batchId) => {
  console.log(`[cloudApi] status batch_id=${batchId}`)
  const data = await cloudFetch(`/api/status?batch_id=${encodeURIComponent(batchId)}`)
  if (!Array.isArray(data.tasks) && Array.isArray(data.items)) {
    data.tasks = data.items
  }
  if (!Array.isArray(data.items) && Array.isArray(data.tasks)) {
    data.items = data.tasks
  }
  return data
}

// 按来源直链查询云端存储状态（含 file_size/md5/sha1/sha256）
export const cloudQuery = (originUrl) =>
  cloudFetch(`/api/query?url=${encodeURIComponent(originUrl)}`, { timeout: 20000 })

// 按 hash 查重（md5/sha1/sha256 任一）
export const cloudHashQuery = ({ md5 = '', sha1 = '', sha256 = '' } = {}) => {
  const params = new URLSearchParams()
  if (sha256) params.set('sha256', sha256)
  if (md5) params.set('md5', md5)
  if (sha1) params.set('sha1', sha1)
  return cloudFetch(`/api/hash?${params.toString()}`, { timeout: 20000 })
}

// 批次全部 hash（唯一性核对/查重）
export const cloudBatchHashes = (batchId) =>
  cloudFetch(`/api/batch-hashes?batch_id=${encodeURIComponent(batchId)}`, { timeout: 20000 })

// 重试批次失败任务
export const cloudRetry = (batchId) =>
  cloudFetch('/api/retry', { method: 'POST', body: { batch_id: batchId } })

// 健康检查
export const cloudHealth = () => cloudFetch('/api/health', { timeout: 10000 })
