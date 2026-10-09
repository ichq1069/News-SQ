import { resolveImageUrl } from './url'

// 容灾回退链：原始图片地址 → Telegram 地址 → R2 地址 → 主存储地址（去重，按序取第一个可加载的）
export const buildImageChain = (item, siteUrl) => {
  if (!item) return []
  const candidates = [item.originUrl, item.telegramUrl, item.r2Url, item.url]
  const seen = new Set()
  const chain = []
  for (const raw of candidates) {
    const full = resolveImageUrl(siteUrl, raw)
    if (full && !seen.has(full)) {
      seen.add(full)
      chain.push(full)
    }
  }
  return chain
}

// 图片加载失败时切换到回退链的下一地址；返回 true 表示已切换
export const advanceImageFallback = (event, item, siteUrl) => {
  const img = event?.target
  if (!img || !item) return false
  const chain = buildImageChain(item, siteUrl)
  const current = img.getAttribute('data-fb-index')
  const idx = current === null ? chain.indexOf(img.src) : Number(current)
  const next = (Number.isNaN(idx) || idx < 0 ? 0 : idx) + 1
  if (next >= chain.length || chain[next] === img.src) return false
  img.setAttribute('data-fb-index', String(next))
  img.src = chain[next]
  return true
}

// 存储位置标记：主存储 + 镜像副本 + 网页来源
export const storageBadges = (item) => {
  if (!item) return []
  const typeLabel = {
    local: '本地', oss: 'OSS', cos: 'COS', s3: 'S3', r2: 'R2', qiniu: '七牛',
    upyun: '又拍', sftp: 'SFTP', ftp: 'FTP', webdav: 'WebDAV',
    telegram: 'Tele', github: 'GitHub', notion: 'Notion'
  }
  const badges = []
  const main = item.type
  if (main) badges.push({ key: 'main', label: typeLabel[main] || main, color: 'blue' })
  if (item.r2Url && main !== 'r2') badges.push({ key: 'r2m', label: 'R2副本', color: 'geekblue' })
  if (item.telegramUrl && main !== 'telegram') badges.push({ key: 'telm', label: 'Tele副本', color: 'purple' })
  if (item.sourcePageUrl) badges.push({ key: 'web', label: '网页', color: 'green' })
  return badges
}
