// 小红书 CDN 图片 URL 清洗：剥离时间戳/签名等权限查询参数，保留路径与 ! 图片处理后缀
// 例：https://sns-img.xhscdn.com/abc123!nd_dft_wlteh_webp_3?x-oss-process=xx&sign=yy
//   → https://sns-img.xhscdn.com/abc123!nd_dft_wlteh_webp_3

const SENSITIVE_PARAM_RE = /^(sign|sig|token|timestamp|expires|auth|key|signature|policy|security-token)$/i

// XHS 图片品类目录：ci.xiaohongshu.com 需完整品类目录才能取到原图。
//   notes_pre_post/<id>、note_pre_post_uhdr/<id>、spectrum/<id>
// 只拼 /<id>（裸 token）会 404，必须从原始签名 URL 保留品类目录段。
const XHS_CATEGORY_SEGMENTS = ['notes_pre_post', 'note_pre_post_uhdr', 'spectrum']
// 签名 URL（sns-webpic-qc.xhscdn.com/日期/hash/notes_pre_post/{id}）会过期，
// 提取品类段可拼接为无签名的 ci.xiaohongshu.com 直连形式（实测 200 可访问）
const XHS_CDN_SEGMENT_RE = new RegExp(`/(${XHS_CATEGORY_SEGMENTS.join('|')})/([A-Za-z0-9]+(?:![^/?#]*)?)`)
const XHS_CDN_HOST_RE = /(^|\.)xhscdn\.com$|(^|\.)xiaohongshu\.com$/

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
  const query = kept.length ? `?${kept.join('&')}` : ''
  // XHS CDN 规范化：路径含 notes_pre_post 段时重写为 ci.xiaohongshu.com 直连
  const segment = parsed.pathname.match(XHS_CDN_SEGMENT_RE)
  if (segment && XHS_CDN_HOST_RE.test(parsed.hostname)) {
    return `https://ci.xiaohongshu.com${segment[0]}${query}`
  }
  const base = `${parsed.protocol}//${parsed.host}${parsed.pathname}`
  return query ? `${base}${query}` : base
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

// 短链域名识别：xhslink.cn / xhslink.com（App 分享产出）
const SHORT_DOMAINS = new Set(['xhslink.cn', 'xhslink.com'])
export const isXhsShortUrl = (raw) => {
  try {
    const parsed = new URL(String(raw || '').trim())
    return SHORT_DOMAINS.has(parsed.hostname)
  } catch { return false }
}

// 从短链重定向后的 HTML 中提取真实笔记/主页 URL
// 目标形如 https://www.xiaohongshu.com/explore/{note_id}?... 或 /user/profile/{user_id}?...
// 兼容：重定向到登录页时，真实 URL 在 redirectPath 查询参数中（URL 编码）
export const extractXhsShareUrl = (html) => {
  const text = String(html || '')
  // 优先 explore（笔记）
  const explore = text.match(/https?:\/\/(?:www\.)?xiaohongshu\.com\/explore\/[A-Za-z0-9]+[^"'\s<>]*/)
  if (explore) return explore[0]
  // 其次 user/profile（主页）
  const profile = text.match(/https?:\/\/(?:www\.)?xiaohongshu\.com\/user\/profile\/[A-Za-z0-9]+[^"'\s<>]*/)
  if (profile) return profile[0]
  // discovery/item 兜底（旧版笔记页）
  const discovery = text.match(/https?:\/\/(?:www\.)?xiaohongshu\.com\/discovery\/item\/[A-Za-z0-9]+[^"'\s<>]*/)
  if (discovery) return discovery[0]
  // 登录重定向：redirectPath 参数中携带真实 URL（需解码）
  const redirect = text.match(/redirectPath=([^&"'\s<>]+)/)
  if (redirect) {
    try {
      const decoded = decodeURIComponent(redirect[1])
      const inner = decoded.match(/https?:\/\/(?:www\.)?xiaohongshu\.com\/(explore|user\/profile|discovery\/item)\/[A-Za-z0-9]+[^"'\s<>]*/)
      if (inner) return inner[0]
    } catch { /* fallthrough */ }
  }
  return ''
}

// 短链 expand：跟随重定向拿到最终页面，提取真实 URL
// 兼容两种情况：
//   1. 重定向后直接落到 explore/discovery/user 页面（HTML 或 final URL 含真实链接）
//   2. 重定向到登录页，真实 URL 在 final URL 的 redirectPath 查询参数中（URL 编码）
// 返回 { url, kind }；失败返回 { url: '', error: '...' }
export const expandXhsShortUrl = async (raw) => {
  const input = String(raw || '').trim()
  let resp
  try {
    resp = await fetch(input, {
      redirect: 'follow',
      signal: AbortSignal.timeout(8000),
      headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' }
    })
  } catch (e) {
    const msg = (e?.name === 'TimeoutError' || e?.name === 'AbortError')
      ? '短链解析超时，请直接使用完整链接'
      : '短链解析失败，请直接使用完整链接'
    return { url: '', error: msg }
  }

  // 1) 先从最终 URL 提取（登录重定向时 redirectPath 在查询参数里）
  const finalUrl = resp.url || ''
  const fromFinal = extractRealUrlFromText(finalUrl)
  if (fromFinal) return { url: fromFinal, kind: classifyXhsUrl(fromFinal) || 'note' }

  // 2) 再从 HTML body 提取
  const html = await resp.text().catch(() => '')
  const fromHtml = extractXhsShareUrl(html)
  if (fromHtml) return { url: fromHtml, kind: classifyXhsUrl(fromHtml) || 'note' }

  return { url: '', error: '短链未指向有效的小红书页面' }
}

// 从任意文本（URL 或 HTML）中提取真实 xiaohongshu 链接
// 支持 redirectPath 参数解码
const extractRealUrlFromText = (text) => {
  if (!text) return ''
  // 直接包含真实链接
  const direct = extractXhsShareUrl(text)
  if (direct) return direct
  // redirectPath 参数（URL 编码）
  const m = text.match(/redirectPath=([^&"'\s<>]+)/)
  if (m) {
    try {
      const decoded = decodeURIComponent(m[1])
      const inner = extractXhsShareUrl(decoded)
      if (inner) return inner
    } catch { /* fallthrough */ }
  }
  return ''
}

// 小红书图片唯一标识：notes_pre_post/{id}、note_pre_post_uhdr/{id} 或 spectrum/{id}
// 该 id 与 CDN 域名无关，可据此重建原图地址
export const extractXhsImageId = (raw) => {
  const url = String(raw || '').trim()
  if (!url) return ''
  try {
    const parsed = new URL(url)
    const match = parsed.pathname.match(/\/(?:notes_pre_post|note_pre_post_uhdr|spectrum)\/([A-Za-z0-9]+)/)
    if (match) return match[1]
    const segment = parsed.pathname.replace(/\/+$/, '').split('/').pop().split('!')[0]
    if (/^1040g[A-Za-z0-9]{11,}$/.test(segment)) return segment
  } catch { /* ignore */ }
  return ''
}

// ci.xiaohongshu.com 裸 token（/<id>）会 404，真实原图在特定品类目录下。
// 对历史已存的裸 token 链接，下载时按下列前缀逐个探测，取第一个可用者。
const XHS_CI_BARE_RE = /^https:\/\/ci\.xiaohongshu\.com\/([A-Za-z0-9]{16,80})(?:\?.*)?$/i
// 探测顺序：优先已验证的 notes_pre_post，其次 spectrum，最后 uhdr。
export const XHS_CI_CATEGORY_PREFIXES = ['notes_pre_post', 'spectrum', 'note_pre_post_uhdr']

// 对裸 token 形态的 ci 链接返回带品类目录的候选下载地址；
// 非裸 token 形态原样返回单元素列表，保持调用方无感。
// 例：https://ci.xiaohongshu.com/1040g...?imageView2/0/q/100!/format/jpg
//   -> [ .../notes_pre_post/1040g...?..., .../spectrum/1040g...?..., ... ]
export const xhsCiCandidates = (raw) => {
  const url = String(raw || '').trim()
  if (!url) return []
  const match = url.match(XHS_CI_BARE_RE)
  if (!match) return [url]
  const token = match[1]
  const queryIndex = url.indexOf('?')
  const query = queryIndex >= 0 ? url.slice(queryIndex) : ''
  return XHS_CI_CATEGORY_PREFIXES.map(
    (prefix) => `https://ci.xiaohongshu.com/${prefix}/${token}${query}`
  )
}
