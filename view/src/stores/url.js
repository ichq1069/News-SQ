// 统一拼接站点地址与资源路径：绝对 URL 原样返回，避免 site.url 被错误加到完整链接前
export const resolveImageUrl = (base, url) => {
  if (!url) return ''
  const value = String(url).trim()
  if (/^https?:\/\//i.test(value)) return value
  // 浏览器序列化后曾出现丢失协议冒号的 https//host/path 形态，修复后返回
  if (/^(https?)(\/\/)/i.test(value)) return value.replace(/^(https?)(\/\/)/i, '$1://')
  // 协议相对 //host/path
  if (/^\/\//.test(value)) return `https:${value}`
  const origin = String(base || '').replace(/\/+$/, '')
  const path = value.replace(/^\/+/, '')
  if (!origin) return `/${path}`
  return `${origin}/${path}`
}
