import express from 'express'
import path from 'path'
import fs from 'fs/promises'
import { createWriteStream, existsSync } from 'fs'
import { Readable } from 'stream'
import os from 'os'
import { createHash } from 'crypto'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { checkDailyLimit } from '../middleware/checkDailyLimit.js'
import { Config } from '../models/Config.js'
import { Image } from '../models/Image.js'
import { Album } from '../models/Album.js'
import { User } from '../models/User.js'
import { ImportTask } from '../models/ImportTask.js'
import { LinkEntry } from '../models/LinkEntry.js'
import { resolveStorage } from '../utils/storage.js'
import { calculateMD5, calculateSHA1 } from '../utils/hash.js'
import { getVideoMeta } from '../utils/videoMeta.js'
import { uploadImageToStorage, pushFileToStorage, generateFileName, pushImageMirrors, pushCloudImageMirrors } from './images.js'
import { cookieHeaderForUrl } from '../services/googleAuth.js'
import { cloudEnabled, cloudQuery, cloudStatus } from '../services/cloudApi.js'
import { xhsConfigured, resolveNote, resolveUserPage, getXhsAccountId, triggerPush, expandIfNeeded } from '../services/xhsClient.js'
import { sanitizeImageUrl, extractXhsUserId, extractXhsImageId, classifyXhsUrl } from '../utils/xhsUrl.js'
import { sanitizeTags } from '../utils/tags.js'
import { XhsImportRecord } from '../models/XhsImportRecord.js'
import { XhsReceiveRecord } from '../models/XhsReceiveRecord.js'

const router = express.Router()

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'

const guessPlatform = (raw) => {
  const lower = String(raw || '').toLowerCase()
  const host = (() => {
    try { return new URL(raw).host.toLowerCase() } catch { return '' }
  })()
  if (host.includes('douyin') || lower.includes('iesdouyin')) return 'douyin'
  if (host.includes('kuaishou') || lower.includes('ksurl')) return 'kuaishou'
  if (host.includes('xiaohongshu') || host.includes('xhslink')) return 'xhs'
  if (host.includes('bilibili') || host.includes('b23.tv')) return 'bilibili'
  if (host.includes('weibo')) return 'weibo'
  if (host.includes('ixigua') || host.includes('toutiao')) return 'toutiao'
  if (host.includes('pipix')) return 'pipix'
  if (host.includes('huoshan')) return 'huoshan'
  if (host.includes('zhihu')) return 'zhihu'
  if (host.includes('shipinhao')) return 'shipinhao'
  if (host.includes('qq.com') || host.includes('weixin')) return 'weixin'
  if (host.includes('youtube')) return 'youtube'
  if (host.includes('tiktok')) return 'tiktok'
  return host || 'other'
}

const normalizeResult = (data, shareUrl) => {
  // 上游响应可能带 {code,data,msg} 包装层
  const payload = (data && typeof data.data === 'object' && data.data !== null) ? data.data : data
  const rawCover = payload.cover_url || payload.coverUrl || ''
  const rawImages = (Array.isArray(payload.images) ? payload.images : [])
    .map(i => (typeof i === 'string' ? i : (i?.url || i?.src || '')))
    .filter(Boolean)
  return {
    platform: guessPlatform(shareUrl),
    title: payload.title || '',
    author: typeof payload.author === 'object'
      ? (payload.author?.nickname || payload.author?.name || '')
      : (payload.author || ''),
    videoUrl: payload.video_url || payload.videoUrl || '',
    coverUrl: rawCover ? xhsImageToDirect(rawCover) : '',
    coverOrigin: rawCover || '',
    images: rawImages.map(xhsImageToDirect),
    origins: rawImages,
    musicUrl: payload.music_url || ''
  }
}

export const getParseBase = async () => {
  const config = await Config.findOne()
  const base = config?.parse?.baseUrl || process.env.PARSE_BASE_URL || ''
  return { config, base: String(base).replace(/\/+$/, '') }
}

// 小红书专用解析接口（独立于通用解析服务，支持 JSON 与表单两种提交格式）
const XHS_API = process.env.XHS_PARSE_API || 'https://jxapi.wo58.cn/xhs'

// 短链展开：跟随重定向取真实 xiaohongshu.com 链接，展开失败时用原链接继续
const expandXhsShortUrl = async (url) => {
  if (!/xhslink\.|link\.xiaohongshu\.com/i.test(url)) return url
  try {
    const resp = await fetch(url, {
      method: 'HEAD',
      redirect: 'follow',
      headers: { 'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15' },
      signal: AbortSignal.timeout(10000)
    })
    const finalUrl = resp.url || ''
    if (finalUrl && finalUrl !== url && /xiaohongshu\.com/i.test(finalUrl)) return finalUrl
  } catch {
    // 展开失败沿用原链接
  }
  return url
}

// 请求小红书专用解析接口：GET query 优先（实测该接口只识别 GET），失败依次回退 JSON POST 与表单 POST
const requestXhsParse = async (url, format, endpoint) => {
  const isJson = format === 'json'
  const isGet = format === 'get'
  const body = isJson ? JSON.stringify({ url }) : new URLSearchParams({ url }).toString()
  try {
    const resp = isGet
      ? await fetch(`${endpoint}${endpoint.includes('?') ? '&' : '?'}url=${encodeURIComponent(url)}`, {
          headers: { 'User-Agent': UA },
          signal: AbortSignal.timeout(25000)
        })
      : await fetch(endpoint, {
          method: 'POST',
          headers: {
            'Content-Type': isJson ? 'application/json; charset=utf-8' : 'application/x-www-form-urlencoded; charset=utf-8'
          },
          body,
          signal: AbortSignal.timeout(25000)
        })
    const text = await resp.text()
    if (resp.status !== 200) {
      return { ok: false, error: `专用解析接口返回 ${resp.status}${text ? `：${text.slice(0, 200)}` : ''}` }
    }
    let json
    try {
      json = JSON.parse(text)
    } catch {
      return { ok: false, error: '专用解析接口返回非标准 JSON' }
    }
    if (json.code !== undefined && Number(json.code) !== 200) {
      return { ok: false, error: json.msg ? `专用解析失败：${json.msg}` : `专用解析返回 code ${json.code}` }
    }
    if (!json.data || typeof json.data !== 'object') {
      return { ok: false, error: json.msg ? `专用解析失败：${json.msg}` : '专用解析无数据，链接可能失效或受平台风控' }
    }
    return { ok: true, json }
  } catch (error) {
    return { ok: false, error: `专用解析请求失败：${error.message}` }
  }
}

const parseJxapiShareUrl = async (shareUrl, endpoint) => {
  const target = String(endpoint || XHS_API).replace(/\/+$/, '')
  const expandedUrl = await expandXhsShortUrl(shareUrl)
  let result = await requestXhsParse(expandedUrl, 'get', target)
  if (!result.ok) {
    // GET 的业务错误最有语义（如“无法解析笔记ID”），POST 回退失败时保留首错
    const firstError = result
    result = await requestXhsParse(expandedUrl, 'json', target)
    if (!result.ok) {
      const fallback = await requestXhsParse(expandedUrl, 'form', target)
      if (fallback.ok) {
        result = fallback
      } else {
        result = firstError
      }
    }
  }
  if (!result.ok) {
    const err = new Error(result.error)
    err.status = 502
    throw err
  }
  const payload = result.json.data
  const rawCover = (Array.isArray(payload.images) && payload.images[0]) || ''
  const rawImages = (Array.isArray(payload.images) ? payload.images : [])
    .map(i => (typeof i === 'string' ? i : (i?.url || i?.src || '')))
    .filter(Boolean)
  const normalized = {
    platform: guessPlatform(shareUrl),
    title: payload.title || '',
    author: (typeof payload.author === 'object' ? payload.author?.name : payload.author) || '',
    videoUrl: payload.url || payload.video || '',
    coverUrl: rawCover ? xhsImageToDirect(rawCover) : '',
    coverOrigin: rawCover || '',
    images: rawImages.map(xhsImageToDirect),
    origins: rawImages,
    musicUrl: ''
  }
  if (!normalized.videoUrl && !normalized.coverUrl && normalized.images.length === 0) {
    const err = new Error('未能解析出媒体内容，请检查链接是否有效')
    err.status = 422
    throw err
  }
  return normalized
}

// 通用解析服务（GET ?url=，Basic 凭据，规则级凭据优先于全局）
const runIchqParse = async (shareUrl, config, fallbackBase, endpoint, credentials) => {
  const base = String(endpoint || fallbackBase || '').replace(/\/+$/, '')
  if (!base) {
    const err = new Error('解析服务未配置')
    err.status = 501
    throw err
  }
  const headers = { 'User-Agent': UA }
  const { username, password } = credentials || config?.parse || {}
  if (username && password) {
    headers.Authorization = 'Basic ' + Buffer.from(`${username}:${password}`).toString('base64')
  }
  let resp
  try {
    resp = await fetch(
      `${base}/video/share/url/parse?url=${encodeURIComponent(shareUrl)}`,
      { headers, signal: AbortSignal.timeout(30000) }
    )
  } catch (error) {
    const err = new Error(`解析服务连接失败：${error.message}`)
    err.status = 502
    throw err
  }
  if (resp.status === 401 || resp.status === 403) {
    const err = new Error('解析服务凭据错误，请联系管理员检查配置')
    err.status = 502
    throw err
  }
  if (!resp.ok) {
    const text = await resp.text().catch(() => '')
    const err = new Error(`解析服务返回 ${resp.status}：${text.slice(0, 200)}`)
    err.status = 502
    throw err
  }
  const data = await resp.json()
  const result = normalizeResult(data, shareUrl)
  if (!result.videoUrl && !result.coverUrl && result.images.length === 0) {
    const err = new Error('未能解析出媒体内容，请检查链接是否有效')
    err.status = 422
    throw err
  }
  return result
}

// 按域名/平台匹配启用中的解析规则（支持逗号分隔 pattern 与 * 通配，按数组顺序）
const matchParseRules = (shareUrl, rules) => {
  if (!Array.isArray(rules) || rules.length === 0) return []
  let host = ''
  try {
    host = new URL(shareUrl).host.toLowerCase()
  } catch {
    return []
  }
  const platform = guessPlatform(shareUrl)
  return rules.filter((rule) => {
    if (!rule || rule.enabled === false) return false
    const patterns = String(rule.pattern || '').toLowerCase().split(',').map(s => s.trim()).filter(Boolean)
    if (patterns.length === 0) return false
    return patterns.some(p => p === '*' || p === platform || (host && host.includes(p)))
  })
}

// 从分享文案中提取链接（优先小红书域名，其次第一个 http(s) 链接）
const extractShareUrl = (text) => {
  const t = String(text || '').trim()
  if (!t) return ''
  if (/^https?:\/\//i.test(t) && !/\s/.test(t)) return t
  const matches = t.match(/https?:\/\/[^\s"'`<>，。！？、；：）】」』]+/gi) || []
  if (matches.length === 0) return t
  const xhs = matches.find(u => /xhslink\.|xiaohongshu\.com/i.test(u))
  return xhs || matches[0]
}

// 小红书 xhscdn 图片转 ci 直链（notes_pre_post 形态）
const xhsImageToDirect = (rawUrl) => {
  try {
    const u = new URL(rawUrl)
    if (u.hostname !== 'xhscdn.com' && !u.hostname.endsWith('.xhscdn.com')) return rawUrl
    const id = u.pathname.replace(/^\/+/, '').split('?')[0].replace(/\.(jpe?g|png|webp|gif)$/i, '')
    if (!/^[0-9a-z]+$/i.test(id)) return rawUrl
    return `https://ci.xiaohongshu.com/notes_pre_post/${id}.jpg`
  } catch {
    return rawUrl
  }
}

// ci 直链 404 时的候选回退：无扩展形态 -> 用户指定裸 id -> 原始 xhscdn 由调用方补充
const xhsFallbackUrl = (url) => {
  try {
    const u = new URL(url)
    if (u.hostname !== 'ci.xiaohongshu.com') return ''
    const m = u.pathname.match(/^\/notes_pre_post\/([^/]+?)(?:\.jpg)?$/)
    if (!m) return ''
    return `https://ci.xiaohongshu.com/notes_pre_post/${m[1]}`
  } catch {
    return ''
  }
}

const xhsBareUrl = (url) => {
  try {
    const u = new URL(url)
    if (u.hostname !== 'ci.xiaohongshu.com') return ''
    const m = u.pathname.match(/^\/notes_pre_post\/([^/]+?)(?:\.jpg)?$/)
    if (!m) return ''
    return `https://ci.xiaohongshu.com/${m[1]}`
  } catch {
    return ''
  }
}

export const parseShareUrl = async (rawInput, config, base) => {
  const shareUrl = extractShareUrl(rawInput)
  if (!shareUrl || !/^https?:\/\//i.test(shareUrl)) {
    const err = new Error('请粘贴 http(s) 分享链接')
    err.status = 400
    throw err
  }
  // 命中自定义规则：按顺序逐条尝试，全部失败才报错
  const rules = matchParseRules(shareUrl, config?.parse?.rules)
  if (rules.length > 0) {
    let lastError = null
    for (const rule of rules) {
      try {
        if (rule.type === 'jxapi') {
          return await parseJxapiShareUrl(shareUrl, rule.endpoint)
        }
        return await runIchqParse(shareUrl, config, base, rule.endpoint, rule)
      } catch (error) {
        if (error.status === 400) throw error
        lastError = error
      }
    }
    throw lastError
  }
  // 未命中规则：内置解析（小红书专用接口 + 通用解析服务）
  if (guessPlatform(shareUrl) === 'xhs') {
    return parseJxapiShareUrl(shareUrl, process.env.XHS_PARSE_API)
  }
  return runIchqParse(shareUrl, config, base)
}

// 解析服务状态（公开：上传区入口显隐用）
router.get('/config', async (req, res) => {
  try {
    const { config, base } = await getParseBase()
    const ruleEnabled = (config?.parse?.rules || []).some(r => r && r.enabled !== false)
    res.json({
      enabled: !!base || ruleEnabled,
      maxVideoSizeMb: config?.parse?.maxVideoSizeMb || 500
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 解析分享链接，返回媒体预览（不落库）
router.post('/', auth, checkDailyLimit, async (req, res) => {
  try {
    const { config, base } = await getParseBase()
    const hasRules = (config?.parse?.rules || []).some(r => r && r.enabled !== false)
    if (!base && !hasRules) {
      return res.status(501).json({ error: '解析服务未配置' })
    }
    const result = await parseShareUrl(req.body?.url, config, base)
    const { origins, coverOrigin, ...publicResult } = result
    res.json(publicResult)
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

// 服务端解析入口：小程序管理员解析链接后存入相册，以及失效图片重新拉取
router.post('/admin/resolve', auth, async (req, res) => {
  try {
    if (req.user?.role !== 'admin') {
      return res.status(403).json({ error: '需要管理员权限' })
    }
    const { config, base } = await getParseBase()
    const hasRules = (config?.parse?.rules || []).some(r => r && r.enabled !== false)
    if (!base && !hasRules) {
      return res.status(501).json({ error: '解析服务未配置' })
    }
    const result = await parseShareUrl(req.body?.url, config, base)
    res.json({
      platform: result.platform,
      title: result.title,
      author: result.author,
      coverUrl: result.coverUrl,
      coverOrigin: result.coverOrigin,
      videoUrl: result.videoUrl,
      images: result.images,
      origins: result.origins
    })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

// 下载到文件（流式，带大小上限）；cookie 供 Google 私有图片等需登录态的下载
const downloadToFile = async (url, destPath, { referer, maxBytes, cookie, timeoutMs }) => {
  let resp
  try {
    resp = await fetch(url, {
      headers: { 'User-Agent': UA, Referer: referer || '', ...(cookie ? { Cookie: cookie } : {}) },
      signal: AbortSignal.timeout(timeoutMs || 120000)
    })
  } catch (error) {
    const wrapped = new Error(`媒体下载失败：${error.message}`)
    wrapped.transient = true
    throw wrapped
  }
  if (!resp.ok) {
    const error = new Error(`媒体下载失败：HTTP ${resp.status}`)
    error.status = resp.status
    throw error
  }
  // 跟踪链接/统计接口常返回 HTML 或 JSON，按要求不计入导入数量，也不重试
  const contentType = String(resp.headers.get('content-type') || '').toLowerCase()
  if (contentType.includes('text/html') || contentType.includes('application/json')) {
    const error = new Error(contentType.includes('text/html') ? '媒体内容为空（返回网页）' : '媒体内容为空（返回 JSON）')
    error.invalidMedia = true
    throw error
  }
  const contentLength = Number(resp.headers.get('content-length') || 0)
  if (maxBytes && contentLength > maxBytes) {
    throw new Error(`文件超过大小上限`)
  }
  await fs.mkdir(path.dirname(destPath), { recursive: true })
  await new Promise((resolve, reject) => {
    const ws = createWriteStream(destPath)
    let received = 0
    const rs = Readable.fromWeb(resp.body)
    rs.on('data', (chunk) => {
      received += chunk.length
      if (maxBytes && received > maxBytes) {
        rs.destroy()
        ws.destroy()
        fs.unlink(destPath).catch(() => {})
        reject(new Error('文件超过大小上限'))
      }
    })
    rs.on('error', (err) => { ws.destroy(); reject(new Error(`媒体下载失败：${err.message}`)) })
    ws.on('error', (err) => { rs.destroy(); reject(err) })
    ws.on('finish', resolve)
    rs.pipe(ws)
  })
  const stat = await fs.stat(destPath)
  if (stat.size === 0) {
    await fs.unlink(destPath).catch(() => {})
    const error = new Error('媒体内容为空（无数据），已忽略')
    error.invalidMedia = true
    throw error
  }
  return stat
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// 超时、连接重置、429/5xx 属于可重试的瞬时错误；403 等鉴权/资源错误直接失败
const isTransientDownloadError = (error) => {
  if (error?.invalidMedia) return false
  if (error?.transient) return true
  const status = Number(error?.status) || 0
  if (status === 408 || status === 429 || status >= 500) return true
  return /timeout|timed out|abort|ECONN|ENOTFOUND|EAI_AGAIN|socket|network|fetch failed/i.test(String(error?.message || ''))
}

// 下载媒体：连续瞬时错误最多重试 3 次；遇 404 依次尝试回退候选
const downloadMedia = async (url, destPath, opts, originUrl) => {
  const attempts = [url]
  const noExt = xhsFallbackUrl(url)
  if (noExt) attempts.push(noExt)
  const bare = xhsBareUrl(url)
  if (bare) attempts.push(bare)
  if (originUrl && originUrl !== url && !attempts.includes(originUrl)) attempts.push(originUrl)
  const maxTries = 3
  let lastError = null
  for (const attempt of attempts) {
    for (let tryIndex = 1; tryIndex <= maxTries; tryIndex += 1) {
      try {
        return await downloadToFile(attempt, destPath, opts)
      } catch (error) {
        lastError = error
        if (error.status === 404) break
        if (!isTransientDownloadError(error) || tryIndex >= maxTries) throw error
        await sleep(tryIndex * 1000)
      }
    }
  }
  throw lastError
}

const mediaExt = (url, contentType, fallback) => {
  try {
    const ext = path.extname(new URL(url).pathname).toLowerCase().slice(1)
    if (/^(jpe?g|png|webp|gif|avif|mp4|mov|webm|m4v)$/.test(ext)) return ext === 'jpeg' ? 'jpg' : ext
  } catch { /* 走 content-type */ }
  const ct = String(contentType || '').toLowerCase()
  if (ct.includes('png')) return 'png'
  if (ct.includes('webp')) return 'webp'
  if (ct.includes('gif')) return 'gif'
  if (ct.includes('mp4')) return 'mp4'
  if (ct.includes('webm')) return 'webm'
  return fallback
}

const sanitizeFilename = (name, fallback) => {
  const cleaned = String(name || '').replace(/[\\/:*?"<>|\r\n]+/g, '_').trim().slice(0, 80)
  return cleaned || fallback
}

// 下载并存入所选媒体
router.post('/store', auth, checkDailyLimit, async (req, res) => {
  const { url, items, albumId, isPublic } = req.body || {}
  try {
    const { config, base } = await getParseBase()
    if (!base) {
      return res.status(501).json({ error: '解析服务未配置' })
    }
    if (!Array.isArray(items) || items.length === 0) {
      return res.status(400).json({ error: '请勾选要存入的媒体' })
    }

    // IP 黑名单（JSON 请求无法走 multipart 中间件，此处等价检查）
    const clientIp = req.body.ip && !String(req.body.ip).includes('127.0.0.1')
      ? String(req.body.ip)
      : (String(req.ip).includes('::1') || String(req.ip).includes('127.0.0.1')
        ? (req.body.ip || req.ip)
        : req.ip)
    const { ip: ipConfig } = config
    if (ipConfig?.enabled && (ipConfig.blacklist || []).includes(clientIp)) {
      return res.status(403).json({ error: 'IP在黑名单中' })
    }

    // 目标相册校验（仅本人相册）
    let album = null
    if (albumId) {
      album = await Album.findOne({ _id: albumId, user: req.user._id })
      if (!album) {
        return res.status(400).json({ error: '目标相册不存在或不属于你' })
      }
    }

    // 重新解析，媒体地址以解析结果为准（不信任前端回传的外链）
    const result = await parseShareUrl(url, config, base)

    const selected = []
    if (items.some(i => i?.type === 'video') && result.videoUrl) {
      selected.push({ type: 'video', index: 0, mediaUrl: result.videoUrl })
    }
    if (items.some(i => i?.type === 'cover') && result.coverUrl) {
      selected.push({ type: 'cover', index: 0, mediaUrl: result.coverUrl, originUrl: result.coverOrigin || result.coverUrl })
    }
    items.filter(i => i?.type === 'image').forEach((i) => {
      const mediaUrl = result.images[Number(i.index)]
      if (mediaUrl) {
        selected.push({
          type: 'image',
          index: Number(i.index),
          mediaUrl,
          originUrl: (Array.isArray(result.origins) && result.origins[Number(i.index)]) || mediaUrl
        })
      }
    })
    if (selected.length === 0) {
      return res.status(400).json({ error: '所选媒体在解析结果中不存在，请重新解析' })
    }

    const { storage, sourceId } = await resolveStorage(req.user, config)
    const uploadPath = 'uploads' + storage.local.path
    const maxVideoBytes = (config.parse?.maxVideoSizeMb || 500) * 1024 * 1024
    const maxImageBytes = config.upload.maxSize * 1024 * 1024
    const publicFlag = String(isPublic ?? 'true').toLowerCase() !== 'false'
    const platform = result.platform

    const succeeded = []
    const failed = []

    const recordCommon = (image) => ({
      _id: image._id,
      url: image.url,
      name: image.name,
      type: image.type,
      source: image.source,
      platform: image.platform
    })

    // 图片类媒体：走与手动上传一致的存储链路
    const storeImageMedia = async (entry) => {
      const tmpPath = path.join(os.tmpdir(), `parse_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`)
      try {
        const stat = await downloadMedia(entry.mediaUrl, tmpPath, { referer: url, maxBytes: maxImageBytes }, entry.originUrl)
        const md5 = await calculateMD5(tmpPath)
        const existing = await Image.findOne({ md5 })
        if (existing) {
          await fs.unlink(tmpPath).catch(() => {})
          return recordCommon(existing)
        }
        const ext = mediaExt(entry.mediaUrl, '', 'jpg')
        const originalname = entry.type === 'cover'
          ? `${sanitizeFilename(result.title, 'cover')}.jpg`
          : `${sanitizeFilename(result.title, 'image')}_${entry.index}.${ext}`
        req.body.ip = clientIp
        req.body.md5 = md5
        req.body.albumId = albumId || undefined
        req.body.isPublic = String(publicFlag)
        const image = await uploadImageToStorage({ path: tmpPath, size: stat.size, originalname }, req, true)
        image.source = 'parse'
        image.platform = platform
        if (entry.originUrl) image.originUrl = entry.originUrl
        image.sourcePageUrl = url
        image.sourcePageTitle = result.title || null
        image.sourceIndex = entry.type === 'image' ? Number(entry.index) : null
        image.sourceImageId = extractXhsImageId(entry.originUrl || entry.mediaUrl) || null
        image.sourceImageCount = Array.isArray(result.images) ? result.images.length : null
        await image.save()
        return recordCommon(image)
      } finally {
        await fs.unlink(tmpPath).catch(() => {})
      }
    }

    // 视频媒体：跳过 sharp 图片管线，直接推送存储并建记录
    const storeVideoMedia = async (entry) => {
      const title = sanitizeFilename(result.title, 'video')
      const fakeExt = mediaExt(entry.mediaUrl, '', 'mp4')
      const originalname = `${title}.${fakeExt}`
      const tmpName = `parse_tmp_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
      const tmpPath = path.join(uploadPath, tmpName)
      let processedPath = ''
      let pushed = false
      try {
        await downloadMedia(entry.mediaUrl, tmpPath, { referer: url, maxBytes: maxVideoBytes, timeoutMs: 600000 }, entry.originUrl)
        const md5 = await calculateMD5(tmpPath)
        const existing = await Image.findOne({ md5 })
        if (existing) {
          await fs.unlink(tmpPath).catch(() => {})
          return recordCommon(existing)
        }
        req.body.md5 = md5
        const sha1 = await calculateSHA1(tmpPath)
        const processedFilename = await generateFileName({ originalname, path: tmpPath }, req, true,
          path.extname(originalname).toLowerCase().slice(1) || undefined)
        processedPath = path.join(uploadPath, processedFilename)
        await fs.rename(tmpPath, processedPath)
        const { url: mediaUrl, filePath } = await pushFileToStorage({
          storage, processedPath, processedFilename, uploadPath, user: req.user
        })
        pushed = true
        const stat = await fs.stat(processedPath)
        // 元数据须在本地中转文件清理前解析
        const videoMeta = await getVideoMeta(processedPath)
        // remote 源清理本地中转文件，local 源保留作为最终文件
        if (storage.type !== 'local') {
          await fs.unlink(processedPath).catch(() => {})
        }
        // 视频记录的缩略图：复用封面（若可下载）
        let thumb = ''
        if (result.coverUrl) {
          try {
            const thumbPath = path.join(uploadPath, `${processedFilename}.cover`)
            await downloadMedia(result.coverUrl, thumbPath, { referer: url, maxBytes: maxImageBytes }, result.coverOrigin)
            const thumbExt = mediaExt(result.coverUrl, '', 'jpg')
            const thumbName = `${processedFilename}.cover.${thumbExt}`
            const thumbDest = path.join(uploadPath, thumbName)
            await fs.rename(thumbPath, thumbDest).catch(() => {})
            const thumbPushed = await pushFileToStorage({
              storage, processedPath: thumbDest, processedFilename: thumbName, uploadPath, user: req.user
            })
            thumb = thumbPushed.url
            if (storage.type !== 'local') {
              await fs.unlink(thumbDest).catch(() => {})
            }
          } catch {
            thumb = ''
          }
        }
        const image = new Image({
          name: originalname,
          filename: processedFilename,
          url: mediaUrl,
          thumb,
          md5,
          sha1,
          safe: 'Pass',
          label: 'Normal',
          type: storage.type,
          storageSourceId: sourceId,
          user: req.user._id,
          isPublic: publicFlag,
          album: album?._id || null,
          width: videoMeta.width,
          height: videoMeta.height,
          date: Date.now(),
          ip: clientIp,
          size: stat?.size ?? 0,
          filePath,
          source: 'parse',
          platform,
          mediaType: 'video',
          duration: videoMeta.duration
        })
        await image.save()
        return recordCommon(image)
      } catch (error) {
        if (!pushed) {
          await fs.unlink(tmpPath).catch(() => {})
          if (processedPath) await fs.unlink(processedPath).catch(() => {})
        }
        throw error
      }
    }

    for (const entry of selected) {
      try {
        const saved = entry.type === 'video'
          ? await storeVideoMedia(entry)
          : await storeImageMedia(entry)
        succeeded.push({ ...saved, mediaType: entry.type })
      } catch (error) {
        failed.push({ type: entry.type, index: entry.index, error: error.message })
      }
    }

    if (succeeded.length === 0 && failed.length > 0) {
      return res.status(400).json({ error: `全部存入失败：${failed[0].error}`, failed })
    }
    res.status(201).json({ succeeded, failed, platform })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

// 网页导入：批量下载所选图片并转存入相册（管理员，重复 md5 跳过并标记）
// Google 图片 CDN 在路径尾部拼尺寸参数（=w226-h319-no），网页上拿到的都是缩略图；
// 统一换成 =s0 取原图，同时保证「检查已导入」与 originUrl 去重两边对同一个形态
export const toOriginalImageUrl = (raw) => {
  const value = String(raw || '')
  if (!/\.googleusercontent\.com\//i.test(value)) return value
  if (!/=[whs]\d+(?:-[a-z0-9]+)*$/i.test(value)) return value
  return value.replace(/=[whs]\d+(?:-[a-z0-9]+)*$/i, '=s0')
}

// 网页导入单张处理：批内去重 → 来源 URL 预查重 → 下载 md5 查重 → 转存 → 来源字段 → 多副本镜像
// 同步导入（/store-urls）与后台任务（runWebImportTask）共用
export const importWebImage = async ({
  imageUrl: rawImageUrl, alt = '', index, sourceUrl, pageSourceTitle = null,
  album, publicFlag, clientIp, maxImageBytes, mirrorStorage, req, seenInBatch, force = false
}) => {
  const imageUrl = toOriginalImageUrl(rawImageUrl)
  if (seenInBatch.has(imageUrl)) {
    return { status: 'skipped', item: { index, url: imageUrl, reason: '本批次内重复' } }
  }
  seenInBatch.add(imageUrl)
  const existingByOrigin = force ? null : await Image.findOne({ originUrl: imageUrl }).select('name thumb url').lean()
  if (existingByOrigin) {
    return {
      status: 'skipped',
      item: {
        index,
        url: imageUrl,
        id: existingByOrigin._id,
        reason: '来源地址已导入过，可查看已有图片确认是否相同',
        existing: { name: existingByOrigin.name || '', thumb: existingByOrigin.thumb || existingByOrigin.url || '' }
      }
    }
  }
  const tmpPath = path.join(os.tmpdir(), `webimp_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`)
  try {
    const cookie = await cookieHeaderForUrl(imageUrl)
    const stat = await downloadMedia(imageUrl, tmpPath, { referer: sourceUrl.href, maxBytes: maxImageBytes, cookie }, imageUrl)
    const md5 = await calculateMD5(tmpPath)
    const existing = await Image.findOne({ md5 }).select('name thumb url').lean()
    if (existing) {
      return {
        status: 'skipped',
        item: {
          index,
          url: imageUrl,
          id: existing._id,
          reason: '已存在相同图片，可查看已有图片确认；如判定不同可强制下载',
          existing: { name: existing.name || '', thumb: existing.thumb || existing.url || '' }
        }
      }
    }
    const ext = mediaExt(imageUrl, '', 'jpg')
    const originalname = `${sanitizeFilename(album.name, 'album')}_${Date.now().toString(36)}_${index + 1}.${ext}`
    const scopedReq = {
      ...req,
      body: {
        ...(req.body || {}),
        ip: clientIp,
        md5,
        albumId: String(album._id),
        isPublic: String(publicFlag)
      }
    }
    delete scopedReq.body.tags
    const saved = await uploadImageToStorage({ path: tmpPath, size: stat.size, originalname }, scopedReq, true)
    const image = typeof saved?.save === 'function' ? saved : await Image.findById(saved._id)
    image.source = 'parse'
    image.platform = 'web_import'
    image.originUrl = imageUrl
    image.sourcePageUrl = sourceUrl.href
    image.sourcePageTitle = pageSourceTitle
    image.originAlt = alt ? String(alt).slice(0, 300) : null
    image.album = album._id
    await image.save()
    // 多副本镜像：R2 / Telegram 追加副本，失败仅记录不阻断导入
    await pushImageMirrors(image, mirrorStorage, req.user)
    await image.save()
    return { status: 'success', item: { index, url: imageUrl, id: image._id, name: image.name } }
  } catch (error) {
    if (error.invalidMedia) {
      return { status: 'ignored', item: { index, url: imageUrl, reason: error.message } }
    }
    return { status: 'failed', item: { index, url: imageUrl, error: error.message } }
  } finally {
    await fs.unlink(tmpPath).catch(() => {})
  }
}

// 批量检查来源 URL 是否已导入（前端勾选界面标记已导入项）
router.post('/check-imported', auth, checkRole(['admin']), async (req, res) => {
  try {
    const inputs = (Array.isArray(req.body?.urls) ? req.body.urls : [])
      .map((u) => String(u))
      .filter((u) => /^https?:\/\//i.test(u))
      .slice(0, 100)
    if (inputs.length === 0) return res.json({ existing: [] })
    // 库里存的是原图形态（toOriginalImageUrl），查询前先归一，回包再还原成前端传来的形态
    const byCanonical = new Map()
    for (const u of inputs) {
      const key = toOriginalImageUrl(u)
      if (!byCanonical.has(key)) byCanonical.set(key, [])
      byCanonical.get(key).push(u)
    }
    const rows = await Image.find({ originUrl: { $in: [...byCanonical.keys()] } }).select('originUrl').lean()
    const existing = new Set()
    for (const row of rows) {
      for (const u of byCanonical.get(row.originUrl) || []) existing.add(u)
    }
    res.json({ existing: [...existing] })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/store-urls', auth, checkRole(['admin']), async (req, res) => {
  const { url, imageUrls, albumId, isPublic, pageTitle } = req.body || {}
  try {
    if (!url || String(url).trim().length === 0) {
      return res.status(400).json({ error: '请提供来源网页地址' })
    }
    let sourceUrl
    try { sourceUrl = new URL(String(url).trim()) } catch {
      return res.status(400).json({ error: '网页地址格式错误' })
    }
    if (!['http:', 'https:'].includes(sourceUrl.protocol)) {
      return res.status(400).json({ error: '仅支持 http/https 网页地址' })
    }
    const list = (Array.isArray(imageUrls) ? imageUrls : [])
      .map((item) => {
        if (typeof item === 'string') return { url: item, alt: '' }
        if (item && typeof item === 'object' && typeof item.url === 'string') {
          return { url: item.url, alt: String(item.alt || '') }
        }
        return null
      })
      .filter((item) => item && /^https?:\/\//i.test(item.url))
    if (list.length === 0) {
      return res.status(400).json({ error: '请选择要导入的图片' })
    }
    if (!albumId) {
      return res.status(400).json({ error: '缺少目标相册' })
    }
    if (!/^[0-9a-fA-F]{24}$/.test(String(albumId))) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }
    const album = await Album.findOne({ _id: albumId, user: req.user._id })
    if (!album) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }

    const config = await Config.findOne()
    const clientIp = req.body.ip && !String(req.body.ip).includes('127.0.0.1')
      ? String(req.body.ip)
      : (String(req.ip).includes('::1') || String(req.ip).includes('127.0.0.1')
        ? (req.body.ip || req.ip)
        : req.ip)
    const { ip: ipConfig } = config
    if (ipConfig?.enabled && (ipConfig.blacklist || []).includes(clientIp)) {
      return res.status(403).json({ error: 'IP在黑名单中' })
    }

    const maxImageBytes = (config.upload?.maxSize || 5) * 1024 * 1024
    const publicFlag = String(isPublic ?? 'true').toLowerCase() !== 'false'
    const pageSourceUrl = sourceUrl.href
    const pageSourceTitle = pageTitle ? String(pageTitle).slice(0, 300) : null
    const { storage: mirrorStorage } = await resolveStorage(req.user, config)
    const succeeded = []
    const skipped = []
    const failed = []
    const ignored = []
    const seenInBatch = new Set()

    for (let i = 0; i < list.length; i++) {
      const { url: imageUrl, alt: imageAlt } = list[i]
      const outcome = await importWebImage({
        imageUrl,
        alt: imageAlt,
        index: i,
        sourceUrl,
        pageSourceTitle,
        album,
        publicFlag,
        clientIp,
        maxImageBytes,
        mirrorStorage,
        req,
        seenInBatch
      })
      if (outcome.status === 'success') succeeded.push(outcome.item)
      else if (outcome.status === 'skipped') skipped.push(outcome.item)
      else if (outcome.status === 'ignored') ignored.push(outcome.item)
      else failed.push(outcome.item)
    }

    res.status(201).json({ succeeded, skipped, failed, ignored })
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// 网页导入后台任务：校验入参后建任务立即返回 taskId，处理过程在后台逐张执行
router.post('/web-import', auth, checkRole(['admin']), async (req, res) => {
  const { url, imageUrls, albumId, isPublic, pageTitle } = req.body || {}
  try {
    if (!url || String(url).trim().length === 0) {
      return res.status(400).json({ error: '请提供来源网页地址' })
    }
    let sourceUrl
    try { sourceUrl = new URL(String(url).trim()) } catch {
      return res.status(400).json({ error: '网页地址格式错误' })
    }
    if (!['http:', 'https:'].includes(sourceUrl.protocol)) {
      return res.status(400).json({ error: '仅支持 http/https 网页地址' })
    }
    const rawList = Array.isArray(imageUrls) ? imageUrls : []
    if (rawList.length > 1000) {
      return res.status(400).json({ error: '单次最多导入 1000 张图片' })
    }
    const list = rawList
      .map((item) => {
        if (typeof item === 'string') return { url: item, alt: '' }
        if (item && typeof item === 'object' && typeof item.url === 'string') {
          return { url: item.url, alt: String(item.alt || '') }
        }
        return null
      })
      .filter((item) => item && /^https?:\/\//i.test(item.url))
    if (list.length === 0) {
      return res.status(400).json({ error: '请选择要导入的图片' })
    }
    if (!albumId || !/^[0-9a-fA-F]{24}$/.test(String(albumId))) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }
    const album = await Album.findOne({ _id: albumId, user: req.user._id })
    if (!album) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }

    const config = await Config.findOne()
    const clientIp = req.body.ip && !String(req.body.ip).includes('127.0.0.1')
      ? String(req.body.ip)
      : (String(req.ip).includes('::1') || String(req.ip).includes('127.0.0.1')
        ? (req.body.ip || req.ip)
        : req.ip)
    const { ip: ipConfig } = config
    if (ipConfig?.enabled && (ipConfig.blacklist || []).includes(clientIp)) {
      return res.status(403).json({ error: 'IP在黑名单中' })
    }

    // 网页导入默认私有，仅显式传 true 时公开
    const publicFlag = String(isPublic ?? 'false').toLowerCase() === 'true'
    const pageSourceUrl = sourceUrl.href
    const pageSourceTitle = pageTitle ? String(pageTitle).slice(0, 300) : null
    const task = new ImportTask({
      name: `网页导入：${pageSourceTitle || sourceUrl.host}`.slice(0, 64),
      type: 'web',
      createdBy: req.user._id,
      links: list.map((item) => item.url),
      meta: {
        sourceUrl: pageSourceUrl,
        pageTitle: pageSourceTitle,
        albumId: String(album._id),
        albumName: album.name,
        isPublic: publicFlag,
        clientIp
      },
      results: list.map((item) => ({ link: item.url, status: 'pending', alt: item.alt || '' })),
      progress: { total: list.length, processed: 0, succeeded: 0, failed: 0, ignored: 0 }
    })
    await task.save()
    // 后台执行（不等待响应）
    runWebImportTask(task._id).catch(({ message }) => console.error('网页导入任务执行失败:', message))
    res.status(201).json({ taskId: task._id, status: task.status, total: list.length })
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// 后台执行网页导入任务：逐张处理并持久化进度，支持取消
export const runWebImportTask = async (taskId) => {
  const task = await ImportTask.findById(taskId)
  if (!task) return
  // 已在启动前被取消的任务不再执行
  if (task.status === 'cancelled') return
  task.status = 'running'
  await task.save()
  try {
    const config = await Config.findOne()
    const meta = task.meta || {}
    const album = await Album.findOne({ _id: meta.albumId, user: task.createdBy })
    if (!album) throw new Error('目标相册不存在或不属于你')
    let sourceUrl
    try { sourceUrl = new URL(meta.sourceUrl) } catch { throw new Error('来源网页地址无效') }
    const creator = await User.findById(task.createdBy)
    if (!creator) throw new Error('未找到执行用户')
    const { storage: mirrorStorage } = await resolveStorage(creator, config)
    const maxImageBytes = (config.upload?.maxSize || 5) * 1024 * 1024
    const taskReq = { user: creator, body: {}, ip: meta.clientIp || '127.0.0.1' }
    const seenInBatch = new Set()

    for (let i = 0; i < task.results.length; i++) {
      // 每张前从库读状态，确保取消操作立即生效
      const fresh = await ImportTask.findById(taskId).select('status').lean()
      if (!fresh || fresh.status === 'cancelled') break
      const entry = task.results[i]
      const force = !!entry.forceRequested
      // 重试场景：已成功/已跳过/已忽略的条目无需再次处理；强制下载的条目不跳过
      if (!force && ['success', 'skipped', 'ignored'].includes(entry.status)) continue
      const outcome = await importWebImage({
        imageUrl: entry.link,
        alt: entry.alt || '',
        index: i,
        sourceUrl,
        pageSourceTitle: meta.pageTitle || null,
        album,
        publicFlag: meta.isPublic !== false,
        clientIp: meta.clientIp || '127.0.0.1',
        maxImageBytes,
        mirrorStorage,
        req: taskReq,
        seenInBatch,
        force
      })
      entry.status = outcome.status
      entry.forceRequested = false
      entry.imageId = outcome.item.id || null
      entry.existingThumb = outcome.item.existing?.thumb || ''
      entry.existingName = outcome.item.existing?.name || ''
      entry.error = outcome.status === 'failed'
        ? outcome.item.error
        : (outcome.status === 'success' ? '' : outcome.item.reason)
      task.progress.processed += 1
      if (outcome.status === 'success') task.progress.succeeded += 1
      else if (outcome.status === 'failed') task.progress.failed += 1
      else if (outcome.status === 'ignored') task.progress.ignored += 1
      await task.save()
    }

    const current = await ImportTask.findById(taskId).select('status').lean()
    if (current?.status !== 'cancelled') {
      // 只要有一张成功即视为完成；全失败才是失败，全部跳过也视为完成
      task.status = task.progress.succeeded > 0 || task.progress.failed === 0 ? 'completed' : 'failed'
    }
    await task.save()
    await writebackLinkEntry(meta, task)
  } catch ({ message }) {
    console.error('网页导入任务失败:', message)
    task.status = 'failed'
    task.meta = { ...(task.meta || {}), error: message }
    await task.save()
  }
}

// 网页导入失败重试：仅重置失败条目并续跑，已成功/已跳过的条目保持不变
router.post('/web-import/:taskId/retry', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.taskId, type: 'web', deletedAt: null })
    if (!task) return res.status(404).json({ error: '任务不存在' })
    if (['running', 'pending'].includes(task.status)) {
      return res.status(409).json({ error: '任务正在执行中，请稍后再试' })
    }
    let pending = 0
    for (const entry of task.results) {
      if (entry.status === 'failed') {
        entry.status = 'pending'
        entry.error = ''
        entry.imageId = null
        pending += 1
      }
    }
    if (pending === 0) {
      return res.json({ taskId: task._id, status: task.status, retried: 0, message: '没有可重试的失败条目' })
    }
    const succeeded = task.results.filter((r) => r.status === 'success').length
    const skipped = task.results.filter((r) => r.status === 'skipped').length
    const ignored = task.results.filter((r) => r.status === 'ignored').length
    task.progress = {
      total: task.results.length,
      processed: succeeded + skipped + ignored,
      succeeded,
      failed: 0,
      ignored
    }
    task.status = 'pending'
    await task.save()
    runWebImportTask(task._id).catch(({ message }) => console.error('网页导入重试失败:', message))
    res.status(202).json({ taskId: task._id, status: 'running', retried: pending })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 网页导入强制重新下载：用户查看已有图片后判定内容不同时，跳过来源 URL 去重重新下载
// （内容 md5 仍会校验，真正相同的内容仍按跳过处理）
router.post('/web-import/:taskId/force/:index', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.taskId, type: 'web', deletedAt: null })
    if (!task) return res.status(404).json({ error: '任务不存在' })
    if (['running', 'pending'].includes(task.status)) {
      return res.status(409).json({ error: '任务正在执行中，请稍后再试' })
    }
    const index = Number(req.params.index)
    const entry = Number.isInteger(index) ? task.results[index] : null
    if (!entry) return res.status(404).json({ error: '条目不存在' })
    if (entry.status !== 'skipped') {
      return res.status(400).json({ error: '仅已跳过的条目可以强制重新下载' })
    }
    entry.status = 'pending'
    entry.forceRequested = true
    entry.error = ''
    entry.imageId = null
    entry.existingThumb = ''
    entry.existingName = ''
    const succeeded = task.results.filter((r) => r.status === 'success').length
    const skipped = task.results.filter((r) => r.status === 'skipped').length
    const ignored = task.results.filter((r) => r.status === 'ignored').length
    task.progress = {
      total: task.results.length,
      processed: succeeded + skipped + ignored,
      succeeded,
      failed: 0,
      ignored
    }
    task.status = 'pending'
    await task.save()
    runWebImportTask(task._id).catch(({ message }) => console.error('网页导入强制下载失败:', message))
    res.status(202).json({ taskId: task._id, status: 'running', index })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 来源页在链接库中时，按成功/失败数量回写已创建/已导入/已部分导入（网页/云端导入共用）
const writebackLinkEntry = async (meta, task) => {
  const linkUrl = String(meta?.linkUrl || meta?.sourceUrl || '').trim()
  if (!linkUrl) return
  const succeeded = task.progress?.succeeded || 0
  const failed = task.progress?.failed || 0
  const skipped = task.results.filter((r) => r.status === 'skipped').length
  const ignored = task.results.filter((r) => r.status === 'ignored').length
  const total = task.results.length || 0
  const effectiveTotal = Math.max(total - ignored, 0)
  const imported = succeeded + skipped
  const status = imported <= 0 ? 'unimported' : (failed > 0 || imported < effectiveTotal) ? 'partial' : 'imported'
  await LinkEntry.updateOne(
    { url: linkUrl },
    { $set: { status, importedCount: imported, failedCount: failed, importedAt: imported > 0 ? new Date() : null } }
  ).catch(() => {})
}

// 云端链接入库单张处理：批内去重 → 来源查重 → 探测下载（只算元数据不入自有存储）→ 直建记录
// 直存建档：把云端返回的 R2 链接直接写入图片记录（不下载文件、不本地算内容哈希）。
// md5/sha1 以链接字符串内容作占位（md5 兼作唯一键兜重），宽高记 0，文件大小取云端 file_size。
export const storeCloudLink = async ({
  r2Url, originUrl = '', alt = '', index, sourceUrl, pageSourceTitle = null,
  album, publicFlag, clientIp, req, seenInBatch, fileSize = 0,
  cloudMd5 = '', cloudSha1 = '', cloudSha256 = '', mirrorStorage = null
}) => {
  if (seenInBatch.has(r2Url)) {
    return { status: 'skipped', item: { index, url: r2Url, reason: '本批次内重复' } }
  }
  seenInBatch.add(r2Url)
  const canonicalOrigin = originUrl ? toOriginalImageUrl(originUrl) : ''
  if (canonicalOrigin) {
    const existingByOrigin = await Image.findOne({ originUrl: canonicalOrigin })
    if (existingByOrigin) {
      return { status: 'skipped', item: { index, url: r2Url, id: existingByOrigin._id, reason: '来源地址已导入过' } }
    }
  }
  try {
    // 优先使用云端内容 md5 做唯一键（跨链接内容查重）；无 hash 时退回链接占位
    const md5 = String(cloudMd5 || '').trim().toLowerCase() || createHash('md5').update(r2Url).digest('hex')
    const existing = await Image.findOne({ md5 })
    if (existing) {
      return { status: 'skipped', item: { index, url: r2Url, id: existing._id, reason: '已存在相同内容' } }
    }
    const sha1 = String(cloudSha1 || '').trim().toLowerCase() || createHash('sha1').update(r2Url).digest('hex')
    const ext = mediaExt(r2Url, null, 'jpg')
    const baseName = (() => {
      try { return path.basename(new URL(r2Url).pathname) } catch { return '' }
    })()
    const displayName = sanitizeFilename(baseName, `cloud_${Date.now().toString(36)}_${index + 1}.${ext}`)
    const image = new Image({
      name: displayName,
      filename: displayName,
      url: r2Url,
      thumb: r2Url,
      md5,
      sha1,
      sha256: String(cloudSha256 || '').trim().toLowerCase(),
      type: 'cloud',
      width: 0,
      height: 0,
      ip: clientIp,
      size: Number(fileSize) || 0,
      filePath: r2Url,
      user: req.user?._id || null,
      album: album._id,
      isPublic: publicFlag,
      status: 'approved',
      source: 'parse',
      platform: 'cloud_import',
      originUrl: canonicalOrigin || null,
      sourcePageUrl: sourceUrl.href,
      sourcePageTitle: pageSourceTitle,
      sourceIndex: Number.isInteger(index) ? index : null,
      sourceImageId: extractXhsImageId(canonicalOrigin || r2Url) || null,
      originAlt: alt ? String(alt).slice(0, 300) : null,
      mediaType: 'image'
    })
    await image.save()
    // 云端图片无本地文件：按 R2 公网 URL 直推 Telegram 镜像（失败仅记录不阻断）
    if (mirrorStorage) {
      if (mirrorStorage.type === 'r2') {
        image.r2Url = image.url
        image.r2Key = null
      }
      await pushCloudImageMirrors(image, mirrorStorage, req.user)
    }
    return { status: 'success', item: { index, url: r2Url, id: image._id, name: image.name } }
  } catch (error) {
    // 重复键（md5 已存在）判为跳过而非失败：并发导入时 findOne 与 save 之间可能竞态，
    // 且 driver 对 E11000 的 code 属性封装不可靠，统一用消息文本判重（与 admin.js 一致）
    const isDup = String(error?.message || '').includes('E11000') || error?.code === 11000
    if (isDup) {
      return { status: 'skipped', item: { index, url: r2Url, reason: '已存在相同链接（并发导入）' } }
    }
    return { status: 'failed', item: { index, url: r2Url, error: error.message } }
  }
}

// 按 results[].status 重算进度：增量入库与补录修正共用
const recomputeProgress = (task) => {
  const progress = { total: task.results.length, processed: 0, succeeded: 0, failed: 0 }
  for (const row of task.results) {
    if (row.status === 'pending') continue
    progress.processed += 1
    if (row.status === 'success') progress.succeeded += 1
    else if (row.status === 'failed') progress.failed += 1
  }
  task.progress = progress
}

const applyCloudEntryOutcome = (entry, outcome) => {
  entry.status = outcome.status === 'success' ? 'success' : outcome.status
  entry.imageId = outcome.item.id || null
  entry.error = outcome.status === 'failed'
    ? outcome.item.error
    : (outcome.status === 'skipped' ? outcome.item.reason : '')
}

const prepareCloudStoreContext = async (task) => {
  const meta = task.meta || {}
  const album = await Album.findOne({ _id: meta.albumId, user: task.createdBy })
  if (!album) throw new Error('目标相册不存在或不属于你')
  let sourceUrl
  try { sourceUrl = new URL(meta.sourceUrl) } catch { throw new Error('来源网页地址无效') }
  const creator = await User.findById(task.createdBy)
  if (!creator) throw new Error('未找到执行用户')
  const config = await Config.findOne()
  const { storage: mirrorStorage } = await resolveStorage(creator, config)
  return {
    album,
    sourceUrl,
    mirrorStorage,
    taskReq: { user: creator, body: {}, ip: meta.clientIp || '127.0.0.1' }
  }
}

const buildCloudTaskMaps = (tasks) => {
  const byOrigin = new Map()
  const byLink = new Map()
  for (const ct of Array.isArray(tasks) ? tasks : []) {
    if (ct.original_url) byOrigin.set(String(ct.original_url), ct)
    if (ct.r2_url) byLink.set(String(ct.r2_url), ct)
  }
  return { byOrigin, byLink }
}

// 云端完成态：completed 或去重命中 duplicate（worker DB 落库为 completed，API 枚举含 duplicate）
const isCloudDone = (ct) => Boolean(ct) && (ct.status === 'completed' || ct.status === 'duplicate')

const lookupCloudTask = (maps, entry) => {
  if (!maps) return null
  if (entry.originUrl && maps.byOrigin.has(entry.originUrl)) return maps.byOrigin.get(entry.originUrl)
  if (entry.link && maps.byLink.has(entry.link)) return maps.byLink.get(entry.link)
  return null
}

const stayCloudWaiting = async (task) => {
  if (task.status !== 'waiting_cloud') {
    task.status = 'waiting_cloud'
    await task.save()
  }
}

const failCloudTask = async (task, error) => {
  task.status = 'failed'
  task.meta = { ...(task.meta || {}), error }
  await task.save()
}

// 云端批次等待上限、空批次容忍次数与失败补录窗口：防调度器无限等待/复查僵尸批次
const CLOUD_WAIT_MAX_MS = 48 * 60 * 60 * 1000
const CLOUD_EMPTY_MAX_CHECKS = 5
const CLOUD_RECHECK_WINDOW_MS = 7 * 24 * 60 * 60 * 1000
const cloudImportInFlight = new Set()
// 执行期间再次触发（cloud-done/看门狗）时排队，当前轮结束后立刻补跑，避免任务停在 pending
const cloudImportRerun = new Set()

// 后台执行云端链接入库任务：逐张探测建档并持久化进度，支持取消；并发去重 + 云端等待态
export const runCloudImportTask = async (taskId) => {
  const key = String(taskId)
  if (cloudImportInFlight.has(key)) {
    cloudImportRerun.add(key)
    return
  }
  cloudImportInFlight.add(key)
  try {
    do {
      cloudImportRerun.delete(key)
      await executeCloudImportTask(taskId)
    } while (cloudImportRerun.has(key))
  } finally {
    cloudImportInFlight.delete(key)
    cloudImportRerun.delete(key)
  }
}

// 失败任务补录：按来源地址复查云端存储状态，云端侧重试成功后直存修正（需求 7）
const recheckFailedCloudTask = async (task) => {
  const meta = task.meta || {}
  if (!meta.recheckOnTick || !meta.recheckUntil) return
  if (new Date(meta.recheckUntil).getTime() < Date.now()) return
  if (!cloudEnabled()) return
  const targets = []
  task.results.forEach((entry, index) => {
    if (entry.status === 'failed' && entry.originUrl) targets.push({ entry, index })
  })
  if (!targets.length) return
  let ctx
  try {
    ctx = await prepareCloudStoreContext(task)
  } catch {
    return
  }
  const seenInBatch = new Set()
  for (const { entry, index } of targets) {
    let query
    try {
      query = await cloudQuery(entry.originUrl)
    } catch {
      return
    }
    if (!query?.stored || !query.r2_url) continue
    const outcome = await storeCloudLink({
      r2Url: query.r2_url,
      originUrl: entry.originUrl,
      alt: entry.alt || '',
      index,
      sourceUrl: ctx.sourceUrl,
      pageSourceTitle: meta.pageTitle || null,
      album: ctx.album,
      publicFlag: meta.isPublic !== false,
      clientIp: meta.clientIp || '127.0.0.1',
      req: ctx.taskReq,
      seenInBatch,
      fileSize: query.file_size,
      cloudMd5: query.md5 || '',
      cloudSha1: query.sha1 || '',
      cloudSha256: query.sha256 || '',
      mirrorStorage: ctx.mirrorStorage
    })
    if (outcome.status === 'failed') continue
    applyCloudEntryOutcome(entry, outcome)
  }
  recomputeProgress(task)
  if (!task.results.some((entry) => entry.status === 'failed')) {
    task.status = 'completed'
    task.meta = { ...meta, recheckOnTick: false }
    await writebackLinkEntry(task.meta, task)
  }
  await task.save()
}

const executeCloudImportTask = async (taskId) => {
  const task = await ImportTask.findById(taskId)
  if (!task) return
  if (['completed', 'cancelled'].includes(task.status)) return
  const meta = task.meta || {}

  if (task.status === 'failed') {
    await recheckFailedCloudTask(task)
    return
  }

  let cloudMaps = null

  // 等待块：查询云端批次状态，增量直存已完成项，批次结束时结算（不下载文件）
  if (meta.cloudBatchId && !meta.cloudDone) {
    if (!cloudEnabled()) {
      await stayCloudWaiting(task)
      return
    }
    const waitingSince = meta.waitingSince ? new Date(meta.waitingSince).getTime() : Date.now()
    if (Date.now() - waitingSince > CLOUD_WAIT_MAX_MS) {
      await failCloudTask(task, '云端批次等待超时')
      return
    }
    let stat
    try {
      stat = await cloudStatus(meta.cloudBatchId)
    } catch {
      // 云端网络抖动/批次未知：保持等待，下轮再查
      await stayCloudWaiting(task)
      return
    }
    const total = Number(stat.total) || 0
    const pending = Number(stat.pending) || 0
    const completed = Number(stat.completed) || 0
    const failedCount = Number(stat.failed) || 0
    if (total === 0 && !(Array.isArray(stat.tasks) && stat.tasks.length)) {
      const checks = Number(meta.cloudEmptyChecks) || 0
      if (checks + 1 >= CLOUD_EMPTY_MAX_CHECKS) {
        await failCloudTask(task, '云端批次无任务记录')
        return
      }
      task.status = 'waiting_cloud'
      task.meta = { ...meta, cloudEmptyChecks: checks + 1 }
      await task.save()
      return
    }

    cloudMaps = buildCloudTaskMaps(stat.tasks)
    let ctx
    try {
      ctx = await prepareCloudStoreContext(task)
    } catch ({ message }) {
      await failCloudTask(task, message)
      return
    }
    const seenInBatch = new Set()

    // 增量直存：云端已完成且本站仍待处理的条目随每轮检查写入相册，进度实时可见
    for (let i = 0; i < task.results.length; i++) {
      const fresh = await ImportTask.findById(taskId).select('status').lean()
      if (!fresh || fresh.status === 'cancelled') return
      const entry = task.results[i]
      if (entry.status !== 'pending') continue
      const cloudTask = lookupCloudTask(cloudMaps, entry)
      if (!isCloudDone(cloudTask)) continue
      const outcome = await storeCloudLink({
        r2Url: cloudTask.r2_url || entry.link,
        originUrl: entry.originUrl || '',
        alt: entry.alt || '',
        index: i,
        sourceUrl: ctx.sourceUrl,
        pageSourceTitle: meta.pageTitle || null,
        album: ctx.album,
        publicFlag: meta.isPublic !== false,
        clientIp: meta.clientIp || '127.0.0.1',
        req: ctx.taskReq,
        seenInBatch,
        fileSize: cloudTask.file_size,
        cloudMd5: cloudTask.md5 || '',
        cloudSha1: cloudTask.sha1 || '',
        cloudSha256: cloudTask.sha256 || '',
        mirrorStorage: ctx.mirrorStorage
      })
      applyCloudEntryOutcome(entry, outcome)
      recomputeProgress(task)
      await task.save()
    }

    // 云端仍在下载：保持等待态，已入库部分持续可见
    if (pending > 0 || completed + failedCount < total) {
      await stayCloudWaiting(task)
      return
    }

    // 批次结束：云端失败/缺失任务的待处理条目标记失败（带来源地址的进入补录窗口）；
    // 云端已完成但本站未存上的留给共同收尾路径继续直存
    for (let i = 0; i < task.results.length; i++) {
      const entry = task.results[i]
      if (entry.status !== 'pending') continue
      const cloudTask = lookupCloudTask(cloudMaps, entry)
      if (isCloudDone(cloudTask)) continue
      entry.status = 'failed'
      entry.imageId = null
      entry.error = cloudTask?.error
        || (cloudTask ? `云端任务状态：${cloudTask.status}` : '云端批次无此任务')
    }
    recomputeProgress(task)
    const hasRecheckable = task.results.some((entry) => entry.status === 'failed' && entry.originUrl)
    task.meta = {
      ...meta,
      cloudDone: true,
      ...(hasRecheckable
        ? { recheckOnTick: true, recheckUntil: new Date(Date.now() + CLOUD_RECHECK_WINDOW_MS) }
        : {})
    }
    await task.save()
  }

  task.status = 'running'
  await task.save()
  try {
    const ctx = await prepareCloudStoreContext(task)
    const seenInBatch = new Set()

    for (let i = 0; i < task.results.length; i++) {
      const fresh = await ImportTask.findById(taskId).select('status').lean()
      if (!fresh || fresh.status === 'cancelled') break
      const entry = task.results[i]
      if (entry.status !== 'pending') continue
      const cloudTask = lookupCloudTask(cloudMaps, entry)
      const r2Url = isCloudDone(cloudTask) && cloudTask.r2_url ? cloudTask.r2_url : entry.link
      const outcome = await storeCloudLink({
        r2Url,
        originUrl: entry.originUrl || '',
        alt: entry.alt || '',
        index: i,
        sourceUrl: ctx.sourceUrl,
        pageSourceTitle: meta.pageTitle || null,
        album: ctx.album,
        publicFlag: meta.isPublic !== false,
        clientIp: meta.clientIp || '127.0.0.1',
        req: ctx.taskReq,
        seenInBatch,
        fileSize: cloudTask?.file_size || 0,
        cloudMd5: cloudTask?.md5 || '',
        cloudSha1: cloudTask?.sha1 || '',
        cloudSha256: cloudTask?.sha256 || '',
        mirrorStorage: ctx.mirrorStorage
      })
      applyCloudEntryOutcome(entry, outcome)
      recomputeProgress(task)
      await task.save()
    }

    const current = await ImportTask.findById(taskId).select('status').lean()
    if (current?.status !== 'cancelled') {
      task.status = task.progress.failed === 0 ? 'completed' : 'failed'
      if (task.status === 'failed') {
        const hasRecheckable = task.results.some((entry) => entry.status === 'failed' && entry.originUrl)
        task.meta = {
          ...(task.meta || {}),
          ...(hasRecheckable
            ? { recheckOnTick: true, recheckUntil: new Date(Date.now() + CLOUD_RECHECK_WINDOW_MS) }
            : {})
        }
      }
    }
    await task.save()
    await writebackLinkEntry(task.meta, task)
  } catch ({ message }) {
    console.error('云端导入任务失败:', message)
    await failCloudTask(task, message)
  }
}

// 云端链接入库：把云端返回的 r2 链接清单直接存成图片记录（零自有存储副本、不重复下载，管理员）。
// 携带 cloudBatchId 时建为等待态，由服务端调度器/HTTP 触发或浏览器 nudge 增量直存
router.post('/cloud-import', auth, checkRole(['admin']), async (req, res) => {
  const { url, imageUrls, albumId, isPublic, pageTitle, cloudBatchId, linkUrl } = req.body || {}
  try {
    const rawCloudBatchId = cloudBatchId ? String(cloudBatchId).trim() : ''
    if (rawCloudBatchId && !/^[A-Za-z0-9_-]{1,64}$/.test(rawCloudBatchId)) {
      return res.status(400).json({ error: '云端批次 ID 格式错误' })
    }
    if (!url || String(url).trim().length === 0) {
      return res.status(400).json({ error: '请提供来源网页地址' })
    }
    let sourceUrl
    try { sourceUrl = new URL(String(url).trim()) } catch {
      return res.status(400).json({ error: '网页地址格式错误' })
    }
    if (!['http:', 'https:'].includes(sourceUrl.protocol)) {
      return res.status(400).json({ error: '仅支持 http/https 网页地址' })
    }
    // 链接库原始地址：优先用于 LinkEntry 回写（sourceUrl 可能是云端 batch 兜底地址）
    let linkUrlValue = ''
    const rawLinkUrl = linkUrl ? String(linkUrl).trim() : ''
    if (rawLinkUrl) {
      try {
        const lu = new URL(rawLinkUrl)
        if (['http:', 'https:'].includes(lu.protocol)) linkUrlValue = lu.href
      } catch { /* 非法 linkUrl 忽略，回写时退回 sourceUrl */ }
    }
    const rawList = Array.isArray(imageUrls) ? imageUrls : []
    if (rawList.length > 1000) {
      return res.status(400).json({ error: '单次最多导入 1000 张图片' })
    }
    const list = rawList
      .map((item) => {
        if (typeof item === 'string') return { url: item, originUrl: '', alt: '' }
        if (item && typeof item === 'object' && typeof item.url === 'string') {
          return {
            url: item.url,
            originUrl: typeof item.originUrl === 'string' ? item.originUrl : '',
            alt: String(item.alt || '')
          }
        }
        return null
      })
      .filter((item) => item && /^https?:\/\//i.test(item.url))
    if (list.length === 0) {
      return res.status(400).json({ error: '请选择要导入的图片' })
    }
    if (!albumId || !/^[0-9a-fA-F]{24}$/.test(String(albumId))) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }
    const album = await Album.findOne({ _id: albumId, user: req.user._id })
    if (!album) {
      return res.status(400).json({ error: '目标相册不存在或不属于你' })
    }

    const config = await Config.findOne()
    const clientIp = req.body.ip && !String(req.body.ip).includes('127.0.0.1')
      ? String(req.body.ip)
      : (String(req.ip).includes('::1') || String(req.ip).includes('127.0.0.1')
        ? (req.body.ip || req.ip)
        : req.ip)
    const { ip: ipConfig } = config
    if (ipConfig?.enabled && (ipConfig.blacklist || []).includes(clientIp)) {
      return res.status(403).json({ error: 'IP在黑名单中' })
    }

    // 云端导入默认私有，仅显式传 true 时公开
    const publicFlag = String(isPublic ?? 'false').toLowerCase() === 'true'
    const pageSourceUrl = sourceUrl.href
    const pageSourceTitle = pageTitle ? String(pageTitle).slice(0, 300) : null
    const waitCloud = Boolean(rawCloudBatchId)
    if (rawCloudBatchId) {
      console.log(`[cloud-import] task create batch_id=${rawCloudBatchId} album=${album._id} images=${list.length}`)
    }
    const task = new ImportTask({
      name: `云端导入：${pageSourceTitle || sourceUrl.host}`.slice(0, 64),
      type: 'cloud',
      status: waitCloud ? 'waiting_cloud' : 'pending',
      createdBy: req.user._id,
      links: list.map((item) => item.url),
      meta: {
        sourceUrl: pageSourceUrl,
        ...(linkUrlValue ? { linkUrl: linkUrlValue } : {}),
        pageTitle: pageSourceTitle,
        albumId: String(album._id),
        albumName: album.name,
        isPublic: publicFlag,
        clientIp,
        ...(waitCloud ? {
          cloudBatchId: rawCloudBatchId,
          waitingSince: new Date(),
          cloudDone: false
        } : {})
      },
      results: list.map((item) => ({
        link: item.url,
        originUrl: item.originUrl,
        status: 'pending',
        alt: item.alt || ''
      })),
      progress: { total: list.length, processed: 0, succeeded: 0, failed: 0, ignored: 0 }
    })
    await task.save()
    runCloudImportTask(task._id).catch(({ message }) => console.error('云端导入任务执行失败:', message))
    res.status(201).json({ taskId: task._id, status: task.status, total: list.length })
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// 浏览器通知：云端批次下载已结束，立即执行该云端入库任务（服务端无密钥时的完成接力）
router.post('/cloud-import/:taskId/cloud-done', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.taskId, type: 'cloud' })
    if (!task || String(task.createdBy) !== String(req.user._id)) {
      return res.status(404).json({ error: '任务不存在' })
    }
    if (['completed', 'failed', 'cancelled'].includes(task.status)) {
      return res.status(200).json({ taskId: task._id, status: task.status })
    }
    // 无论当前是否 running，都落下 cloudDone 并触发/排队续跑：
    // 竞态下 inFlight 执行可能持有旧 meta，直接 return 会让任务永远停在 pending
    task.meta = { ...(task.meta || {}), cloudDone: true }
    if (task.status !== 'running') {
      task.status = 'pending'
    }
    await task.save()
    runCloudImportTask(task._id).catch(({ message }) => console.error('云端导入任务执行失败:', message))
    res.status(200).json({ taskId: task._id, status: task.status === 'running' ? 'running' : 'pending' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 外部定时触发（crontab/宝塔每分钟调用）：推进等待中的云端入库任务。
// 鉴权二选一：CLOUD_IMPORT_TICK_SECRET（x-tick-secret 头或 ?secret= 参数），或管理员 Bearer
const tickOrAdmin = (req, res, next) => {
  const tickSecret = (process.env.CLOUD_IMPORT_TICK_SECRET || '').trim()
  const provided = String(req.headers['x-tick-secret'] || req.query.secret || '')
  if (tickSecret && provided === tickSecret) return next()
  auth(req, res, () => checkRole(['admin'])(req, res, next))
}

const handleCloudImportTick = async (req, res) => {
  try {
    const { runCloudImportWaitingOnce } = await import('../services/cloudImportScheduler.js')
    const result = await runCloudImportWaitingOnce({ background: true })
    if (result && (result.ran || result.completed || result.waiting)) {
      console.log('[cloud-import] tick', JSON.stringify(result))
    }
    res.json({ ...result, at: new Date().toISOString() })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
}
router.get('/cloud-import/tick', tickOrAdmin, handleCloudImportTick)
router.post('/cloud-import/tick', tickOrAdmin, handleCloudImportTick)

// 补录重试：管理员对失败的云端任务立即复查一次并续补录窗口 7 天（与调度轮询共享 inFlight 防重）
router.post('/cloud-import/:taskId/retry-recheck', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.taskId, type: 'cloud' })
    if (!task) return res.status(404).json({ error: '任务不存在' })
    if (task.status !== 'failed') {
      return res.status(400).json({ error: '仅失败的云端任务可补录重试' })
    }
    task.meta = {
      ...(task.meta || {}),
      recheckOnTick: true,
      recheckUntil: new Date(Date.now() + 7 * 24 * 3600 * 1000)
    }
    await task.save()
    const { runCloudTaskOnce } = await import('../services/cloudImportScheduler.js')
    const run = await runCloudTaskOnce(task._id)
    if (!run.ok) return res.status(409).json({ error: '任务正在执行中，请稍后再试' })
    const updated = await ImportTask.findById(task._id).select('status progress').lean()
    res.json({
      taskId: task._id,
      status: updated?.status || task.status,
      progress: updated?.progress || task.progress
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 推导列表页第 N 页地址：pattern 含 {page} 直接替换，否则第 1 页用原地址，第 N 页拼 /page/N/
const derivePageUrl = (baseUrl, page, pattern) => {
  if (pattern && pattern.includes('{page}')) {
    return pattern.replace('{page}', String(page))
  }
  if (page <= 1) return baseUrl
  return `${baseUrl.replace(/\/+$/, '')}/page/${page}/`
}

// 创建并启动一个收集任务（HTTP 路由与定时调度共用），返回 { taskId, total }
export const startCollectTask = async ({ listUrl, pageFrom, pageTo, pageUrlPattern = '', selector = '', earlyStop = true, createdBy = null, name = '', meta: extraMeta = {} }) => {
  const total = pageTo - pageFrom + 1
  const task = new ImportTask({
    name: (name || `链接收集：${new URL(listUrl).host}`).slice(0, 64),
    type: 'collect',
    createdBy,
    links: [],
    meta: {
      mode: 'collect',
      listUrl,
      pageFrom,
      pageTo,
      pageUrlPattern,
      selector,
      earlyStop: Boolean(earlyStop),
      added: 0,
      stoppedEarly: false,
      ...extraMeta
    },
    results: [],
    progress: { total, processed: 0, succeeded: 0, failed: 0 }
  })
  await task.save()
  runCollectTask(task._id).catch(({ message }) => console.error('链接收集任务执行失败:', message))
  return { taskId: task._id, total }
}

// 提交列表页链接收集任务：按页码范围逐页抓取条目链接入库
router.post('/collect-links', auth, checkRole(['admin']), async (req, res) => {
  const { url, pageFrom = 1, pageTo = 1, pageUrlPattern = '', selector = '', earlyStop = true } = req.body || {}
  try {
    let listUrl
    try { listUrl = new URL(String(url || '').trim()) } catch {
      return res.status(400).json({ error: '请提供有效的列表页地址' })
    }
    if (!['http:', 'https:'].includes(listUrl.protocol)) {
      return res.status(400).json({ error: '仅支持 http/https 地址' })
    }
    const from = Number(pageFrom)
    const to = Number(pageTo)
    if (!Number.isInteger(from) || !Number.isInteger(to) || from < 1 || to < from) {
      return res.status(400).json({ error: '页码范围无效，起始页需小于等于结束页且从 1 开始' })
    }
    if (to - from + 1 > 1000) {
      return res.status(400).json({ error: '单个收集任务最多 1000 页，请分批提交' })
    }
    const pattern = String(pageUrlPattern || '').trim()
    if (pattern && !pattern.includes('{page}')) {
      return res.status(400).json({ error: '页码模板需包含 {page} 占位符' })
    }
    const { taskId, total } = await startCollectTask({
      listUrl: listUrl.href,
      pageFrom: from,
      pageTo: to,
      pageUrlPattern: pattern,
      selector: String(selector || '').slice(0, 200),
      earlyStop: earlyStop !== false,
      createdBy: req.user._id
    })
    res.status(201).json({ taskId, status: 'pending', total })
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// 后台执行链接收集任务：逐页抓取条目链接并去重入库，失败即停止后续页
const runCollectTask = async (taskId) => {
  const task = await ImportTask.findById(taskId)
  if (!task) return
  if (task.status === 'cancelled') return
  task.status = 'running'
  await task.save()
  try {
    const browserSvc = await import('../services/browser.js')
    const meta = { ...(task.meta || {}) }
    let added = 0
    let stoppedEarly = false
    for (let page = meta.pageFrom; page <= meta.pageTo; page++) {
      const fresh = await ImportTask.findById(taskId).select('status').lean()
      if (!fresh || fresh.status === 'cancelled') break
      const addedBefore = added
      const pageUrl = derivePageUrl(meta.listUrl, page, meta.pageUrlPattern)
      let pageStatus = 'success'
      let error = ''
      try {
        const r = await browserSvc.default.fetchPage(pageUrl, {
          timeout: 30000,
          settleTimeout: 12000,
          screenshot: false,
          extractImages: false,
          extractLinks: true,
          linkSelector: meta.selector || ''
        })
        for (const l of (r.links || [])) {
          try {
            const upsert = await LinkEntry.updateOne(
              { url: l.url },
              {
                $setOnInsert: {
                  url: l.url,
                  title: l.title,
                  sourceListUrl: pageUrl,
                  status: 'unimported',
                  createdBy: task.createdBy
                }
              },
              { upsert: true }
            )
            if (upsert.upsertedCount) added += 1
          } catch { /* 单条入库失败不影响整页 */ }
        }
      } catch (e) {
        pageStatus = 'failed'
        error = String(e.message || e).slice(0, 300)
      }
      task.results.push({ link: pageUrl, status: pageStatus, error: pageStatus === 'failed' ? error : '' })
      task.progress.processed = task.results.length
      task.progress.succeeded = task.results.filter((r) => r.status === 'success').length
      task.progress.failed = task.results.filter((r) => r.status === 'failed').length
      task.meta = { ...meta, added, stoppedEarly }
      await task.save()
      // 某页失败后停止后续页抓取
      if (pageStatus === 'failed') break
      // 增量早停：当前页无任何新增条目时，后续页只会更旧，直接结束
      if (meta.earlyStop && pageStatus === 'success' && added === addedBefore) {
        stoppedEarly = true
        task.meta = { ...meta, added, stoppedEarly }
        await task.save()
        break
      }
    }

    const current = await ImportTask.findById(taskId).select('status').lean()
    if (current?.status !== 'cancelled') {
      task.status = task.progress.failed > 0 ? 'failed' : 'completed'
    }
    task.meta = { ...meta, added, stoppedEarly }
    await task.save()
  } catch ({ message }) {
    console.error('链接收集任务失败:', message)
    task.status = 'failed'
    task.meta = { ...(task.meta || {}), error: message }
    await task.save()
  }
}

// 浏览器抓图：加载指定 URL，截图并提取图片列表
router.post('/browser', auth, checkRole(['admin']), async (req, res) => {
  const { url, screenshot = true, extractImages = true, extractLinks = false, linkSelector = '' } = req.body || {}
  if (!url || String(url).trim().length === 0) {
    return res.status(400).json({ error: '请提供 URL' })
  }
  try {
    // 验证 URL 格式
    let parsedUrl
    try { parsedUrl = new URL(url.trim()) } catch {
      return res.status(400).json({ error: 'URL 格式错误' })
    }
    if (!['http:', 'https:'].includes(parsedUrl.protocol)) {
      return res.status(400).json({ error: '仅支持 http/https 链接' })
    }
    const browserSvc = await import('../services/browser.js')
    const result = await browserSvc.default.fetchPage(url.trim(), {
      timeout: 30000,
      screenshot: Boolean(screenshot),
      extractImages: Boolean(extractImages),
      extractLinks: Boolean(extractLinks),
      linkSelector: String(linkSelector || '')
    })
    res.json(result)
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// ===== 谷歌相册分享链接解析（移植自 update/worker.js，纯 HTTP + 正则，浏览器侧无头抓取不可用时的本地通道） =====

const isGooglePhotosShare = (raw) => {
  try {
    const u = new URL(raw)
    if (u.hostname === 'photos.app.goo.gl' || u.hostname === 'goo.gl') return true
    return u.hostname === 'photos.google.com' && u.pathname.startsWith('/share/')
  } catch {
    return false
  }
}

const extractGoogleImageUrls = (html) => {
  const re = /https:\/\/lh[0-9]\.googleusercontent\.com\/pw\/([A-Za-z0-9_-]+)/g
  const seen = new Set()
  const urls = []
  let m
  while ((m = re.exec(html)) !== null) {
    if (seen.has(m[1])) continue
    seen.add(m[1])
    urls.push('https://lh3.googleusercontent.com/pw/' + m[1] + '=d')
  }
  return urls
}

const extractPageTitle = (html) => {
  const m = html.match(/<title[^>]*>([^<]+)<\/title>/i)
  if (!m) return ''
  return m[1].trim()
    .replace(/\s+/g, '-')
    .replace(/[\[\](){}]/g, '')
    .replace(/[\/\\?%*:|"<>#&=]/g, '')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
}

router.post('/google-photos', auth, checkRole(['admin']), async (req, res) => {
  const url = String(req.body?.url || '').trim()
  if (!url) {
    return res.status(400).json({ error: '请提供 URL' })
  }
  if (!isGooglePhotosShare(url)) {
    return res.status(400).json({ error: '不是谷歌相册分享链接' })
  }
  try {
    const resp = await fetch(url, {
      signal: AbortSignal.timeout(30000),
      redirect: 'follow',
      headers: {
        'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml'
      }
    })
    if (!resp.ok) {
      return res.status(502).json({ error: `谷歌相册页面打开失败: HTTP ${resp.status}` })
    }
    const html = await resp.text()
    const srcs = extractGoogleImageUrls(html)
    if (!srcs.length) {
      return res.status(404).json({ error: '未从谷歌相册解析到图片，请确认链接可公开访问' })
    }
    res.json({
      title: extractPageTitle(html),
      images: srcs.map((src) => ({ src }))
    })
  } catch (e) {
    if (e && (e.name === 'TimeoutError' || e.name === 'AbortError')) {
      return res.status(504).json({ error: '谷歌相册解析超时，请稍后重试' })
    }
    res.status(502).json({ error: `谷歌相册解析失败: ${e.message || '网络错误'}` })
  }
})

// ==================== 小红书导入（xhs-import） ====================
// 经 XHS_ALL_IN_ONE（内置 Spider_XHS）获取笔记/主页图片 URL，管理员导入相册。
// 默认直链入库（清洗时间戳/签名参数）；可切换备用存储源下载入库。

const XHS_ORIGIN = 'https://www.xiaohongshu.com'

// 将 normalized note 的 image_urls 逐张清洗
const sanitizeNoteImages = (note) => {
  const raw = Array.isArray(note?.image_urls) ? note.image_urls : []
  const cleaned = []
  const seen = new Set()
  for (const u of raw) {
    const c = sanitizeImageUrl(u)
    if (c && !seen.has(c)) {
      seen.add(c)
      cleaned.push(c)
    }
  }
  return cleaned
}

// 查找或创建相册：按 name+user 匹配，重名复用
const findOrCreateAlbum = async (userId, albumName) => {
  const name = String(albumName || '').trim().slice(0, 100)
  if (!name) throw new Error('相册名称不能为空')
  const existing = await Album.findOne({ name, user: userId })
  if (existing) return existing
  const album = new Album({ name, user: userId, permission: 'public' })
  await album.save()
  return album
}

// 备用存储：下载图片到临时文件 → pushFileToStorage → 清理
// backupSourceId 指定存储源；缺省回退用户解析源
// 判断图片 URL 是否已指向本站文件域名（site.url / 存储 publicUrl 等）
// 命中时推送接收直接链接入库，避免下载重传导致同图双份
const selfHostedUrlCheck = async (imageUrl) => {
  try {
    const target = new URL(imageUrl)
    const hosts = new Set()
    const config = await Config.findOne()
    const siteUrl = config?.site?.url
    if (siteUrl) hosts.add(new URL(siteUrl).hostname)
    const storage = config?.storage || {}
    for (const key of ['r2', 'oss', 'cos', 's3', 'qiniu', 'upyun']) {
      const d = storage[key]?.domain || storage[key]?.publicUrl || storage[key]?.endpoint
      if (typeof d === 'string' && d.includes('.')) {
        try { hosts.add(new URL(d.includes('://') ? d : `https://${d}`).hostname) } catch { /* skip invalid */ }
      }
    }
    return hosts.has(target.hostname)
  } catch {
    return false
  }
}

const storeXhsBackup = async ({ imageUrl, album, req, tags, noteTitle, noteUrl, index, sourceIndex, backupSourceId, remarks, authorName, authorId }) => {
  const config = await Config.findOne()
  let storage, sourceId
  const sources = config?.storage?.sources || []
  const picked = backupSourceId ? sources.find(s => s && s.id === backupSourceId && s.enabled) : null
  if (picked) {
    const base = config.storage
    storage = {
      ...base,
      type: picked.type,
      [picked.type]: {
        ...(base[picked.type] && typeof base[picked.type] === 'object' ? base[picked.type].toObject?.() ?? { ...base[picked.type] } : {}),
        ...(picked[picked.type] || {})
      }
    }
    sourceId = picked.id
  } else {
    ({ storage, sourceId } = await resolveStorage(req.user, config))
  }
  const resp = await fetch(imageUrl, {
    signal: AbortSignal.timeout(30000),
    headers: { 'User-Agent': UA, 'Referer': `${XHS_ORIGIN}/` }
  })
  if (!resp.ok) throw new Error(`图片下载失败 HTTP ${resp.status}`)
  const buf = Buffer.from(await resp.arrayBuffer())
  if (!buf.length) throw new Error('图片内容为空')
  const ext = (() => {
    try {
      const p = new URL(imageUrl).pathname
      const m = p.match(/\.([a-zA-Z0-9]{2,5})$/)
      return m ? m[1].toLowerCase() : 'jpg'
    } catch { return 'jpg' }
  })()
  const filename = `xhs_${Date.now().toString(36)}_${index}.${ext}`
  const uploadPath = `uploads${storage.local?.path || '/'}`
  // 写入 uploadPath（pushFileToStorage 的 R2/OSS 等从该路径读取）
  const tempPath = path.join(uploadPath, filename)
  await fs.mkdir(uploadPath, { recursive: true })
  await fs.writeFile(tempPath, buf)
  try {
    const { url, filePath } = await pushFileToStorage({
      storage, processedPath: tempPath, processedFilename: filename, uploadPath, user: req.user
    })
    const md5 = createHash('md5').update(imageUrl).digest('hex')
    const existing = await Image.findOne({ md5 })
    if (existing) {
      return { status: 'skipped', reason: '已存在相同链接', id: existing._id }
    }
    const sha1 = createHash('sha1').update(imageUrl).digest('hex')
    const image = new Image({
      name: filename,
      filename,
      url,
      thumb: url,
      md5,
      sha1,
      type: storage.type,
      width: 0,
      height: 0,
      ip: req.ip,
      size: buf.length,
      filePath,
      user: req.user?._id || null,
      album: album._id,
      isPublic: true,
      status: 'approved',
      source: 'parse',
      platform: 'xhs',
      originUrl: imageUrl,
      authorName: authorName || null,
      authorId: authorId || null,
      sourcePageUrl: noteUrl || null,
      sourcePageTitle: noteTitle || null,
      sourceIndex: Number.isInteger(sourceIndex) ? sourceIndex : (Number.isInteger(index) ? index : null),
      sourceImageId: extractXhsImageId(imageUrl) || null,
      originAlt: noteTitle ? String(noteTitle).slice(0, 300) : null,
      tags: tags || [],
      remarks: remarks || '',
      capturedAt: new Date(),
      mediaType: 'image',
      storageSourceId: sourceId || null
    })
    await image.save()
    return { status: 'success', id: image._id }
  } finally {
    await fs.unlink(tempPath).catch(() => {})
  }
}

// 直链模式：清洗后 URL 直接入库（语义对齐 storeCloudLink）
const storeXhsLink = async ({ imageUrl, album, req, tags, noteTitle, noteUrl, index, sourceIndex, remarks, authorName, authorId }) => {
  const md5 = createHash('md5').update(imageUrl).digest('hex')
  const existing = await Image.findOne({ md5 })
  if (existing) {
    return { status: 'skipped', reason: '已存在相同链接', id: existing._id }
  }
  try {
    const sha1 = createHash('sha1').update(imageUrl).digest('hex')
    const ext = (() => {
      try {
        const p = new URL(imageUrl).pathname
        const m = p.match(/\.([a-zA-Z0-9]{2,5})$/)
        return m ? m[1].toLowerCase() : 'jpg'
      } catch { return 'jpg' }
    })()
    const baseName = (() => {
      try { return path.basename(new URL(imageUrl).pathname) } catch { return '' }
    })()
    const displayName = (baseName || `xhs_${Date.now().toString(36)}_${index}.${ext}`).slice(0, 120)
    const image = new Image({
      name: displayName,
      filename: displayName,
      url: imageUrl,
      thumb: imageUrl,
      md5,
      sha1,
      type: 'cloud',
      width: 0,
      height: 0,
      ip: req.ip,
      size: 0,
      filePath: imageUrl,
      user: req.user?._id || null,
      album: album._id,
      isPublic: true,
      status: 'approved',
      source: 'parse',
      platform: 'xhs',
      originUrl: imageUrl,
      authorName: authorName || null,
      authorId: authorId || null,
      sourcePageUrl: noteUrl || null,
      sourcePageTitle: noteTitle || null,
      sourceIndex: Number.isInteger(sourceIndex) ? sourceIndex : (Number.isInteger(index) ? index : null),
      sourceImageId: extractXhsImageId(imageUrl) || null,
      originAlt: noteTitle ? String(noteTitle).slice(0, 300) : null,
      tags: tags || [],
      remarks: remarks || '',
      capturedAt: new Date(),
      mediaType: 'image'
    })
    await image.save()
    return { status: 'success', id: image._id, name: image.name, linkOnly: true }
  } catch (error) {
    const isDup = String(error?.message || '').includes('E11000') || error?.code === 11000
    if (isDup) return { status: 'skipped', reason: '已存在相同链接（并发导入）' }
    return { status: 'failed', error: error.message }
  }
}

// GET /xhs-import/config：服务是否配置 + 可选备用存储源列表
router.get('/xhs-import/config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const configured = xhsConfigured()
    let storageSources = []
    if (configured) {
      const config = await Config.findOne()
      storageSources = ((config?.storage?.sources) || [])
        .filter(s => s && s.enabled && s.type !== 'local' && s.type !== 'notion')
        .map(s => ({ id: s.id, name: s.name || s.type, type: s.type }))
    }
    res.json({ configured, storageSources })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// POST /xhs-import/resolve：解析笔记/主页，返回清洗后的 notes 预览
// body: { kind: 'note'|'user', url, cursor?, incremental? }
router.post('/xhs-import/resolve', auth, checkRole(['admin']), async (req, res) => {
  const kind = req.body?.kind === 'user' ? 'user' : 'note'
  const url = String(req.body?.url || '').trim()
  const cursor = String(req.body?.cursor || '')
  const incremental = Boolean(req.body?.incremental)
  if (!url) return res.status(400).json({ error: '请提供链接' })
  try {
    if (kind === 'note') {
      const accountId = await getXhsAccountId()
      const normalized = await resolveNote({ account_id: accountId, url })
      const images = sanitizeNoteImages(normalized)
      if (!images.length) return res.status(404).json({ error: '链接无效或笔记不存在（未解析到图片）' })
      return res.json({
        kind: 'note',
        notes: [{
          note_id: String(normalized.note_id || ''),
          note_url: normalized.note_url || url,
          title: String(normalized.title || '').slice(0, 200),
          content: String(normalized.content || '').slice(0, 500),
          author_name: String(normalized.author_name || ''),
          author_id: String(normalized.author_id || ''),
          tags: Array.isArray(normalized.tags) ? normalized.tags.slice(0, 10) : [],
          image_urls: images
        }],
        next_cursor: '',
        has_more: false
      })
    }
    // kind === 'user'
    const accountId = await getXhsAccountId()
    const page = await resolveUserPage({ account_id: accountId, user_url: url, cursor })
    const allItems = Array.isArray(page.items) ? page.items : []
    let notes = allItems.map((n, i) => ({
      note_id: String(n.note_id || ''),
      note_url: n.note_url || '',
      title: String(n.title || '').slice(0, 200),
      content: String(n.content || '').slice(0, 500),
      author_name: String(n.author_name || ''),
      author_id: String(n.author_id || ''),
      tags: Array.isArray(n.tags) ? n.tags.slice(0, 10) : [],
      image_urls: sanitizeNoteImages(n),
      _idx: i
    })).filter(n => n.note_id && n.image_urls.length)
    let filtered = false
    if (incremental) {
      const userId = extractXhsUserId(url)
      const record = userId ? await XhsImportRecord.findOne({ userId }) : null
      const known = new Set(record?.importedNoteIds || [])
      if (known.size > 0) {
        const before = notes.length
        notes = notes.filter(n => !known.has(n.note_id))
        filtered = before !== notes.length
      }
    }
    notes = notes.map(({ _idx, ...rest }) => rest)
    res.json({
      kind: 'user',
      notes,
      next_cursor: String(page.next_cursor || ''),
      has_more: Boolean(page.has_more),
      incremental_filtered: filtered
    })
  } catch (e) {
    const msg = e.message || '解析失败'
    if (msg.includes('超时')) return res.status(504).json({ error: msg })
    if (msg.includes('Cookie')) return res.status(502).json({ error: msg })
    if (msg.includes('频繁') || msg.includes('限流')) return res.status(429).json({ error: msg })
    res.status(502).json({ error: msg })
  }
})

// POST /xhs-import/commit：将预览 notes 入库
// body: {
//   kind, url, notes: [{note_id,note_url,title,author_name,image_urls,tags}],
//   albumId? | albumName?, mode: 'select'|'all', storageMode: 'link'|'backup'
// }
router.post('/xhs-import/commit', auth, checkRole(['admin']), async (req, res) => {
  const kind = req.body?.kind === 'user' ? 'user' : 'note'
  const url = String(req.body?.url || '').trim()
  const notes = Array.isArray(req.body?.notes) ? req.body.notes : []
  const albumId = req.body?.albumId ? String(req.body.albumId) : ''
  const albumName = String(req.body?.albumName || '').trim()
  const mode = req.body?.mode === 'all' ? 'all' : 'select'
  const storageMode = req.body?.storageMode === 'backup' ? 'backup' : 'link'
  const backupSourceId = req.body?.backupSourceId ? String(req.body.backupSourceId) : ''
  if (!notes.length) return res.status(400).json({ error: '没有可导入的笔记' })

  try {
    let album
    if (albumId) {
      album = await Album.findOne({ _id: albumId, user: req.user._id })
      if (!album) return res.status(400).json({ error: '目标相册不存在或不属于你' })
    } else {
      const fallbackName = albumName || notes[0]?.author_name || `小红书导入_${Date.now().toString(36)}`
      album = await findOrCreateAlbum(req.user._id, fallbackName)
    }

    const seenInBatch = new Set()
    let created = 0
    let skipped = 0
    let failed = 0
    const failures = []
    const importedNoteIds = []
    let index = 0

    for (const note of notes) {
      const noteId = String(note.note_id || '')
      if (noteId) importedNoteIds.push(noteId)
      const noteTags = sanitizeTags([
        ...(Array.isArray(note.tags) ? note.tags : []),
        note.title ? String(note.title).slice(0, 30) : ''
      ].filter(Boolean))
      const urls = Array.isArray(note.image_urls) ? note.image_urls : []
      for (const rawUrl of urls) {
        const imageUrl = sanitizeImageUrl(rawUrl)
        if (!imageUrl || seenInBatch.has(imageUrl)) {
          if (imageUrl) skipped += 1
          index += 1
          continue
        }
        seenInBatch.add(imageUrl)
        let outcome
        try {
          if (storageMode === 'backup') {
            outcome = await storeXhsBackup({
              imageUrl, album, req, tags: noteTags,
              noteTitle: note.title, noteUrl: note.note_url, index, sourceIndex: urls.indexOf(rawUrl),
              backupSourceId,
              authorName: note.author_name, authorId: note.author_id,
              remarks: String(note.content || note.title || '').slice(0, 2000)
            })
          } else {
            outcome = await storeXhsLink({
              imageUrl, album, req, tags: noteTags,
              noteTitle: note.title, noteUrl: note.note_url, index, sourceIndex: urls.indexOf(rawUrl),
              authorName: note.author_name, authorId: note.author_id,
              remarks: String(note.content || note.title || '').slice(0, 2000)
            })
          }
        } catch (e) {
          outcome = { status: 'failed', error: e.message }
        }
        if (outcome.status === 'success') created += 1
        else if (outcome.status === 'skipped') skipped += 1
        else {
          failed += 1
          if (failures.length < 20) failures.push({ url: imageUrl, error: outcome.error || '未知错误' })
        }
        index += 1
        // 备用存储模式下载间隔，降低风控风险
        if (storageMode === 'backup') {
          await new Promise(r => setTimeout(r, 600))
        }
      }
    }

    // 主页导入：合并更新增量记录
    if (kind === 'user') {
      const userId = extractXhsUserId(url)
      if (userId && importedNoteIds.length) {
        await XhsImportRecord.findOneAndUpdate(
          { userId },
          {
            $set: {
              userUrl: url,
              authorName: notes[0]?.author_name || '',
              lastImportedAt: new Date()
            },
            $addToSet: { importedNoteIds: { $each: importedNoteIds } }
          },
          { upsert: true }
        ).catch(() => {})
      }
    }

    res.json({
      albumId: album._id,
      albumName: album.name,
      mode,
      storageMode,
      created,
      skipped,
      failed,
      failures
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// GET /xhs-import/albums：XHS 推送用相册列表（secret 鉴权）
router.get('/xhs-import/albums', async (req, res) => {
  const secret = String(req.query?.secret || req.headers['x-push-secret'] || '').trim()
  const expected = String(process.env.XHS_PUSH_SECRET || '').trim()
  if (!expected) return res.status(503).json({ error: 'STB 未配置 XHS_PUSH_SECRET' })
  if (!secret || secret !== expected) return res.status(401).json({ error: '推送密钥无效' })

  try {
    const owner = await User.findOne({ role: 'admin', status: 'active' })
    if (!owner) return res.status(500).json({ error: '无可用管理员账号' })
    const albums = await Album.find({ user: owner._id }, 'name').sort({ name: 1 }).limit(500).lean()
    res.json({ albums: albums.map(a => ({ id: String(a._id), name: a.name || '' })) })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// POST /xhs-import/receive

// 从外链下载视频并入库（推送导入复用 /store 的视频存储链路）
const storeParseVideo = async ({
  mediaUrl, title, referer, coverUrl, coverOrigin,
  album, req, storage, sourceId, uploadPath,
  maxVideoBytes, maxImageBytes, publicFlag, platform, authorName, authorId
}) => {
  const safeTitle = sanitizeFilename(title, 'video')
  const fakeExt = mediaExt(mediaUrl, '', 'mp4')
  const originalname = `${safeTitle}.${fakeExt}`
  const tmpName = `parse_tmp_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
  const tmpPath = path.join(uploadPath, tmpName)
  let processedPath = ''
  let pushed = false
  try {
    await downloadMedia(mediaUrl, tmpPath, { referer, maxBytes: maxVideoBytes, timeoutMs: 600000 }, mediaUrl)
    const md5 = await calculateMD5(tmpPath)
    const existing = await Image.findOne({ md5 })
    if (existing) {
      await fs.unlink(tmpPath).catch(() => {})
      return existing
    }
    req.body.md5 = md5
    const sha1 = await calculateSHA1(tmpPath)
    const processedFilename = await generateFileName({ originalname, path: tmpPath }, req, true,
      path.extname(originalname).toLowerCase().slice(1) || undefined)
    processedPath = path.join(uploadPath, processedFilename)
    await fs.mkdir(path.dirname(processedPath), { recursive: true }).catch(() => {})
    await fs.rename(tmpPath, processedPath)
    const { url: mediaStoredUrl, filePath } = await pushFileToStorage({
      storage, processedPath, processedFilename, uploadPath, user: req.user
    })
    pushed = true
    const stat = await fs.stat(processedPath)
    const videoMeta = await getVideoMeta(processedPath)
    if (storage.type !== 'local') {
      await fs.unlink(processedPath).catch(() => {})
    }
    let thumb = ''
    if (coverUrl) {
      try {
        const thumbPath = path.join(uploadPath, `${processedFilename}.cover`)
        await downloadMedia(coverUrl, thumbPath, { referer, maxBytes: maxImageBytes }, coverOrigin || coverUrl)
        const thumbExt = mediaExt(coverUrl, '', 'jpg')
        const thumbName = `${processedFilename}.cover.${thumbExt}`
        const thumbDest = path.join(uploadPath, thumbName)
        await fs.rename(thumbPath, thumbDest).catch(() => {})
        const thumbPushed = await pushFileToStorage({
          storage, processedPath: thumbDest, processedFilename: thumbName, uploadPath, user: req.user
        })
        thumb = thumbPushed.url
        if (storage.type !== 'local') {
          await fs.unlink(thumbDest).catch(() => {})
        }
      } catch {
        thumb = ''
      }
    }
    const image = new Image({
      name: originalname,
      filename: processedFilename,
      url: mediaStoredUrl,
      thumb,
      md5,
      sha1,
      safe: 'Pass',
      label: 'Normal',
      type: storage.type,
      storageSourceId: sourceId,
      user: req.user._id,
      isPublic: publicFlag,
      album: album?._id || null,
      width: videoMeta.width,
      height: videoMeta.height,
      date: Date.now(),
      ip: req.ip,
      size: stat?.size ?? 0,
      filePath,
      source: 'parse',
      platform,
      authorName: authorName || null,
      authorId: authorId || null,
      mediaType: 'video',
      duration: videoMeta.duration
    })
    await image.save()
    return image
  } catch (error) {
    if (!pushed) {
      await fs.unlink(tmpPath).catch(() => {})
      if (processedPath) await fs.unlink(processedPath).catch(() => {})
    }
    throw error
  }
}

// POST /xhs-import/receive：XHS 推送接收端点（无 JWT，验证 XHS_PUSH_SECRET）
// body: { notes: NormalizedNote[], album_name?, album_id?, user_id?, secret }
// 复用 storeXhsLink 直链入库
router.post('/xhs-import/receive', async (req, res) => {
  const secret = String(req.body?.secret || '').trim()
  const expected = String(process.env.XHS_PUSH_SECRET || '').trim()
  if (!expected) return res.status(503).json({ error: 'STB 未配置 XHS_PUSH_SECRET' })
  if (!secret || secret !== expected) return res.status(401).json({ error: '推送密钥无效' })

  const notes = Array.isArray(req.body?.notes) ? req.body.notes : []
  const albumName = String(req.body?.album_name || '').trim()
  const albumId = req.body?.album_id ? String(req.body.album_id) : ''
  const userId = req.body?.user_id ? String(req.body.user_id) : ''
  if (!notes.length) return res.status(400).json({ error: '没有可导入的笔记' })

  try {
    // 推送场景：归属用户由推送方指定，未指定时取第一个管理员
    let owner = null
    if (userId) owner = await User.findById(userId)
    if (!owner) owner = await User.findOne({ role: 'admin', status: 'active' })
    if (!owner) return res.status(500).json({ error: '无可用管理员账号接收推送' })

    let album
    if (albumId) {
      album = await Album.findOne({ _id: albumId, user: owner._id })
      if (!album) return res.status(400).json({ error: '目标相册不存在' })
    } else {
      const fallbackName = albumName || notes[0]?.author_name || `小红书推送_${Date.now().toString(36)}`
      album = await findOrCreateAlbum(owner._id, fallbackName)
    }

    // 构造伪 req 供 storeXhsBackup 使用（需要 ip 和 user）
    const pseudoReq = { ip: req.ip || '', user: owner, body: {} }

    let mediaCtx = null
    const ensureMediaCtx = async () => {
      if (mediaCtx) return mediaCtx
      const receiveConfig = await Config.findOne()
      const maxVideoBytes = ((receiveConfig?.parse?.maxVideoSizeMb) || 500) * 1024 * 1024
      const maxImageBytes = ((receiveConfig?.upload?.maxSize) || 20) * 1024 * 1024
      const { storage, sourceId } = await resolveStorage(owner, receiveConfig)
      mediaCtx = { storage, sourceId, maxVideoBytes, maxImageBytes, uploadPath: 'uploads' + storage.local.path }
      return mediaCtx
    }

    const seenInBatch = new Set()
    let created = 0
    let skipped = 0
    let failed = 0
    let linked = 0
    let index = 0
    const importedNoteIds = []

    for (const note of notes) {
      const noteId = String(note.note_id || '')
      if (noteId) importedNoteIds.push(noteId)
      const noteTags = sanitizeTags([
        ...(Array.isArray(note.tags) ? note.tags : []),
        note.title ? String(note.title).slice(0, 30) : ''
      ].filter(Boolean))
      const urls = Array.isArray(note.image_urls) ? note.image_urls : []
      for (const rawUrl of urls) {
        const imageUrl = sanitizeImageUrl(rawUrl)
        if (!imageUrl || seenInBatch.has(imageUrl)) {
          if (imageUrl) skipped += 1
          index += 1
          continue
        }
        seenInBatch.add(imageUrl)
        let outcome
        try {
          // 已在本站文件域名下的图片直接链接入库，避免下载重传产生重复文件
          const isSelf = await selfHostedUrlCheck(imageUrl)
          if (isSelf) {
            outcome = await storeXhsLink({
              imageUrl, album, req: pseudoReq, tags: noteTags,
              noteTitle: note.title, noteUrl: note.note_url, index, sourceIndex: urls.indexOf(rawUrl),
              authorName: note.author_name, authorId: note.author_id,
              remarks: String(note.content || note.title || '').slice(0, 2000)
            })
            if (outcome.status === 'success') linked += 1
          } else {
            outcome = await storeXhsBackup({
              imageUrl, album, req: pseudoReq, tags: noteTags,
              noteTitle: note.title, noteUrl: note.note_url, index, sourceIndex: urls.indexOf(rawUrl),
              authorName: note.author_name, authorId: note.author_id,
              remarks: String(note.content || note.title || '').slice(0, 2000)
            })
          }
        } catch (e) {
          outcome = { status: 'failed', error: e.message }
        }
        if (outcome.status === 'success') created += 1
        else if (outcome.status === 'skipped') skipped += 1
        else failed += 1
        index += 1
        // 下载间隔，降低风控风险（直链入库无需间隔）
        if (!outcome.linkOnly) await new Promise(r => setTimeout(r, 600))
      }

      const videoUrls = Array.isArray(note.video_urls) ? note.video_urls : []
      for (const rawUrl of videoUrls) {
        const videoUrl = String(rawUrl || '').trim()
        if (!/^https?:\/\//i.test(videoUrl) || seenInBatch.has(videoUrl)) {
          if (videoUrl) skipped += 1
          index += 1
          continue
        }
        seenInBatch.add(videoUrl)
        try {
          const ctx = await ensureMediaCtx()
          await storeParseVideo({
            mediaUrl: videoUrl,
            title: note.title || `video_${index}`,
            referer: note.note_url || videoUrl,
            coverUrl: String(note.cover_url || ''),
            coverOrigin: String(note.cover_url || ''),
            album,
            req: pseudoReq,
            storage: ctx.storage,
            sourceId: ctx.sourceId,
            uploadPath: ctx.uploadPath,
            maxVideoBytes: ctx.maxVideoBytes,
            maxImageBytes: ctx.maxImageBytes,
            publicFlag: 'true',
            platform: 'xhs',
            authorName: note.author_name,
            authorId: note.author_id
          })
          created += 1
        } catch (e) {
          console.error('xhs-import video failed:', e.message)
          failed += 1
        }
        index += 1
      }
    }

    // 接收记录：便于核查链路
    try {
      await XhsReceiveRecord.create({
        noteIds: importedNoteIds,
        albumId: String(album._id),
        albumName: album.name || '',
        created, skipped, failed, linked,
        ip: req.ip || ''
      })
    } catch (e) {
      console.error('XhsReceiveRecord save failed:', e.message)
    }

    // 主页推送：合并增量记录
    const sourceUrl = notes[0]?.note_url || ''
    if (importedNoteIds.length && sourceUrl) {
      const userIdKey = extractXhsUserId(sourceUrl)
      if (userIdKey) {
        await XhsImportRecord.findOneAndUpdate(
          { userId: userIdKey },
          {
            $set: { userUrl: sourceUrl, authorName: notes[0]?.author_name || '', lastImportedAt: new Date() },
            $addToSet: { importedNoteIds: { $each: importedNoteIds } }
          },
          { upsert: true }
        ).catch(() => {})
      }
    }

    res.json({ album_id: album._id, album_name: album.name, created, skipped, failed })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// POST /xhs-import/push：管理员触发 XHS 推送（代理调 XHS push 端点）
// body: { url, kind, albumId?, albumName? }
router.post('/xhs-import/push', auth, checkRole(['admin']), async (req, res) => {
  const url = String(req.body?.url || '').trim()
  const kind = req.body?.kind === 'user' ? 'user' : 'note'
  const albumId = req.body?.albumId ? String(req.body.albumId) : ''
  const albumName = String(req.body?.albumName || '').trim()
  const pushSecret = String(process.env.XHS_PUSH_SECRET || '').trim()
  if (!url) return res.status(400).json({ error: '请提供链接' })
  if (!pushSecret) return res.status(503).json({ error: '未配置 XHS_PUSH_SECRET' })
  if (!xhsConfigured()) return res.status(503).json({ error: 'XHS 服务未配置' })

  // STB 自身地址：优先 env，其次从请求推导
  const stbBase = (process.env.STB_BASE_URL || '').trim().replace(/\/+$/, '')
    || `${req.protocol}://${req.get('host')}`

  try {
    const accountId = await getXhsAccountId()
    // 短链先 expand，XHS push 端点拿真实 URL
    const { url: realUrl } = await expandIfNeeded(url)
    const result = await triggerPush({
      account_id: accountId,
      url: realUrl,
      stb_base_url: stbBase,
      stb_push_secret: pushSecret,
      album_name: albumName,
      incremental: kind === 'user'
    })
    res.json({
      kind,
      pushed: result?.pushed ?? 0,
      skipped: result?.skipped ?? 0,
      failed: result?.failed ?? 0,
      album_id: result?.album_id || '',
      notes: Array.isArray(result?.notes) ? result.notes.length : 0
    })
  } catch (e) {
    const msg = e.message || '推送失败'
    if (msg.includes('超时')) return res.status(504).json({ error: msg })
    if (msg.includes('Cookie')) return res.status(502).json({ error: msg })
    res.status(502).json({ error: msg })
  }
})

// GET /xhs-import/receive-records：接收记录列表（核查链路）
router.get('/xhs-import/receive-records', auth, async (req, res) => {
  try {
    const limit = Math.min(parseInt(req.query.limit, 10) || 50, 200)
    const records = await XhsReceiveRecord.find()
      .sort({ createdAt: -1 })
      .limit(limit)
      .lean()
    res.json({ records })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

export default router
