// 小红书 CDN 图片 URL 清洗：剥离时间戳/签名等权限查询参数，保留路径与 ! 图片处理后缀
// 例：https://sns-img.xhscdn.com/abc123!nd_dft_wlteh_webp_3?x-oss-process=xx&sign=yy
//   → https://sns-img.xhscdn.com/abc123!nd_dft_wlteh_webp_3

const SENSITIVE_PARAM_RE = /^(sign|sig|token|timestamp|expires|auth|key|signature|policy|security-token)$/i

export const sanitizeImageUrl = (raw) => {
  const url = String(raw || '').trim()
  if (!url) return ''
  let parsed
  try {
    parsed = new URL(url)
  } catch {
    return url
  }
  // 仅处理 http(s) 绝对地址
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return url
  const kept = []
  for (const [key, value] of parsed.searchParams.entries()) {
    if (!SENSITIVE_PARAM_RE.test(key)) {
      kept.push(`${key}=${value}`)
    }
  }
  const base = `${parsed.protocol}//${parsed.host}${parsed.pathname}`
  return kept.length ? `${base}?${kept.join('&')}` : base
}

// 从用户主页 URL 提取 XHS user_id（path 最后一段），用于增量记录的稳定键
export const extractXhsUserId = (raw) => {
  try {
    const parsed = new URL(String(raw || '').trim())
    const parts = parsed.pathname.split('/').filter(Boolean)
    return parts[parts.length - 1] || ''
  } catch {
    return ''
  }
}

// 判断 URL 是笔记页还是用户主页
export const classifyXhsUrl = (raw) => {
  const url = String(raw || '').trim()
  try {
    const parsed = new URL(url)
    const p = parsed.pathname
    if (p.includes('/user/profile/') || p.includes('/user/')) return 'user'
    if (p.includes('/explore/') || p.includes('/discovery/item/')) return 'note'
  } catch { /* fallthrough */ }
  return ''
}
