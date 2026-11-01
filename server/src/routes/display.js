import express from 'express'
import sharp from 'sharp'
import crypto from 'crypto'
import fs from 'fs/promises'
import path from 'path'
import { fileURLToPath } from 'url'
import { Config } from '../models/Config.js'

const router = express.Router()
const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const ROOT = path.resolve(__dirname, '../..')
const CACHE_DIR = path.join(ROOT, 'uploads', '.cache', 'display')
const MAX_BYTES = 30 * 1024 * 1024
const IMAGE_HOSTS = (process.env.DISPLAY_IMAGE_HOSTS || 'wo58.cn,dhso.top')
  .split(',')
  .map((item) => item.trim().toLowerCase())
  .filter(Boolean)
const UA = 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36'
const MAX_CONCURRENT = Math.min(8, Math.max(1, Number(process.env.DISPLAY_MAX_CONCURRENT) || 4))
const PREWARM_CONCURRENT = Math.min(3, Math.max(1, Number(process.env.DISPLAY_PREWARM_CONCURRENT) || 2))

// 单飞表：同一张缩略图并发请求只生成一次，避免冷缓存时重复下载与转码
const inflight = new Map()

let thumbSettingsCache = { at: 0, value: null }
const getThumbSettings = async () => {
  if (Date.now() - thumbSettingsCache.at < 30000 && thumbSettingsCache.value) {
    return thumbSettingsCache.value
  }
  try {
    const config = await Config.findOne().select('thumbnail').lean()
    thumbSettingsCache = { at: Date.now(), value: config?.thumbnail || {} }
  } catch {
    thumbSettingsCache = { at: Date.now(), value: thumbSettingsCache.value || {} }
  }
  return thumbSettingsCache.value
}

const createLimiter = (limit) => {
  let active = 0
  const waiters = []
  return {
    acquire: () => {
      if (active < limit) {
        active += 1
        return Promise.resolve()
      }
      return new Promise((resolve) => waiters.push(resolve))
    },
    release: () => {
      const next = waiters.shift()
      if (next) return next()
      active = Math.max(0, active - 1)
    }
  }
}

const requestLimiter = createLimiter(MAX_CONCURRENT)
const prewarmLimiter = createLimiter(PREWARM_CONCURRENT)

const hostAllowed = (host) => {
  const value = (host || '').toLowerCase().replace(/\.$/, '')
  if (!value) return false
  return IMAGE_HOSTS.some((suffix) => value === suffix || value.endsWith(`.${suffix}`))
}

const localPathFor = (raw) => {
  let pathname = raw
  try {
    const parsed = new URL(raw)
    if (!hostAllowed(parsed.hostname)) return null
    pathname = decodeURIComponent(parsed.pathname)
  } catch {
    try {
      pathname = decodeURIComponent(raw.split('?')[0])
    } catch {
      return null
    }
  }
  if (!pathname.startsWith('/uploads/')) return null
  const normalized = path.normalize(pathname.replace(/^\/+/, ''))
  if (normalized.startsWith('..') || normalized.includes(`..${path.sep}`)) return null
  return path.join(ROOT, normalized)
}

const fetchRemote = async (raw) => {
  const parsed = new URL(raw)
  if (!['http:', 'https:'].includes(parsed.protocol)) throw new Error('unsupported scheme')
  if (!hostAllowed(parsed.hostname)) throw new Error('host not allowed')
  const response = await fetch(parsed, {
    headers: { 'User-Agent': UA, Accept: 'image/avif,image/webp,image/*,*/*;q=0.8' },
    redirect: 'follow',
    signal: AbortSignal.timeout(15000)
  })
  if (!response.ok) throw new Error(`upstream ${response.status}`)
  const type = (response.headers.get('content-type') || '').toLowerCase()
  if (type && !type.startsWith('image/')) throw new Error('not an image')
  const length = Number(response.headers.get('content-length') || 0)
  if (length > MAX_BYTES) throw new Error('image too large')
  const buffer = Buffer.from(await response.arrayBuffer())
  if (buffer.length > MAX_BYTES) throw new Error('image too large')
  return buffer
}

const readSource = async (raw) => {
  const local = localPathFor(raw)
  if (local) {
    try {
      return await fs.readFile(local)
    } catch {
      return fetchRemote(raw)
    }
  }
  return fetchRemote(raw)
}

const cacheTargetFor = (raw, width, quality) => {
  const key = crypto.createHash('sha256').update(`${raw}|${width}|${quality}`).digest('hex')
  return { key, target: path.join(CACHE_DIR, `${key}.webp`) }
}

const isCached = async (target) => {
  try {
    const cached = await fs.stat(target)
    return cached.size > 0
  } catch {
    return false
  }
}

const buildThumb = async (raw, width, quality, target, limiter) => {
  await limiter.acquire()
  try {
    const source = await readSource(raw)
    const output = await sharp(source, { animated: false })
      .rotate()
      .resize({ width, withoutEnlargement: true, fit: 'inside' })
      .webp({ quality, effort: 4 })
      .toBuffer()
    await fs.mkdir(CACHE_DIR, { recursive: true })
    const tmp = `${target}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`
    await fs.writeFile(tmp, output)
    await fs.rename(tmp, target).catch(async () => {
      await fs.unlink(tmp).catch(() => {})
    })
    return output
  } finally {
    limiter.release()
  }
}

const getOrBuild = (raw, width, quality, limiter) => {
  const { key, target } = cacheTargetFor(raw, width, quality)
  const running = inflight.get(key)
  if (running) return running
  const task = buildThumb(raw, width, quality, target, limiter)
  inflight.set(key, task)
  task.then(
    () => inflight.delete(key),
    () => inflight.delete(key)
  )
  return task
}

const resolveParams = async (width, quality) => {
  const settings = await getThumbSettings()
  const defaultWidth = Number(settings.listWidth) || 480
  const defaultQuality = Number(settings.quality) || 72
  const w = Math.min(1920, Math.max(64, Number.parseInt(width, 10) || defaultWidth))
  const q = Math.min(85, Math.max(50, Number.parseInt(quality, 10) || defaultQuality))
  return { settings, width: w, quality: q }
}

// 相册首屏预生成：列表接口返回后立刻预热前几张缩略图，用户滚动到再由浏览器命中缓存
export const prewarmDisplay = async (urls, options = {}) => {
  try {
    const settings = await getThumbSettings()
    if (settings.enabled === false) return
    const { width, quality } = await resolveParams(options.width, options.quality)
    const list = [...new Set((urls || []).map((item) => String(item || '').trim()).filter(Boolean))]
    for (const raw of list.slice(0, 40)) {
      if (!/^https?:\/\//i.test(raw)) continue
      if (/\.(gif|svg)(\?|$)/i.test(raw)) continue
      if (/\.(mp4|m3u8|mov|webm)(\?|$)/i.test(raw)) continue
      const { key, target } = cacheTargetFor(raw, width, quality)
      if (inflight.has(key)) continue
      if (await isCached(target)) continue
      getOrBuild(raw, width, quality, prewarmLimiter).catch(() => {})
      // 让出事件循环，用户侧的请求可以插队进入队列
      await new Promise((resolve) => setTimeout(resolve, 20))
    }
  } catch {
    // 预生成失败不影响正常请求
  }
}

router.get('/display', async (req, res) => {
  const raw = String(req.query.url || '').trim()
  if (!raw) return res.status(400).json({ error: 'url is required' })
  if (/\.(gif|svg)(\?|$)/i.test(raw)) return res.redirect(302, raw)

  const { settings, width, quality } = await resolveParams(req.query.w, req.query.q)
  if (settings.enabled === false) return res.redirect(302, raw)

  const { target } = cacheTargetFor(raw, width, quality)
  if (await isCached(target)) {
    res.set('Cache-Control', 'public, max-age=31536000, immutable')
    res.set('X-Display-Cache', 'hit')
    return res.type('image/webp').sendFile(target)
  }

  try {
    const output = await getOrBuild(raw, width, quality, requestLimiter)
    res.set('Cache-Control', 'public, max-age=31536000, immutable')
    res.set('X-Display-Cache', 'built')
    return res.type('image/webp').send(output)
  } catch (error) {
    console.warn('display image failed:', error?.message || error)
    return res.status(404).json({ error: 'display image unavailable' })
  }
})

export default router
