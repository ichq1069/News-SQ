// 服务端访问云端（r2-down）API 的封装：等待云端批次完成与批次查询使用
// 密钥仅来自服务端环境变量，不经过任何持久化存储

const cloudBase = () => (process.env.CLOUD_IMPORT_BASE || 'https://r2-down.wo58.cn').replace(/\/+$/, '')
const cloudSecret = () => (process.env.CLOUD_IMPORT_SECRET || '').trim()

export const cloudEnabled = () => Boolean(cloudSecret())

const cloudFetch = async (pathAndQuery, { timeout = 15000 } = {}) => {
  if (!cloudEnabled()) throw new Error('服务端未配置云端密钥（CLOUD_IMPORT_SECRET）')
  const url = `${cloudBase()}${pathAndQuery}${pathAndQuery.includes('?') ? '&' : '?'}secret=${encodeURIComponent(cloudSecret())}`
  let resp
  try {
    resp = await fetch(url, { signal: AbortSignal.timeout(timeout) })
  } catch (error) {
    if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
      throw new Error('云端请求超时')
    }
    throw new Error('无法连接云端服务')
  }
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) throw new Error(data.error || `云端服务返回 HTTP ${resp.status}`)
  return data
}

// 查询批次进度：返回 { total, completed, pending, failed, tasks }
export const cloudStatus = (batchId) =>
  cloudFetch(`/api/status?batch_id=${encodeURIComponent(batchId)}`)

// 按来源直链查询云端存储状态（预留：链接解析仍在浏览器侧完成）
export const cloudQuery = (originUrl) =>
  cloudFetch(`/api/query?url=${encodeURIComponent(originUrl)}`, { timeout: 20000 })
