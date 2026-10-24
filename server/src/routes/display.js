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
const MAX_CONCURRENT = 4
let activeJobs = 0
const waiters = []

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

const acquireSlot = () => {
  if (activeJobs < MAX_CONCURRENT) {
    activeJobs += 1
    return Promise.resolve()
  }
  return new Promise((resolve) => waiters.push(resolve))
}

const releaseSlot = () => {
  const next = waiters.shift()
  if (next) return next()
  activeJobs = Math.max(0, activeJobs - 1)
}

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

router.get('/display', async (req, res) => {
  const raw = String(req.query.url || '').trim()
  if (!raw) return res.status(400).json({ error: 'url is required' })
  if (/\.(gif|svg)(\?|$)/i.test(raw)) return res.redirect(302, raw)

  const settings = await getThumbSettings()
  if (settings.enabled === false) return res.redirect(302, raw)

  const defaultWidth = Number(settings.listWidth) || 480
  const width = Math.min(1920, Math.max(64, Number.parseInt(req.query.w, 10) || defaultWidth))
  const defaultQuality = Number(settings.quality) || 72
  const quality = Math.min(85, Math.max(50, Number.parseInt(req.query.q, 10) || defaultQuality))

  const key = crypto.createHash('sha256').update(`${raw}|${width}|${quality}`).digest('hex')
  const target = path.join(CACHE_DIR, `${key}.webp`)
  try {
    const cached = await fs.stat(target)
    if (cached.size > 0) {
      res.set('Cache-Control', 'public, max-age=31536000, immutable')
      return res.type('image/webp').sendFile(target)
    }
  } catch { /* 缓存未命中 */ }

  await acquireSlot()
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
    res.set('Cache-Control', 'public, max-age=31536000, immutable')
    return res.type('image/webp').send(output)
  } catch (error) {
    console.warn('display image failed:', error?.message || error)
    return res.status(404).json({ error: 'display image unavailable' })
  } finally {
    releaseSlot()
  }
})

export default router
