import express from 'express'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { User } from '../models/User.js'
import { Image } from '../models/Image.js'
import { deleteImage } from '../utils/deleteImage.js'
import os from 'os'
import mongoose from 'mongoose'
import NodeCache from 'node-cache'
import { InviteCode } from '../models/InviteCode.js'
import crypto from 'crypto'
import Papa from 'papaparse'
import { Album } from '../models/Album.js'
import { AlbumFollow } from '../models/AlbumFollow.js'
import { AlbumAccessRequest } from '../models/AlbumAccessRequest.js'
import { DuplicateUpload } from '../models/DuplicateUpload.js'
import { StorageGroup } from '../models/StorageGroup.js'
import { sanitizeTags, TAGS_MAX_COUNT } from '../utils/tags.js'
import { Config } from '../models/Config.js'
import { NotionSync } from '../models/NotionSync.js'
import { getNotionContext, pushImage, listImages } from '../services/notion.js'
import { Agent } from '../models/Agent.js'
import { ModelConfig } from '../models/ModelConfig.js'
import { ChatHistory } from '../models/ChatHistory.js'
import { maskSecret } from '../utils/crypto.js'
import { ImportTask } from '../models/ImportTask.js'
import { ZipImportJob } from '../models/ZipImportJob.js'
import { Notification } from '../models/Notification.js'
import { validateQueryPlan, DB_QUERY_RULES_HINT, COLLECTION_FIELDS } from '../utils/dbQueryValidator.js'
import { LinkEntry } from '../models/LinkEntry.js'
import { LinkSchedule } from '../models/LinkSchedule.js'
import { normalizeSlug } from '../utils/domain.js'
import { attachCoverFallback } from '../utils/cover.js'
import { appearDayKey, appearDayOffset, shanghaiDayKey, shanghaiDayStart } from '../utils/albumCutoff.js'
import { getParseBase, parseShareUrl } from './parse.js'

const DAY_MS = 24 * 60 * 60 * 1000
import { sendTestMail } from '../utils/mailer.js'
import { getCaptureTime } from '../utils/exif.js'
import { computePhash } from '../utils/phash.js'
import { xhsRequest } from '../services/xhsClient.js'
import { APP_VERSION } from '../version.js'
import sharp from 'sharp'
import fs from 'fs/promises'
import path from 'path'
import bcrypt from 'bcryptjs'
import axios from 'axios'
import { ZipArchive } from 'archiver'
import { createWriteStream } from 'fs'
import {
  startOfShanghaiDay,
  startOfShanghaiWeek,
  startOfShanghaiMonth
} from '../utils/shanghaiTime.js'

const router = express.Router()

// 由接口地址推导模型列表地址（纯函数）
// openai：去掉末段 chat/completions（若有）后拼 models；custom：去掉最后一个路径段后拼 models
export const resolveModelsUrl = (endpoint, protocol = 'openai') => {
  let base = String(endpoint || '').trim().replace(/[?#].*$/, '').replace(/\/+$/, '')
  if (protocol === 'openai') {
    base = base.replace(/\/chat\/completions$/, '').replace(/\/completions$/, '')
    return `${base}/models`
  }
  const protocolIdx = base.indexOf('//')
  const lastSlash = base.lastIndexOf('/')
  if (lastSlash > protocolIdx + 2) base = base.slice(0, lastSlash)
  return `${base}/models`
}

// 由接口地址归一出对话地址（纯函数）：已带 /chat/completions 原样返回，否则拼接
export const resolveChatUrl = (endpoint) => {
  const base = String(endpoint || '').trim().replace(/[?#].*$/, '').replace(/\/+$/, '')
  if (/\/chat\/completions$/.test(base)) return base
  return `${base}/chat/completions`
}

// 解析模型列表响应：数组或 {data:[...]}，元素为字符串或 {id|name}
export const parseModelsResponse = (data) => {
  const list = Array.isArray(data) ? data : Array.isArray(data?.data) ? data.data : null
  if (!list) return null
  return list
    .map((item) => (typeof item === 'string' ? item : item?.id || item?.name))
    .filter(Boolean)
}

// 校验 http/https URL
const isValidHttpUrl = (value) => {
  try {
    const u = new URL(String(value).trim())
    return ['http:', 'https:'].includes(u.protocol)
  } catch {
    return false
  }
}

// 解析请求所用密钥：优先请求体，其次按 id 取库内已存密钥（编辑态未改密钥场景）
const resolveRequestApiKey = async (apiKey, id) => {
  const inline = String(apiKey || '').trim()
  if (inline) return inline
  if (id) {
    const stored = await ModelConfig.findOne({ _id: id, deletedAt: null })
    if (stored) return stored.getApiKey()
  }
  return ''
}

// 校验存储组可绑定：必须存在且启用；空值归一为 null
const normalizeStorageGroupId = async (value) => {
  if (value === undefined) return undefined
  if (value === null || value === '') return null
  const group = await StorageGroup.findById(value)
  if (!group) {
    throw new Error('存储组不存在')
  }
  if (!group.enabled) {
    throw new Error('存储组未启用')
  }
  return group._id
}

// 创建缓存实例，设置缓存时间为60秒
const statsCache = new NodeCache({ stdTTL: 60 })

// 多级筛选条件构建：type/tags/albumId/username/dateFrom-dateTo/searchQuery 以 AND 组合
// 返回 { conditions, notFound }，notFound=true 表示指定用户名不存在（结果必为空）
const buildImageConditions = async (body = {}) => {
  const { searchQuery, type, tags, albumId, username, dateFrom, dateTo, mediaType } = body
  const conditions = []
  if (type) {
    conditions.push({ type: String(type).trim() })
  }
  // 媒体类型筛选（与存储类型 type 相互独立）；无 mediaType 字段的存量记录按图片处理
  if (mediaType && mediaType !== 'all') {
    const mt = String(mediaType).trim()
    if (mt === 'image') {
      conditions.push({ $or: [{ mediaType: 'image' }, { mediaType: { $exists: false } }, { mediaType: null }] })
    } else if (mt === 'video') {
      conditions.push({ mediaType: 'video' })
    }
  }
  if (tags) {
    const tagList = (Array.isArray(tags) ? tags : String(tags).split(','))
      .map(t => String(t).trim()).filter(Boolean)
    if (tagList.length > 0) conditions.push({ tags: { $in: tagList } })
  }
  if (albumId === 'none') {
    conditions.push({ album: null })
  } else if (albumId && mongoose.isValidObjectId(albumId)) {
    conditions.push({ album: albumId })
  }
  if (username && String(username).trim()) {
    const owner = await User.findOne({ username: String(username).trim() })
    if (!owner) return { conditions: [], notFound: true }
    conditions.push({ user: owner._id })
  }
  if (dateFrom || dateTo) {
    // 日期按北京时间口径解释：YYYY-MM-DD 的 00:00:00+08:00 起止
    const range = {}
    if (dateFrom) range.$gte = new Date(`${dateFrom}T00:00:00+08:00`).getTime()
    if (dateTo) range.$lte = new Date(`${dateTo}T23:59:59.999+08:00`).getTime()
    if (range.$gte !== undefined || range.$lte !== undefined) conditions.push({ date: range })
  }
  if (searchQuery) {
    conditions.push({
      $or: [
        { name: { $regex: searchQuery, $options: 'i' } },
        { filename: { $regex: searchQuery, $options: 'i' } },
        { md5: { $regex: searchQuery, $options: 'i' } },
        { sha1: { $regex: searchQuery, $options: 'i' } },
        { remarks: { $regex: searchQuery, $options: 'i' } },
        { ip: { $regex: searchQuery, $options: 'i' } },
        { tags: { $regex: searchQuery, $options: 'i' } }
      ]
    })
  }
  return { conditions, notFound: false }
}

// 格式化文件大小
const formatSize = (bytes) => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

// 格式化运行时间
const formatUptime = (seconds) => {
  const days = Math.floor(seconds / (3600 * 24))
  const hours = Math.floor((seconds % (3600 * 24)) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = Math.floor(seconds % 60)
  const parts = []
  if (days > 0) parts.push(`${days}天`)
  if (hours > 0) parts.push(`${hours}小时`)
  if (minutes > 0) parts.push(`${minutes}分钟`)
  if (secs > 0) parts.push(`${secs}秒`)
  return parts.join(' ') || '0秒'
}

// 获取所有用户列表
router.post('/users', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { page, limit, username } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const query = {}
    if (username) {
      query.username = { $regex: username, $options: 'i' }
    }
    // 查询用户
    const users = await User.find(query, '-password')
      .skip(skip)
      .limit(limitMath)
    const total = await User.countDocuments(query)
    res.json({ users, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 删除任意用户
router.delete('/users/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    // 查询当前用户信息
    const userInfo = await User.findById(id)
    if (!userInfo) {
      return res.status(404).json({ error: '用户不存在' })
    }
    if (userInfo.founder) {
      return res.status(403).json({ error: '无法删除创始人账号' })
    }
    // 删除账号
    await User.deleteOne({ _id: id })
    res.json({ message: '删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 更新用户数据
router.patch('/users/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const updates = req.body
    const allowedUpdates = ['username', 'email', 'role', 'status', 'password', 'storageGroupId']
    const actualUpdates = {}
    Object.keys(updates).forEach(key => {
      if (allowedUpdates.includes(key)) {
        actualUpdates[key] = updates[key]
      }
    })
    // 存储组单独校验，与 role 权限字段互不影响
    if ('storageGroupId' in actualUpdates) {
      try {
        actualUpdates.storageGroupId = await normalizeStorageGroupId(actualUpdates.storageGroupId)
      } catch ({ message }) {
        return res.status(400).json({ error: message })
      }
    }
    // 如果没有要更新的字段，直接返回
    if (Object.keys(actualUpdates).length === 0) {
      return res.status(400).json({ error: '没有要更新的字段' })
    }
    // 查询当前用户信息，需要检查 founder 状态
    const user = await User.findById(id)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    if (user.founder) {
      if (actualUpdates.role !== undefined && actualUpdates.role !== user.role) {
        return res.status(403).json({ error: '无法修改创始人角色' })
      }
      if (actualUpdates.status !== undefined && actualUpdates.status !== user.status) {
        return res.status(403).json({ error: '无法修改创始人状态' })
      }
      // 创始人只允许通过此接口修改用户名、邮箱、头像、密码
      const founderAllowedUpdates = ['username', 'email', 'avatar', 'password', 'storageGroupId']
      const founderActualUpdates = {}
      Object.keys(actualUpdates).forEach(key => {
        if (founderAllowedUpdates.includes(key)) {
          founderActualUpdates[key] = actualUpdates[key]
        }
      })
      // 只应用允许创始人修改的字段
      Object.assign(user, founderActualUpdates)
    } else {
      // 非创始人用户，应用所有允许更新的字段
      Object.assign(user, actualUpdates)
    }
    // 检查更新后的用户名或邮箱是否已存在
    if (actualUpdates.username && actualUpdates.username !== user.username) {
      const existingUsername = await User.findOne({ username: actualUpdates.username, _id: { $ne: id } })
      if (existingUsername) {
        return res.status(400).json({ error: '用户名已存在' })
      }
    }
    if (actualUpdates.email && actualUpdates.email !== user.email) {
      const existingEmail = await User.findOne({ email: actualUpdates.email, _id: { $ne: id } })
      if (existingEmail) {
        return res.status(400).json({ error: '邮箱已被注册' })
      }
    }
    if (actualUpdates.password) {
      if (actualUpdates.password.length < 6) {
        return res.status(400).json({ error: '密码长度不能小于6个字符' })
      }
      user.password = actualUpdates.password
    }
    await user.save()
    // 返回更新后的用户信息
    const updatedUser = await User.findById(user._id).select('-password')
    res.json({ message: '用户数据更新成功', user: updatedUser })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取所有图片
router.post('/images', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { page, limit } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const { conditions, notFound } = await buildImageConditions(req.body)
    if (notFound) return res.json({ images: [], total: 0 })
    const query = conditions.length > 0 ? { $and: conditions } : {}
    const images = await Image.find(query)
      .sort({ date: -1 })
      .populate('user', 'username')
      .populate('album', 'name permission')
      .skip(skip)
      .limit(limitMath)
    // 获取总数
    const total = await Image.countDocuments(query)
    res.json({ images, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 按 MD5 精确查重（SQ 小程序上传去重使用；服务令牌同样可调用）
router.post('/images/check-md5', auth, checkRole(['admin']), async (req, res) => {
  try {
    const md5 = String(req.body?.md5 || '').trim().toLowerCase()
    const albumId = String(req.body?.albumId || '').trim()
    if (!/^[a-f0-9]{32}$/.test(md5)) {
      return res.status(400).json({ error: 'md5 格式不正确' })
    }
    if (albumId && !mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 无效' })
    }
    const query = { md5 }
    if (albumId) query.album = albumId
    const image = await Image.findOne(query)
      .select('name thumb url md5 status album createdAt')
      .populate('album', 'name')
      .lean()
    res.json({ exists: Boolean(image), image: image || null })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})


router.post('/images/facets', auth, checkRole(['admin']), async (req, res) => {
  try {
    const [tagList, albums, types] = await Promise.all([
      Image.distinct('tags'),
      Album.find({}, 'name').sort({ name: 1 }).limit(1000).lean(),
      Image.distinct('type')
    ])
    res.json({
      tags: tagList.filter(Boolean).sort((a, b) => a.localeCompare(b, 'zh-CN')),
      albums: albums.map(a => ({ _id: String(a._id), name: a.name })),
      types: types.filter(Boolean)
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 相对路径按站点 URL 拼为绝对地址；已绝对或缺站点配置时按原样返回
const absoluteUrl = (siteUrl, value) => {
  if (!value) return ''
  const str = String(value)
  if (/^https?:\/\//i.test(str)) return str
  if (!siteUrl) return str
  return `${String(siteUrl).replace(/\/+$/, '')}${str.startsWith('/') ? '' : '/'}${str}`
}

// 导出共用查询：列表同款筛选 + 可选选中 id 集合（交集）
const buildExportQuery = async (body = {}) => {
  const { conditions, notFound } = await buildImageConditions(body)
  if (notFound) return { empty: true, query: {} }
  const query = conditions.length > 0 ? { $and: conditions } : {}
  const imageIds = Array.isArray(body.imageIds)
    ? body.imageIds.filter(id => mongoose.isValidObjectId(id))
    : []
  if (imageIds.length > 0) query._id = { $in: imageIds }
  return { empty: false, query }
}

// 导出链接清单：CSV（UTF-8 BOM），列固定九项
const CSV_EXPORT_FIELDS = ['名称', '文件名', '主文件链接', '原图链接', 'R2链接', 'Telegram链接', '存储类型', '大小', '创建时间']

router.post('/images/export-links', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { empty, query } = await buildExportQuery(req.body || {})
    const config = await Config.findOne()
    const siteUrl = config?.site?.url
    const rows = []
    if (!empty) {
      const cursor = Image.find(query)
        .select('name filename url originalUrl r2Url telegramUrl type size date')
        .sort({ date: -1 })
        .lean()
        .cursor()
      for await (const doc of cursor) {
        rows.push([
          doc.name || '',
          doc.filename || '',
          absoluteUrl(siteUrl, doc.url),
          absoluteUrl(siteUrl, doc.originalUrl),
          absoluteUrl(siteUrl, doc.r2Url),
          absoluteUrl(siteUrl, doc.telegramUrl),
          doc.type || '',
          doc.size != null ? String(doc.size) : '',
          doc.date ? new Date(doc.date).toISOString() : ''
        ])
      }
    }
    const csv = '\uFEFF' + Papa.unparse({ fields: CSV_EXPORT_FIELDS, data: rows })
    if (!siteUrl) res.set('X-Export-Warning', 'site-url-missing')
    res.set('Content-Type', 'text/csv; charset=utf-8')
    res.set('Content-Disposition', `attachment; filename="images-export-${Date.now()}.csv"`)
    res.send(csv)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 导出文件包：流式 zip；上限默认 300 张（可用 ZIP_EXPORT_LIMIT 调整），远端源先落临时文件，失败跳过计数
const ZIP_EXPORT_LIMIT = Math.max(1, Number(process.env.ZIP_EXPORT_LIMIT) || 300)
const ZIP_REMOTE_BUDGET = 1024 * 1024 * 1024

router.post('/images/export-zip', auth, checkRole(['admin']), async (req, res) => {
  const tmpRoot = path.join(os.tmpdir(), `stb-zip-${Date.now()}-${process.pid}`)
  let archive = null
  const cleanup = () => {
    fs.rm(tmpRoot, { recursive: true, force: true }).catch(() => {})
  }
  try {
    const { empty, query } = await buildExportQuery(req.body || {})
    const docs = empty
      ? []
      : await Image.find(query)
          .select('name filename url filePath originalUrl r2Url telegramUrl type size date mediaType')
          .sort({ date: -1 })
          .limit(ZIP_EXPORT_LIMIT + 1)
          .lean()
    if (docs.length > ZIP_EXPORT_LIMIT) {
      return res.status(400).json({
        error: `导出文件包单次最多 ${ZIP_EXPORT_LIMIT} 张，请缩小筛选范围或使用「导出链接清单」`
      })
    }
    if (docs.length === 0) return res.status(400).json({ error: '当前筛选没有可导出的图片' })
    const config = await Config.findOne()
    const siteUrl = config?.site?.url

    await fs.mkdir(tmpRoot, { recursive: true })
    const entries = []
    const usedNames = new Set()
    let skipped = 0
    let tmpBytes = 0
    let seq = 0
    const uniqueName = raw => {
      const base = path.basename(String(raw || 'image')).replace(/[\\/:*?"<>|]+/g, '_') || 'image'
      let name = base
      let n = 1
      while (usedNames.has(name)) {
        const ext = path.extname(base)
        name = `${path.basename(base, ext)}(${n})${ext}`
        n += 1
      }
      usedNames.add(name)
      return name
    }

    for (const doc of docs) {
      try {
        const fallbackName = doc.filename || doc.name || String(doc._id)
        if (doc.type === 'local' && doc.filePath) {
          const localPath = path.join(process.cwd(), doc.filePath)
          try {
            await fs.access(localPath)
            entries.push({ name: uniqueName(fallbackName), file: localPath })
            continue
          } catch {
            // 本地文件缺失时按远端副本回退
          }
        }
        const candidates = [doc.url, doc.originalUrl, doc.r2Url]
          .map(value => absoluteUrl(siteUrl, value))
          .filter(Boolean)
        if (candidates.length === 0 || tmpBytes >= ZIP_REMOTE_BUDGET) {
          skipped += 1
          continue
        }
        let fetched = false
        for (const remote of candidates) {
          if (fetched) break
          try {
            const resp = await axios.get(remote, { responseType: 'stream', timeout: 20000, maxRedirects: 5 })
            const tmpFile = path.join(tmpRoot, `r${seq++}`)
            await new Promise((resolve, reject) => {
              const ws = createWriteStream(tmpFile)
              resp.data.pipe(ws)
              ws.on('finish', resolve)
              ws.on('error', reject)
              resp.data.on('error', reject)
            })
            tmpBytes += (await fs.stat(tmpFile)).size
            entries.push({ name: uniqueName(fallbackName), file: tmpFile })
            fetched = true
          } catch {
            // 当前副本不可达，尝试下一个副本地址
          }
        }
        if (!fetched) skipped += 1
      } catch {
        skipped += 1
      }
    }

    if (entries.length === 0) {
      cleanup()
      return res.status(400).json({ error: '所选图片的文件均无法读取，无法生成文件包' })
    }

    res.set('Content-Type', 'application/zip')
    res.set('Content-Disposition', `attachment; filename="images-export-${Date.now()}.zip"`)
    res.set('X-Export-Skipped', String(skipped))

    archive = new ZipArchive({ zlib: { level: 6 } })
    archive.on('error', err => {
      if (!res.headersSent) res.status(500).json({ error: err.message })
      else res.destroy(err)
      cleanup()
    })
    res.on('close', () => {
      if (!res.writableEnded && archive) {
        try { archive.abort() } catch { /* 已中止 */ }
      }
      cleanup()
    })
    for (const entry of entries) archive.file(entry.file, { name: entry.name })
    archive.pipe(res)
    await archive.finalize()
  } catch ({ message }) {
    cleanup()
    if (!res.headersSent) res.status(500).json({ error: message })
  }
})

// 回填拍摄时间：EXIF 优先，本地文件缺失回退上传时间
router.post('/images/backfill-captured-at', auth, checkRole(['admin']), async (req, res) => {
  try {
    const cursor = Image.find({ capturedAt: null }).select('_id filePath createdAt').lean().cursor()
    let processed = 0
    let fromExif = 0
    let fromUpload = 0
    for await (const doc of cursor) {
      let capturedAt = null
      if (doc.filePath) {
        try {
          await fs.access(doc.filePath)
          capturedAt = await getCaptureTime(doc.filePath)
        } catch { /* 本地文件缺失回退上传时间 */ }
      }
      if (capturedAt) {
        fromExif++
      } else {
        capturedAt = doc.createdAt
        fromUpload++
      }
      await Image.updateOne({ _id: doc._id }, { $set: { capturedAt } })
      processed++
    }
    res.json({ processed, fromExif, fromUpload })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 为缺少感知指纹的存量图片回填指纹；本地文件优先，缺失时回退远端副本，可重复执行
router.post('/images/backfill-phash', auth, checkRole(['admin']), async (req, res) => {
  const tmpRoot = path.join(os.tmpdir(), `stb-phash-${Date.now()}-${process.pid}`)
  try {
    await fs.mkdir(tmpRoot, { recursive: true })
    const config = await Config.findOne()
    const siteUrl = config?.site?.url
    const cursor = Image.find({ phash: null, mediaType: { $ne: 'video' } })
      .select('type filePath originalPath originalUrl url r2Url')
      .lean()
      .cursor()
    let processed = 0
    let fromLocal = 0
    let fromRemote = 0
    let skipped = 0
    let failed = 0
    let seq = 0
    for await (const doc of cursor) {
      let sourcePath = null
      let sourceKind = 'local'
      let tmpFile = null
      try {
        if (doc.type === 'local') {
          for (const rel of [doc.originalPath, doc.filePath].filter(Boolean)) {
            const local = path.join(process.cwd(), rel)
            try {
              await fs.access(local)
              sourcePath = local
              break
            } catch { /* 当前副本缺失，尝试下一个 */ }
          }
        }
        if (!sourcePath) {
          const candidates = [doc.originalUrl, doc.url, doc.r2Url]
            .map(value => absoluteUrl(siteUrl, value))
            .filter(Boolean)
          for (const remote of candidates) {
            if (sourcePath) break
            try {
              const resp = await axios.get(remote, { responseType: 'stream', timeout: 20000, maxRedirects: 5 })
              tmpFile = path.join(tmpRoot, `p${seq++}`)
              await new Promise((resolve, reject) => {
                const ws = createWriteStream(tmpFile)
                resp.data.pipe(ws)
                ws.on('finish', resolve)
                ws.on('error', reject)
                resp.data.on('error', reject)
              })
              sourcePath = tmpFile
              sourceKind = 'remote'
            } catch { /* 当前副本不可达，尝试下一个副本地址 */ }
          }
        }
        if (!sourcePath) {
          skipped++
          continue
        }
        const phash = await computePhash(sourcePath)
        await Image.updateOne({ _id: doc._id }, { $set: { phash } })
        processed++
        if (sourceKind === 'remote') fromRemote++
        else fromLocal++
      } catch {
        failed++
      } finally {
        if (tmpFile) await fs.unlink(tmpFile).catch(() => {})
      }
    }
    res.json({ processed, fromLocal, fromRemote, skipped, failed })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  } finally {
    fs.rm(tmpRoot, { recursive: true, force: true }).catch(() => {})
  }
})

// 单张图片推送 Notion
router.post('/images/:id/push-notion', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const ctx = getNotionContext(config)
    if (!ctx.ready) {
      return res.status(400).json({ error: ctx.error })
    }
    const image = await Image.findById(req.params.id)
      .populate('user', 'username')
      .populate('album', 'name')
    if (!image) {
      return res.status(404).json({ error: '图片不存在' })
    }
    try {
      const result = await pushImage(image, ctx)
      res.json({
        message: result.updated ? '已更新 Notion 行' : '已推送至 Notion',
        pageId: result.pageId
      })
    } catch (error) {
      res.status(502).json({ error: `Notion 推送失败：${error.message}` })
    }
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

const NOTION_BATCH_LIMIT = 500

// 按当前筛选结果批量推送 Notion；retryOnlyFailed=true 时仅重推失败项
router.post('/images/push-notion-batch', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const ctx = getNotionContext(config)
    if (!ctx.ready) {
      return res.status(400).json({ error: ctx.error })
    }
    const { conditions, notFound } = await buildImageConditions(req.body)
    if (notFound) {
      return res.json({ succeeded: 0, failed: 0, skipped: 0, pending: 0, total: 0, failures: [] })
    }
    const query = conditions.length > 0 ? { $and: conditions } : {}
    // 先取筛选集全量 id 并排除已同步，最后截取单次上限，连续点击可推进剩余
    const allIds = (await Image.find(query).sort({ date: -1 }).select('_id').lean())
      .map((doc) => doc._id)
    const retryOnlyFailed = req.body?.retryOnlyFailed === true || req.body?.retryOnlyFailed === 'true'
    const syncedIds = new Set(
      (await NotionSync.find({
        image: { $in: allIds },
        status: 'synced',
        pageId: { $ne: '' }
      }).distinct('image')).map(String)
    )
    const pendingIds = allIds.filter((id) => !syncedIds.has(String(id)))
    let targets = pendingIds
    if (retryOnlyFailed) {
      const failedIds = new Set(
        (await NotionSync.find({ status: 'failed' }).distinct('image')).map(String)
      )
      targets = pendingIds.filter((id) => failedIds.has(String(id)))
    }
    const batchIds = targets.slice(0, NOTION_BATCH_LIMIT)
    const images = await Image.find({ _id: { $in: batchIds } })
      .sort({ date: -1 })
      .populate('user', 'username')
      .populate('album', 'name')

    let succeeded = 0
    const failures = []
    for (const image of images) {
      try {
        await pushImage(image, ctx)
        succeeded += 1
      } catch (error) {
        failures.push({ id: String(image._id), name: image.name || image.filename, error: error.message })
      }
    }
    res.json({
      succeeded,
      failed: failures.length,
      skipped: allIds.length - pendingIds.length,
      pending: targets.length - batchIds.length,
      total: batchIds.length,
      failures: failures.slice(0, 20),
      truncated: targets.length > batchIds.length
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 更新图片数据
router.patch('/images/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const updates = req.body
    // 允许修改备注、标签与计划可见日期
    const allowedUpdates = ['remarks', 'tags', 'publishAt']
    const actualUpdates = {}
    Object.keys(updates).forEach(key => {
      if (allowedUpdates.includes(key)) {
        actualUpdates[key] = updates[key]
      }
    })
    if (Object.keys(actualUpdates).length === 0) {
      return res.status(400).json({ error: '没有要更新的字段' })
    }
    if (actualUpdates.publishAt !== undefined) {
      if (actualUpdates.publishAt === null || actualUpdates.publishAt === '') {
        actualUpdates.publishAt = null
      } else {
        const parsed = new Date(actualUpdates.publishAt)
        if (Number.isNaN(parsed.getTime())) {
          return res.status(400).json({ error: '计划日期格式不正确' })
        }
        actualUpdates.publishAt = parsed
      }
    }
    if (actualUpdates.tags !== undefined) {
      if (!Array.isArray(actualUpdates.tags)) {
        return res.status(400).json({ error: '标签数据格式不正确' })
      }
      if (actualUpdates.tags.filter(t => typeof t === 'string' && t.trim()).length > TAGS_MAX_COUNT) {
        return res.status(400).json({ error: `标签数量不能超过 ${TAGS_MAX_COUNT} 个` })
      }
      actualUpdates.tags = sanitizeTags(actualUpdates.tags)
    }
    const image = await Image.findById(id)
    if (!image) {
      return res.status(404).json({ error: '图片不存在' })
    }
    Object.assign(image, actualUpdates)
    await image.save()
    // 返回更新后的图片信息 (重新 populate user 和 album)
    const updatedImage = await Image.findById(image._id)
      .populate('user', 'username')
      .populate('album', 'name permission')
    res.json({ message: '图片数据更新成功', image: updatedImage })
  } catch ({ message }) {
    console.error('Admin 更新图片数据失败:', message)
    res.status(500).json({ error: message })
  }
})

// 未来内容排期：按「会出现在相册的日期」聚合尚未展示的图片
// 可见性口径与相册会话一致：publishAt（计划日期）优先，未设置时回退 createdAt
router.post('/images/upcoming', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { albumId, dateMode = 'before_today_keep', days = 7, limitPerDay = 60 } = req.body || {}
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const mode = ['before_today_keep', 'before_today_expire', 'before_issue_keep', 'same_day_only'].includes(dateMode)
      ? dateMode
      : 'before_today_keep'
    const offset = appearDayOffset(mode)
    const windowDays = Math.min(Math.max(parseInt(days, 10) || 7, 1), 14)
    const perDay = Math.min(Math.max(parseInt(limitPerDay, 10) || 60, 1), 200)
    const todayStart = shanghaiDayStart(new Date())
    // 出现日期 = 可见日期 + offset，因此候选可见时间从 (今天 - offset) 开始
    const candidateStart = new Date(todayStart.getTime() - offset * DAY_MS)
    const query = {
      album: new mongoose.Types.ObjectId(albumId),
      status: { $nin: ['pending', 'rejected'] },
      $or: [
        { publishAt: { $gte: candidateStart } },
        { publishAt: null, createdAt: { $gte: candidateStart } }
      ]
    }
    const docs = await Image.find(query)
      .select('_id url thumb r2Url name filename mediaType width height size date createdAt publishAt status')
      .sort({ createdAt: 1 })
      .limit(3000)
      .lean()
    const todayKey = shanghaiDayKey(todayStart)
    const groups = new Map()
    let laterCount = 0
    for (const doc of docs) {
      const visibleAt = doc.publishAt || doc.createdAt || doc.date
      if (!visibleAt) continue
      const day = appearDayKey(visibleAt, mode)
      if (day < todayKey) continue
      const bucket = groups.get(day) || { day, count: 0, items: [] }
      bucket.count += 1
      if (bucket.items.length < perDay) bucket.items.push(doc)
      groups.set(day, bucket)
    }
    const days_list = Array.from(groups.values()).sort((a, b) => (a.day < b.day ? -1 : 1))
    // 超出窗口的未来内容只给数量，避免一次拉太多
    const windowEnd = shanghaiDayKey(new Date(todayStart.getTime() + windowDays * DAY_MS))
    const visibleDays = days_list.filter((item) => item.day < windowEnd)
    for (const item of days_list) {
      if (item.day >= windowEnd) laterCount += item.count
    }
    res.json({
      albumId: String(albumId),
      dateMode: mode,
      offset,
      today: todayKey,
      windowDays,
      total: visibleDays.reduce((sum, item) => sum + item.count, 0),
      laterCount,
      days: visibleDays
    })
  } catch ({ message }) {
    console.error('未来内容读取失败:', message)
    res.status(500).json({ error: message })
  }
})

// 批量调整计划日期：publishAt 为空表示恢复按上传时间计算
router.post('/images/publish', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { albumId, ids, publishAt } = req.body || {}
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const validIds = (Array.isArray(ids) ? ids : []).filter(id => mongoose.isValidObjectId(id))
    if (!validIds.length) {
      return res.status(400).json({ error: '请至少选择一张图片' })
    }
    let value = null
    if (publishAt !== undefined && publishAt !== null && publishAt !== '') {
      const parsed = new Date(publishAt)
      if (Number.isNaN(parsed.getTime())) {
        return res.status(400).json({ error: '计划日期格式不正确' })
      }
      value = parsed
    }
    const result = await Image.updateMany(
      { _id: { $in: validIds }, album: albumId },
      { $set: { publishAt: value } }
    )
    res.json({ affected: result.modifiedCount || 0, publishAt: value })
  } catch ({ message }) {
    console.error('计划日期调整失败:', message)
    res.status(500).json({ error: message })
  }
})

// 删除任意图片（albumId 可选：传入时校验图片属于该相册，供小程序端越权/越界防护）
router.delete('/images/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const { albumId } = req.query
    // 查询当前图片信息
    const imageInfo = await Image.findById(id)
    if (!imageInfo) {
      return res.status(404).json({ error: '图片不存在' })
    }
    if (albumId && String(imageInfo.album || '') !== String(albumId)) {
      return res.status(400).json({ error: '图片不属于该相册' })
    }
    await deleteImage(imageInfo, id)
    res.json({ message: '删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 批量校验图片归属相册（小程序端删除/编辑前的所有权检查，替代分页拉取）
router.post('/images/album-check', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { albumId, ids } = req.body || {}
    if (!mongoose.isValidObjectId(albumId) || !Array.isArray(ids)) {
      return res.status(400).json({ error: '参数错误' })
    }
    const validIds = ids.filter((id) => mongoose.isValidObjectId(id)).slice(0, 500)
    if (!validIds.length) return res.json({ ids: [] })
    const found = await Image.find({ _id: { $in: validIds }, album: albumId }).select('_id')
    res.json({ ids: found.map((doc) => String(doc._id)) })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 批量操作图片（相册图片页签）：移动 / 移出相册 / 公开 / 私密 / 删除
router.post('/images/batch', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { action, ids, targetAlbumId } = req.body || {}
    if (!Array.isArray(ids) || ids.length === 0) {
      return res.status(400).json({ error: '请至少选择一张图片' })
    }
    const validIds = ids.filter(id => mongoose.isValidObjectId(id))
    if (!validIds.length) {
      return res.status(400).json({ error: '图片 ID 格式错误' })
    }
    if (!['move', 'remove-album', 'public', 'private', 'delete'].includes(action)) {
      return res.status(400).json({ error: '无效的批量操作' })
    }
    if (action === 'move') {
      if (!mongoose.isValidObjectId(targetAlbumId)) {
        return res.status(400).json({ error: '目标相册 ID 格式错误' })
      }
      const album = await Album.findById(targetAlbumId)
      if (!album) {
        return res.status(404).json({ error: '目标相册不存在' })
      }
      const result = await Image.updateMany(
        { _id: { $in: validIds } },
        { $set: { album: album._id } }
      )
      return res.json({ affected: result.modifiedCount || 0 })
    }
    if (action === 'remove-album') {
      const result = await Image.updateMany(
        { _id: { $in: validIds } },
        { $set: { album: null } }
      )
      return res.json({ affected: result.modifiedCount || 0 })
    }
    if (action === 'public' || action === 'private') {
      const result = await Image.updateMany(
        { _id: { $in: validIds } },
        { $set: { isPublic: action === 'public' } }
      )
      return res.json({ affected: result.modifiedCount || 0 })
    }
    // delete：沿用单图删除逻辑（含存储清理），单张失败不影响其余
    let affected = 0
    for (const id of validIds) {
      try {
        const imageInfo = await Image.findById(id)
        if (!imageInfo) continue
        await deleteImage(imageInfo, id)
        affected += 1
      } catch (error) {
        console.error('批量删除图片失败:', id, error.message)
      }
    }
    res.json({ affected })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取系统统计信息
router.post('/stats', auth, checkRole(['admin']), async (req, res) => {
  try {
    // 检查缓存
    const cachedStats = statsCache.get('systemStats')
    if (cachedStats) {
      return res.json(cachedStats)
    }
    // 获取图片总存储大小
    const images = await Image.find({}, 'size')
    const totalSize = images.reduce((sum, img) => sum + (img.size || 0), 0)
    const { platform, arch, version, memoryUsage } = process
    // 获取系统信息
    const osInfo = {
      platform,
      arch,
      version,
      memory: memoryUsage(),
      cpus: os.cpus(),
      uptime: os.uptime(),
      totalmem: os.totalmem(),
      freemem: os.freemem(),
      hostname: os.hostname(),
      type: os.type(),
      release: os.release()
    }
    // 获取 MongoDB 版本和状态
    const mongoInfo = await mongoose.connection.db.admin().serverInfo()
    // 获取时间范围（统一按北京时间划日/周/月边界）
    const now = new Date()
    const today = startOfShanghaiDay(now)
    const weekStart = startOfShanghaiWeek(now)
    const monthStart = startOfShanghaiMonth(now)
    // 获取各时间段的图片数量
    const [userCount, imageCount, activeUsers, todayImages, weekImages, monthImages] = await Promise.all([
      User.countDocuments(),
      Image.countDocuments(),
      User.countDocuments({ status: 'active' }),
      Image.countDocuments({ date: { $gte: today } }),
      Image.countDocuments({ date: { $gte: weekStart } }),
      Image.countDocuments({ date: { $gte: monthStart } })
    ])
    const stats = {
      stats: [
        {
          name: '用户总数',
          value: userCount
        },
        {
          name: '图片总数',
          value: imageCount
        },
        {
          name: '活跃用户数',
          value: activeUsers
        },
        {
          name: '图片总存储',
          value: formatSize(totalSize)
        },
        {
          name: '今日上传',
          value: todayImages
        },
        {
          name: '本周上传',
          value: weekImages
        },
        {
          name: '本月上传',
          value: monthImages
        }
      ],
      system: [
        {
          name: '版本号',
          value: APP_VERSION
        },
        {
          name: '操作系统',
          value: `${osInfo.type} ${osInfo.release}`
        },
        {
          name: '系统架构',
          value: osInfo.arch
        },
        {
          name: 'Node.js版本',
          value: osInfo.version
        },
        {
          name: '系统运行时间',
          value: formatUptime(osInfo.uptime)
        },
        {
          name: '系统总内存',
          value: formatSize(osInfo.totalmem)
        },
        {
          name: '系统可用内存',
          value: formatSize(osInfo.freemem)
        },
        {
          name: 'Node.js内存使用',
          value: formatSize(osInfo.memory.heapUsed)
        },
        {
          name: 'CPU核心数',
          value: osInfo.cpus.length
        },
        {
          name: '主机名',
          value: osInfo.hostname
        },
        {
          name: 'MongoDB版本',
          value: mongoInfo.version
        }
      ]
    }
    // 设置缓存
    statsCache.set('systemStats', stats)
    res.json(stats)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 创建新用户
router.post('/users/create', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { username, email, password, role, storageGroupId } = req.body

    // 验证必填字段
    if (!username || !email || !password) {
      return res.status(400).json({ error: '用户名、邮箱和密码为必填项' })
    }

    // 校验存储组（与 role 无关）
    let normalizedGroupId = null
    if (storageGroupId) {
      try {
        normalizedGroupId = await normalizeStorageGroupId(storageGroupId)
      } catch ({ message }) {
        return res.status(400).json({ error: message })
      }
    }

    // 检查用户名是否已存在
    const existingUsername = await User.findOne({ username })
    if (existingUsername) {
      return res.status(400).json({ error: '用户名已存在' })
    }

    // 检查邮箱是否已存在
    const existingEmail = await User.findOne({ email })
    if (existingEmail) {
      return res.status(400).json({ error: '邮箱已被注册' })
    }

    // 创建新用户
    const user = new User({
      username,
      email,
      password,
      role: role || 'user',
      status: 'active',
      socialType: 'email',
      storageGroupId: normalizedGroupId
    })

    await user.save()
    res.json({ message: '用户创建成功', user: { ...user.toObject(), password: undefined } })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 生成邀请码
router.post('/invite-codes/generate', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { count = 1 } = req.body
    const codes = []

    for (let i = 0; i < count; i++) {
      const code = crypto.randomBytes(4).toString('hex').toUpperCase()
      const inviteCode = new InviteCode({ code })
      await inviteCode.save()
      codes.push(inviteCode)
    }

    res.json({ message: '邀请码生成成功', codes })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取邀请码列表
router.post('/invite-codes', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { page, limit } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const codes = await InviteCode.find()
      .populate('usedBy', 'username email')
      .sort({ createdAt: -1 })
      .skip(skip)
      .limit(limitMath)
    const total = await InviteCode.countDocuments()
    res.json({ codes, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 导出邀请码
router.get('/invite-codes/export', auth, checkRole(['admin']), async (req, res) => {
  try {
    // 获取邀请码数据并填充用户信息
    const codes = await InviteCode.find()
      .populate('usedBy', 'username email')
      .sort({ createdAt: -1 })
    // 构造 CSV 数据
    const csvData = codes.map(code => ({
      '邀请码': code.code,
      '状态': code.status === 'unused' ? '未使用' : '已使用',
      '使用人': code.usedBy ? `${code.usedBy.username} (${code.usedBy.email})` : '-',
      '使用时间': code.usedAt ? new Date(code.usedAt).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) : '-',
      '生成时间': new Date(code.createdAt).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
    }))
    res.setHeader('Content-Type', 'text/csv; charset=utf-8')
    res.setHeader('Content-Disposition', 'attachment; filename=invite-codes.csv')
    // 使用 papaparse 转换为 CSV 字符串
    let csv = Papa.unparse(csvData)
    // 添加 UTF-8 BOM，解决 Excel 乱码问题
    csv = '\ufeff' + csv
    res.send(csv)
  } catch ({ message }) {
    console.error('导出邀请码失败:', message) // 添加日志
    res.status(500).json({ error: message })
  }
})

// 删除邀请码
router.delete('/invite-codes/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    // 检查邀请码是否存在
    const inviteCodeInfo = await InviteCode.findById(id)
    if (!inviteCodeInfo) {
      return res.status(404).json({ error: '邀请码不存在' })
    }
    // 删除邀请码
    await InviteCode.deleteOne({ _id: id })
    res.json({ message: '邀请码删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取相册列表
router.post('/albums', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { page, limit, name, permission, username } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const query = {}
    if (name) {
      query.name = { $regex: name, $options: 'i' }
    }
    if (permission) {
      query.permission = permission
    }
    if (username) {
      const users = await User.find(
        { username: { $regex: username, $options: 'i' } },
        '_id'
      )
      const userIds = users.map(user => user._id)
      query.user = { $in: userIds }
    }
    // 查询相册列表，同时获取图片数量
    const albums = await Album.find(query)
      .select('-accessPassword')
      .sort({ createdAt: -1 })
      .populate('user', 'username')
      .populate('coverImage', 'thumb url')
      .skip(skip)
      .limit(limitMath)
      .lean()
    // 获取每个相册的图片数量
    const albumsWithCount = await Promise.all(
      albums.map(async (album) => {
        const imageCount = await Image.countDocuments({ album: album._id })
        return { ...album, imageCount }
      })
    )
    const total = await Album.countDocuments(query)
    await attachCoverFallback(albumsWithCount)
    res.json({ albums: albumsWithCount, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 聚合所有相册的白名单成员（全量列表）
router.get('/whitelist-members', auth, checkRole(['admin']), async (req, res) => {
  try {
    const username = String(req.query.username || '').trim()
    const albums = await Album.find({})
      .select('name whitelist')
      .populate('whitelist', 'username')
      .lean()
    const map = new Map()
    for (const album of albums) {
      for (const member of album.whitelist || []) {
        if (!member || !member._id) continue
        const id = String(member._id)
        let row = map.get(id)
        if (!row) {
          row = { _id: id, username: member.username || '', albumCount: 0, albums: [] }
          map.set(id, row)
        }
        row.albumCount += 1
        row.albums.push({ albumId: String(album._id), albumName: album.name })
      }
    }
    let members = Array.from(map.values()).sort((a, b) => String(a.username).localeCompare(String(b.username)))
    if (username) {
      const kw = username.toLowerCase()
      members = members.filter(m => String(m.username).toLowerCase().includes(kw))
    }
    res.json({ members, total: members.length })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 审核汇总（侧边栏角标数据源，与审核列表 status=pending 同口径）
router.get('/review-summary', auth, checkRole(['admin']), async (req, res) => {
  try {
    const [touristPending, accessPending, unread] = await Promise.all([
      Image.countDocuments({
        status: 'pending',
        $or: [
          { uploaderEmail: { $exists: true, $ne: null } },
          { reviewSource: { $exists: true, $ne: null } }
        ]
      }),
      AlbumAccessRequest.countDocuments({ status: 'pending' }),
      Notification.countDocuments({ readBy: { $ne: req.user._id } })
    ])
    res.json({ touristPending, accessPending, pendingTotal: touristPending + accessPending, unread })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 站内通知分页列表
router.get('/notifications', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit) || 20))
    const [items, total, unread] = await Promise.all([
      Notification.find({})
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .lean(),
      Notification.countDocuments({}),
      Notification.countDocuments({ readBy: { $ne: req.user._id } })
    ])
    res.json({ items, total, unread, page, limit })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 单条通知标记已读
router.patch('/notifications/:id/read', auth, checkRole(['admin']), async (req, res) => {
  try {
    if (!mongoose.isValidObjectId(req.params.id)) {
      return res.status(400).json({ error: '通知 ID 格式错误' })
    }
    await Notification.updateOne(
      { _id: req.params.id },
      { $addToSet: { readBy: req.user._id } }
    )
    const unread = await Notification.countDocuments({ readBy: { $ne: req.user._id } })
    res.json({ unread })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 全部通知标记已读
router.post('/notifications/read-all', auth, checkRole(['admin']), async (req, res) => {
  try {
    await Notification.updateMany(
      { readBy: { $ne: req.user._id } },
      { $addToSet: { readBy: req.user._id } }
    )
    res.json({ unread: 0 })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 搜索用户
router.post('/users/search', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { username } = req.body
    const query = username
      ? { username: { $regex: String(username), $options: 'i' } }
      : {}
    // 空搜索时返回最近注册的一批用户，供下拉直接选择
    const users = await User.find(query, 'username _id')
      .sort({ createdAt: -1 })
      .limit(50)
    const formattedUsers = users.map(user => ({
      value: user._id,
      label: user.username
    }))
    res.json({ users: formattedUsers })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 创建相册

const assertSlugAvailable = async (slug, albumId = null) => {
  if (!slug) return
  const query = { domainSlug: slug }
  if (albumId) query._id = { $ne: albumId }
  const exists = await Album.findOne(query).select('_id name').lean()
  if (exists) {
    const error = new Error(`后缀「${slug}」已被相册「${exists.name}」使用`)
    error.status = 409
    throw error
  }
}

router.post('/albums/new', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { userId, name, permission, accessPassword, domainSlug } = req.body
    if (!userId || !name || !permission) {
      return res.status(400).json({ error: '用户ID、相册名称和权限为必填项' })
    }
    const slug = domainSlug === undefined ? '' : normalizeSlug(domainSlug)
    if (slug === null) {
      return res.status(400).json({ error: '后缀格式不正确，仅支持 3-32 位小写字母、数字、连字符' })
    }
    await assertSlugAvailable(slug)
    if (!['public', 'private', 'restricted'].includes(permission)) {
      return res.status(400).json({ error: '无效的权限值' })
    }
    // 验证用户是否存在
    const user = await User.findById(userId)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 创建相册；reuseExisting 时同名同用户复用，避免链接导入重复建相册
    let album = null
    if (req.body.reuseExisting) {
      album = await Album.findOne({ user: userId, name: String(name).trim() })
    }
    if (!album) {
      album = new Album({
        user: userId,
        name,
        permission,
        ...(slug ? { domainSlug: slug } : {}),
        ...(typeof accessPassword === 'string' && accessPassword.trim()
          ? { accessPassword: await bcrypt.hash(accessPassword.trim(), 10) }
          : {})
      })
      await album.save()
    } else if (slug) {
      await assertSlugAvailable(slug, album._id)
      album.domainSlug = slug
      await album.save()
    }
    // 返回创建后的相册信息（包含用户信息）
    const createdAlbum = await Album.findById(album._id)
      .populate('user', 'username')
      .lean()
    res.json({ message: '相册创建成功', album: createdAlbum })
  } catch (error) {
    res.status(error?.status || 500).json({ error: error?.message || '操作失败' })
  }
})

// 更新相册
router.put('/albums/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const { name, permission, accessPassword, coverImage, allowTouristUpload, domainSlug } = req.body
    // 验证相册是否存在
    const album = await Album.findById(id)
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    // 验证权限值是否有效
    if (permission && !['public', 'private', 'restricted'].includes(permission)) {
      return res.status(400).json({ error: '无效的权限值' })
    }
    if (domainSlug !== undefined) {
      const slug = normalizeSlug(domainSlug)
      if (slug === null) {
        return res.status(400).json({ error: '后缀格式不正确，仅支持 3-32 位小写字母、数字、连字符' })
      }
      await assertSlugAvailable(slug, album._id)
      album.domainSlug = slug || undefined
    }
    // 游客上传开关：布尔值校验
    if (allowTouristUpload !== undefined) {
      if (typeof allowTouristUpload !== 'boolean') {
        return res.status(400).json({ error: 'allowTouristUpload 必须为布尔值' })
      }
      album.allowTouristUpload = allowTouristUpload
    }
    // 封面图片：null 清除，其余须为存在的图片 ID
    if (coverImage !== undefined) {
      if (coverImage === null) {
        album.coverImage = null
      } else if (mongoose.isValidObjectId(coverImage)) {
        const cover = await Image.findById(coverImage)
        if (!cover) {
          return res.status(404).json({ error: '封面图片不存在' })
        }
        album.coverImage = cover._id
      } else {
        return res.status(400).json({ error: '封面图片 ID 格式错误' })
      }
    }
    const prevPermission = album.permission
    // 更新相册信息
    if (name) album.name = name
    if (permission) album.permission = permission
    if (accessPassword === null) {
      album.accessPassword = null
    } else if (typeof accessPassword === 'string' && accessPassword.trim()) {
      album.accessPassword = await bcrypt.hash(accessPassword.trim(), 10)
    }
    // 降级为私有时清理关注与待审批申请
    if (album.permission === 'private' && prevPermission !== 'private') {
      await AlbumFollow.deleteMany({ album: album._id })
      await AlbumAccessRequest.updateMany(
        { album: album._id, status: 'pending' },
        { status: 'rejected', decidedAt: new Date() }
      )
      album.followerCount = 0
    }
    await album.save()
    // 返回更新后的相册信息
    const updatedAlbum = await Album.findById(album._id)
      .select('-accessPassword')
      .populate('user', 'username')
      .lean()
    res.json({ message: '相册更新成功', album: updatedAlbum })
  } catch (error) {
    res.status(error?.status || 500).json({ error: error?.message || '操作失败' })
  }
})

// 删除相册
router.delete('/albums/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    // 验证相册是否存在
    const album = await Album.findById(id)
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    await Image.updateMany(
      { album: id },
      { $set: { album: null } }
    )
    // 删除相册
    await Album.deleteOne({ _id: id })
    res.json({ message: '相册删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== 游客上传与访问申请全站审核队列（管理员） =====

// 全站游客上传审核队列（uploaderEmail 非空即游客上传）
router.get('/tourist-uploads', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit) || 20))
    // status 缺省取 pending，显式传空串表示不过滤状态（全部）
    const status = req.query.status === undefined ? 'pending' : String(req.query.status)
    // 进过审核队列的记录：历史游客上传按 uploaderEmail 识别，登录投递按 reviewSource 识别
    const filter = {
      $or: [
        { uploaderEmail: { $exists: true, $ne: null } },
        { reviewSource: { $exists: true, $ne: null } }
      ]
    }
    if (['pending', 'approved', 'rejected'].includes(status)) {
      filter.status = status
    }
    const [total, images] = await Promise.all([
      Image.countDocuments(filter),
      Image.find(filter)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .select('name thumb url status uploaderEmail createdAt album')
        .populate({
          path: 'album',
          select: 'name user',
          populate: { path: 'user', select: 'username' }
        })
        .lean()
    ])
    res.json({ images, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 跨相册重复上传：待管理员决定加入当前相册或忽略
router.get('/duplicate-uploads', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit) || 20))
    const status = req.query.status === undefined ? 'pending' : String(req.query.status)
    const filter = {}
    if (['pending', 'joined', 'ignored'].includes(status)) {
      filter.status = status
    }
    const [total, requests] = await Promise.all([
      DuplicateUpload.countDocuments(filter),
      DuplicateUpload.find(filter)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .populate({
          path: 'image',
          select: 'name thumb url status md5 album createdAt',
          populate: {
            path: 'album',
            select: 'name user',
            populate: { path: 'user', select: 'username' }
          }
        })
        .populate({
          path: 'targetAlbum',
          select: 'name user',
          populate: { path: 'user', select: 'username' }
        })
        .populate('sourceAlbum', 'name')
        .lean()
    ])
    res.json({ requests, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/duplicate-uploads/:id/decision', auth, checkRole(['admin']), async (req, res) => {
  try {
    const action = String(req.body?.action || '')
    if (!['join', 'ignore'].includes(action)) {
      return res.status(400).json({ error: '无效的操作' })
    }
    const request = await DuplicateUpload.findById(req.params.id)
    if (!request || request.status !== 'pending') {
      return res.status(404).json({ error: '重复请求不存在或已处理' })
    }
    if (action === 'join') {
      const [image, album] = await Promise.all([
        Image.findById(request.image),
        Album.findById(request.targetAlbum)
      ])
      if (!image) return res.status(404).json({ error: '重复图片已删除，无法加入相册' })
      if (!album) return res.status(404).json({ error: '目标相册已删除，无法加入' })
      if (image.status !== 'approved') {
        return res.status(400).json({ error: '该重复图片仍在审核中，请先到审核页处理' })
      }
      image.album = request.targetAlbum
      await image.save()
    }
    request.status = action === 'join' ? 'joined' : 'ignored'
    request.decidedBy = req.user._id
    request.decidedAt = new Date()
    await request.save()
    res.json({ ok: true, status: request.status })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 小程序渠道码：代理 XHS 后台渠道码接口，网页端与小程序共用同一份数据
router.get('/mini-channels', auth, checkRole(['admin']), async (req, res) => {
  try {
    const data = await xhsRequest('/api/wechat/mini/web/qrcodes', { method: 'GET' })
    res.json(data)
  } catch (error) {
    res.status(502).json({ error: error.message || '获取小程序渠道码失败' })
  }
})

router.post('/mini-channels', auth, checkRole(['admin']), async (req, res) => {
  try {
    const body = {
      name: String(req.body?.name || '').slice(0, 64),
      channel: String(req.body?.channel || '').slice(0, 64),
      code_type: String(req.body?.code_type || 'auto').slice(0, 16),
      page: String(req.body?.page || '').slice(0, 128),
      qr_url: String(req.body?.qr_url || '').slice(0, 2048)
    }
    if (req.body?.account_id) body.account_id = Number(req.body.account_id)
    if (req.body?.binding_id) body.binding_id = Number(req.body.binding_id)
    const data = await xhsRequest('/api/wechat/mini/web/qrcodes', {
      method: 'POST',
      body,
      timeout: 30000
    })
    res.json(data)
  } catch (error) {
    res.status(502).json({ error: error.message || '创建小程序渠道码失败' })
  }
})

router.put('/mini-channels/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const body = {}
    if (req.body?.name !== undefined) body.name = String(req.body.name || '').slice(0, 64)
    if (req.body?.enabled !== undefined) body.enabled = Boolean(req.body.enabled)
    if (req.body?.qr_url !== undefined) body.qr_url = String(req.body.qr_url || '').slice(0, 2048)
    const data = await xhsRequest(
      `/api/wechat/mini/web/qrcodes/${encodeURIComponent(req.params.id)}`,
      { method: 'PUT', body }
    )
    res.json(data)
  } catch (error) {
    res.status(502).json({ error: error.message || '更新小程序渠道码失败' })
  }
})

// 全站访问申请队列
router.get('/access-requests', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit) || 20))
    // status 缺省取 pending，显式传空串表示不过滤状态（全部）
    const status = req.query.status === undefined ? 'pending' : String(req.query.status)
    const filter = {}
    if (['pending', 'approved', 'rejected'].includes(status)) {
      filter.status = status
    }
    const [total, requests] = await Promise.all([
      AlbumAccessRequest.countDocuments(filter),
      AlbumAccessRequest.find(filter)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .populate('user', 'username avatar')
        .populate('album', 'name')
        .lean()
    ])
    res.json({ requests, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== AI 智能体 CRUD =====
router.get('/agents', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 20))
    const search = String(req.query.search || '').trim()
    const filter = { deletedAt: null }
    if (search) filter.name = { $regex: search, $options: 'i' }
    const [total, agents] = await Promise.all([
      Agent.countDocuments(filter),
      Agent.find(filter).sort({ createdAt: -1 }).skip((page - 1) * limit).limit(limit)
    ])
    const list = agents.map((a) => ({
      _id: a._id,
      name: a.name,
      skills: a.skills,
      enabled: a.enabled,
      modelConfigId: a.modelConfigId || null,
      createdAt: a.createdAt,
      updatedAt: a.updatedAt
    }))
    res.json({ agents: list, total, page, limit })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.get('/agents/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const agent = await Agent.findOne({ _id: req.params.id, deletedAt: null })
    if (!agent) return res.status(404).json({ error: '智能体不存在' })
    const cfg = agent.getApiConfig()
    res.json({
      _id: agent._id,
      name: agent.name,
      skills: agent.skills,
      // 密钥脱敏回显，不返回明文
      apiConfig: { ...cfg, apiKey: '', apiKeyMasked: maskSecret(cfg.apiKey) },
      modelConfigId: agent.modelConfigId || null,
      enabled: agent.enabled,
      createdAt: agent.createdAt,
      updatedAt: agent.updatedAt
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/agents', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { name, skills, apiConfig, enabled, modelConfigId } = req.body || {}
    if (!name || String(name).trim().length === 0) {
      return res.status(400).json({ error: '名称必填' })
    }
    if (!Array.isArray(skills) || skills.length === 0) {
      return res.status(400).json({ error: '技能列表非空' })
    }
    const existing = await Agent.findOne({ name: name.trim(), deletedAt: null })
    if (existing) {
      return res.status(409).json({ error: '名称已存在' })
    }
    let resolvedModelConfigId = null
    if (modelConfigId) {
      const mc = await ModelConfig.findOne({ _id: modelConfigId, deletedAt: null })
      if (!mc) return res.status(400).json({ error: '模型配置不存在' })
      resolvedModelConfigId = mc._id
    }
    const agent = new Agent({
      name: name.trim(),
      skills,
      apiConfig: {
        endpoint: apiConfig?.endpoint || '',
        apiKey: apiConfig?.apiKey || '',
        model: apiConfig?.model || 'gpt-4o',
        temperature: Number.isFinite(Number(apiConfig?.temperature)) ? Number(apiConfig.temperature) : 0.7,
        maxTokens: Number.isFinite(Number(apiConfig?.maxTokens)) ? Number(apiConfig.maxTokens) : 1024
      },
      modelConfigId: resolvedModelConfigId,
      enabled: enabled !== undefined ? Boolean(enabled) : true
    })
    await agent.save()
    res.status(201).json({
      _id: agent._id,
      name: agent.name,
      skills: agent.skills,
      enabled: agent.enabled,
      modelConfigId: agent.modelConfigId,
      createdAt: agent.createdAt
    })
  } catch ({ message }) {
    if (message && message.includes('validation')) {
      return res.status(400).json({ error: message })
    }
    if (message && message.includes('E11000')) {
      return res.status(409).json({ error: '名称已存在' })
    }
    res.status(500).json({ error: message })
  }
})

router.put('/agents/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const agent = await Agent.findOne({ _id: req.params.id, deletedAt: null })
    if (!agent) return res.status(404).json({ error: '智能体不存在' })
    const { name, skills, apiConfig, enabled, modelConfigId } = req.body || {}
    if (name !== undefined) {
      const dup = await Agent.findOne({ name: name.trim(), _id: { $ne: agent._id }, deletedAt: null })
      if (dup) return res.status(409).json({ error: '名称已存在' })
      agent.name = name.trim()
    }
    if (skills !== undefined) {
      if (!Array.isArray(skills) || skills.length === 0) {
        return res.status(400).json({ error: '技能列表非空' })
      }
      agent.skills = skills
    }
    if (apiConfig !== undefined) {
      // 密钥留空保持原值（取明文回填，由 pre-save 统一加密一次）
      const plainOldKey = agent.apiConfig?.apiKey ? agent.getApiConfig().apiKey : ''
      agent.apiConfig = {
        endpoint: apiConfig?.endpoint || '',
        apiKey: String(apiConfig?.apiKey || '').trim() || plainOldKey,
        model: apiConfig?.model || 'gpt-4o',
        temperature: Number.isFinite(Number(apiConfig?.temperature)) ? Number(apiConfig.temperature) : 0.7,
        maxTokens: Number.isFinite(Number(apiConfig?.maxTokens)) ? Number(apiConfig.maxTokens) : 1024
      }
    }
    if (modelConfigId !== undefined) {
      if (modelConfigId) {
        const mc = await ModelConfig.findOne({ _id: modelConfigId, deletedAt: null })
        if (!mc) return res.status(400).json({ error: '模型配置不存在' })
        agent.modelConfigId = mc._id
      } else {
        agent.modelConfigId = null
      }
    }
    if (enabled !== undefined) agent.enabled = Boolean(enabled)
    await agent.save()
    res.json({
      _id: agent._id,
      name: agent.name,
      skills: agent.skills,
      enabled: agent.enabled,
      modelConfigId: agent.modelConfigId,
      updatedAt: agent.updatedAt
    })
  } catch ({ message }) {
    if (message && message.includes('E11000')) {
      return res.status(409).json({ error: '名称已存在' })
    }
    res.status(500).json({ error: message })
  }
})

router.delete('/agents/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const agent = await Agent.findOne({ _id: req.params.id, deletedAt: null })
    if (!agent) return res.status(404).json({ error: '智能体不存在' })
    agent.deletedAt = new Date()
    await agent.save()
    res.json({ message: '已删除' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== db_query 辅助：两阶段查询协议（计划生成 → 校验执行 → 结果解读）=====
const callChatLLM = async (cfg, messages, { temperature = 0, maxTokens = 800 } = {}) => {
  const resp = await fetch(cfg.endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${cfg.apiKey}`
    },
    body: JSON.stringify({
      model: cfg.model,
      temperature,
      max_tokens: maxTokens,
      messages
    }),
    signal: AbortSignal.timeout(60000)
  })
  if (!resp.ok) {
    const errText = await resp.text().catch(() => '')
    throw new Error(`HTTP ${resp.status}: ${errText.slice(0, 200)}`)
  }
  const data = await resp.json()
  return data.choices?.[0]?.message?.content || ''
}

const extractJsonBlock = (text) => {
  const cleaned = String(text || '').replace(/```(?:json)?/gi, '').trim()
  const start = cleaned.indexOf('{')
  const end = cleaned.lastIndexOf('}')
  if (start < 0 || end <= start) return null
  try {
    return JSON.parse(cleaned.slice(start, end + 1))
  } catch {
    return null
  }
}

const requestDbQueryPlan = async (cfg, userText) => {
  const system =
    '你是数据库查询计划生成器。根据用户问题输出一个 JSON 对象，禁止输出任何其他文字。' +
    `格式：{"collection":"集合名","action":"count|find","filter":{},"limit":20,"fields":["字段名"]}。${DB_QUERY_RULES_HINT}`
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const out = await callChatLLM(cfg, [
      { role: 'system', content: system },
      { role: 'user', content: userText }
    ])
    const parsed = extractJsonBlock(out)
    if (parsed) return parsed
  }
  return null
}

const findModelByCollection = (collection) => {
  for (const model of Object.values(mongoose.models)) {
    if (model.collection.name === collection) return model
  }
  return null
}

const executeDbQueryPlan = async (plan) => {
  const Model = findModelByCollection(plan.collection)
  if (!Model) throw new Error(`集合 ${plan.collection} 未注册模型`)
  if (plan.action === 'count') {
    const total = await Model.countDocuments(plan.filter)
    return { total }
  }
  const query = Model.find(plan.filter).sort({ _id: -1 }).limit(plan.limit)
  if (plan.fields && plan.fields.length) {
    query.select(plan.fields.join(' '))
  } else {
    // 未给投影时按集合白名单兜底投影，避免整文档泄露敏感字段
    query.select(['_id', ...COLLECTION_FIELDS[plan.collection]].join(' '))
  }
  const rows = await query.lean()
  const total = await Model.countDocuments(plan.filter)
  return { total, rows }
}

const answerFromQueryResult = async (cfg, userText, plan, exec) => {
  const resultBrief = JSON.stringify(exec).slice(0, 6000)
  const out = await callChatLLM(
    cfg,
    [
      {
        role: 'system',
        content: '你是图床管理端 AI 助手。根据数据库查询计划与结果，用中文简洁回答用户问题，给出关键数字与结论，不要编造数据。'
      },
      {
        role: 'user',
        content: `用户问题：${userText}\n查询计划：${JSON.stringify(plan)}\n查询结果：${resultBrief}`
      }
    ],
    { temperature: 0.3, maxTokens: 1000 }
  )
  return out || `查询完成：${JSON.stringify(exec)}`
}

// ===== 对话图片多模态：站内相对路径转 data URL，外链原样传递 =====
const CHAT_IMAGE_MIME = {
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.bmp': 'image/bmp',
  '.svg': 'image/svg+xml'
}
const CHAT_IMAGE_MAX_BYTES = 10 * 1024 * 1024
const CHAT_MAX_IMAGES = 3

const toImageDataUrl = async (src) => {
  const raw = String(src || '').trim()
  if (!raw) return null
  if (/^https?:\/\//i.test(raw)) {
    return raw.length <= 8000 ? raw : null
  }
  if (!raw.startsWith('/')) return null
  const rel = path.posix.normalize(raw.replace(/^\/+/, ''))
  if (rel.startsWith('..')) return null
  const abs = path.resolve('uploads', rel.replace(/^uploads[\\/]/, ''))
  const uploadsRoot = path.resolve('uploads')
  if (!abs.startsWith(uploadsRoot + path.sep)) return null
  const mime = CHAT_IMAGE_MIME[path.extname(abs).toLowerCase()]
  if (!mime) return null
  const stat = await fs.stat(abs).catch(() => null)
  if (!stat || !stat.isFile() || stat.size > CHAT_IMAGE_MAX_BYTES) return null
  const buf = await fs.readFile(abs)
  return `data:${mime};base64,${buf.toString('base64')}`
}

const buildUserContent = async (text, imageList) => {
  if (!imageList.length) return text
  const parts = [{ type: 'text', text }]
  for (const src of imageList) {
    try {
      const dataUrl = await toImageDataUrl(src)
      if (dataUrl) parts.push({ type: 'image_url', image_url: { url: dataUrl } })
    } catch {
      // 单张解析失败跳过，其余继续
    }
  }
  return parts.length > 1 ? parts : text
}

// ===== AI 对话（SSE 流式，Notion 画廊内 AI 浏览对话）=====
router.post('/agents/:id/chat', auth, checkRole(['admin']), async (req, res) => {
  try {
    const agent = await Agent.findOne({ _id: req.params.id, deletedAt: null })
    if (!agent) return res.status(404).json({ error: '智能体不存在' })
    if (!agent.enabled) return res.status(400).json({ error: '智能体已禁用' })
    const { message: userMsg, context, images } = req.body || {}
    if (!userMsg || String(userMsg).trim().length === 0) {
      return res.status(400).json({ error: '消息不能为空' })
    }
    const chatImages = (Array.isArray(images) ? images : [])
      .map(src => String(src || '').trim())
      .filter(Boolean)
      .slice(0, CHAT_MAX_IMAGES)

    res.setHeader('Content-Type', 'text/event-stream')
    res.setHeader('Cache-Control', 'no-cache')
    res.setHeader('Connection', 'keep-alive')

    // 记录本轮结果，事件流结束时追加到对话历史（失败不影响对话）
    let finalResult = ''
    let lastTool = ''
    const send = (evt) => {
      if (evt.type === 'result') finalResult = String(evt.content || '')
      if (evt.type === 'tool_call' && evt.tool && evt.tool !== 'model_config') lastTool = evt.tool
      res.write(`data: ${JSON.stringify(evt)}\n\n`)
    }
    const origEnd = res.end.bind(res)
    res.end = (...args) => {
      if (finalResult) {
        ChatHistory.findOne({ user: req.user._id, agent: agent._id })
          .then((doc) => {
            const history = doc || new ChatHistory({ user: req.user._id, agent: agent._id, messages: [] })
            history.appendExchange(String(userMsg).trim(), { content: finalResult, tool: lastTool })
            return history.save()
          })
          .catch(() => {})
      }
      return origEnd(...args)
    }

    const sendThinking = (text) => send({ type: 'thinking', content: text })
    const sendTool = (tool, args) => send({ type: 'tool_call', tool, args })
    const sendResult = (text) => send({ type: 'result', content: text })

    const skills = agent.skills || []
    const text = String(userMsg).trim()

    // 模型来源：优先引用模型配置，失效则提示；未引用则用手填参数
    let cfg
    if (agent.modelConfigId) {
      const modelCfg = await ModelConfig.findOne({ _id: agent.modelConfigId, deletedAt: null })
      if (!modelCfg) {
        sendThinking('')
        sendResult('所选模型配置已失效，请重新选择')
        res.write('data: [DONE]\n\n')
        return res.end()
      }
      cfg = {
        endpoint: resolveChatUrl(modelCfg.endpoint),
        apiKey: modelCfg.getApiKey(),
        model: modelCfg.modelId,
        temperature: agent.apiConfig?.temperature ?? 0.7,
        maxTokens: agent.apiConfig?.maxTokens ?? 1024
      }
      sendTool('model_config', { name: modelCfg.name, model: modelCfg.modelId })
    } else {
      cfg = agent.getApiConfig()
      if (cfg.endpoint) cfg.endpoint = resolveChatUrl(cfg.endpoint)
    }

    // 技能路由：页面导航（路径白名单，关键词直判，优先于浏览器意图）
    if (/打开|进入|跳转|切换|导航/.test(text) && !/https?:\/\//i.test(text)) {
      const NAV_RULES = [
        { re: /系统配置|站点配置|后台设置|设置页/, path: '/admin/config' },
        { re: /模型配置|智能体|agent/i, path: '/admin/agents' },
        { re: /AI对话|智能对话|ai.?chat/i, path: '/admin/ai-chat' },
        { re: /相册管理|相册/, path: '/admin/albums' },
        { re: /图片管理|图片列表|图库/, path: '/admin/images' },
        { re: /日志|导入任务/, path: '/admin/logs' },
        { re: /用户管理|用户列表|用户/, path: '/admin/users' },
        { re: /数据看板|仪表盘|统计面板/, path: '/admin/dashboard' },
        { re: /邀请码/, path: '/admin/invitecodes' },
        { re: /存储组/, path: '/admin/storagegroups' },
        { re: /链接管理|链接/, path: '/admin/links' }
      ]
      const navMatch = NAV_RULES.find(rule => rule.re.test(text))
      if (navMatch) {
        sendThinking(`导航到 ${navMatch.path}…`)
        sendTool('navigate', { path: navMatch.path })
        send({ type: 'navigate', path: navMatch.path })
        sendResult(`已为你打开 ${navMatch.path}。`)
        sendThinking('')
        res.write('data: [DONE]\n\n')
        return res.end()
      }
    }

    // 技能路由：浏览器抓取（navigate / extract / screenshot 共用 fetchPage）
    // 消息含 URL 时浏览器意图优先于 Notion 查询，避免"图片"等泛词误路由
    const browserSkill = ['browser_navigate', 'browser_extract', 'browser_screenshot'].find((s) => skills.includes(s))
    if (browserSkill && /打开|访问|浏览|截图|抓取|提取|正文|http/i.test(text)) {
      const urlMatch = text.match(/https?:\/\/[^\s，。）)】"'）]+/)
      if (!urlMatch) {
        sendResult('请在指令中提供完整 URL（以 http:// 或 https:// 开头）。')
        sendThinking('')
        res.write('data: [DONE]\n\n')
        return res.end()
      }
      sendThinking('调用浏览器加载页面…')
      try {
        sendTool(browserSkill, { url: urlMatch[0] })
        const browserSvc = await import('../services/browser.js')
        const result = await browserSvc.default.fetchPage(urlMatch[0], {
          timeout: 30000, screenshot: true, extractImages: true
        })
        if (result.screenshot) send({ type: 'screenshot', data: result.screenshot })
        const lines = result.images.map((img, i) =>
          `${i + 1}. ${img.alt || '(无标题)'} (${img.width || '?'}x${img.height || '?'})\n   ${img.src}`)
        sendResult(`页面标题：${result.title || '(无)'}\n\n提取到 ${result.images.length} 张图片：\n\n${lines.join('\n') || '未提取到图片'}`)
      } catch (e) {
        sendResult(`浏览器抓取失败：${e.message}`)
      }
      sendThinking('')
      res.write('data: [DONE]\n\n')
      return res.end()
    }

    // 技能路由：受限集合查询（阶段1查询计划 → 校验执行 → 阶段2结果解读）
    if (skills.includes('db_query') && /数据库|集合|多少|几张|有几个|统计|查询|count/i.test(text)) {
      sendThinking('解析到数据库查询意图…')
      try {
        if (!cfg.endpoint || !cfg.apiKey) {
          sendResult('db_query 需要智能体配置 LLM API（用于生成查询计划与解读结果），请先在智能体设置中完善 API 配置。')
        } else {
          const plan = await requestDbQueryPlan(cfg, text)
          if (!plan) {
            sendResult('未能从你的问题中解析出有效的查询计划。请换一种更具体的问法，例如"统计 images 集合中 status=pending 的数量"。')
          } else {
            const check = validateQueryPlan(plan)
            if (!check.ok) {
              sendTool('db_query', { refused: check.reason })
              sendResult(`该查询被安全策略拒绝：${check.reason}。本次未访问数据库。`)
            } else {
              sendTool('db_query', {
                collection: check.plan.collection,
                action: check.plan.action,
                filter: check.plan.filter,
                limit: check.plan.limit
              })
              const exec = await executeDbQueryPlan(check.plan)
              const answer = await answerFromQueryResult(cfg, text, check.plan, exec)
              sendResult(answer)
            }
          }
        }
      } catch (e) {
        sendResult(`数据库查询失败：${e.message}`)
      }
      sendThinking('')
      res.write('data: [DONE]\n\n')
      return res.end()
    }

    // 技能路由：Notion 查询
    if (skills.includes('notion_query') && /列出|查看|搜索|画廊|标签|notion/i.test(text)) {
      sendThinking('解析到 Notion 查询意图…')
      try {
        const config = await Config.findOne({})
        if (!config?.notion?.token || !config?.notion?.databaseId) {
          sendResult('未配置 Notion 凭据，请先在系统配置中完成 Notion 设置。')
        } else {
          sendTool('notion_query', { search: text.slice(0, 50) })
          const result = await listImages({
            token: config.notion.token,
            databaseId: config.notion.databaseId,
            page: 1,
            limit: 10,
            search: ''
          })
          const lines = result.images.map((img, i) => `${i + 1}. ${img.name || '未命名'}${img.tags ? `（标签: ${img.tags}）` : ''}`)
          sendResult(`Notion 数据库共 ${result.total} 条记录，前 ${result.images.length} 条：\n\n${lines.join('\n')}\n\n画廊已同步展示。`)
        }
      } catch (e) {
        sendResult(`Notion 查询失败：${e.message}`)
      }
      sendThinking('')
      res.write('data: [DONE]\n\n')
      return res.end()
    }

    // 默认：调用 Agent 配置的 LLM
    if (!cfg.endpoint || !cfg.apiKey) {
      sendResult('该智能体未配置 LLM API（endpoint / apiKey 为空），且当前指令未匹配到浏览器或 Notion 技能。请在智能体设置中完善 API 配置，或使用支持的指令（如"打开 https://…"、"列出 Notion 图片"）。')
      sendThinking('')
      res.write('data: [DONE]\n\n')
      return res.end()
    }

    sendThinking('调用 LLM 分析…')
    try {
      const userContent = await buildUserContent(text, chatImages)
      const resp = await fetch(cfg.endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${cfg.apiKey}`
        },
        body: JSON.stringify({
          model: cfg.model,
          temperature: cfg.temperature,
          max_tokens: cfg.maxTokens,
          messages: [
            { role: 'system', content: `你是图床管理端的 AI 助手，当前页面：${context?.page || 'unknown'}。技能：${skills.join(', ')}。回答保持简洁，用中文。` },
            { role: 'user', content: userContent }
          ]
        }),
        signal: AbortSignal.timeout(60000)
      })
      if (!resp.ok) {
        const errText = await resp.text().catch(() => '')
        sendResult(`LLM 请求失败（HTTP ${resp.status}）：${errText.slice(0, 200)}`)
      } else {
        const data = await resp.json()
        const content = data.choices?.[0]?.message?.content || '(无响应)'
        sendResult(content)
      }
    } catch (e) {
      sendResult(`LLM 调用异常：${e.message}`)
    }
    sendThinking('')
    res.write('data: [DONE]\n\n')
    res.end()
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== AI 对话历史（按用户 + 智能体维度持久化）=====
router.get('/ai-chat/history', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { agentId } = req.query
    if (!agentId || !mongoose.isValidObjectId(agentId)) {
      return res.status(400).json({ error: '参数错误' })
    }
    const history = await ChatHistory.findOne({ user: req.user._id, agent: agentId })
    res.json({ messages: history?.messages || [] })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.delete('/ai-chat/history', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { agentId } = req.query
    if (!agentId || !mongoose.isValidObjectId(agentId)) {
      return res.status(400).json({ error: '参数错误' })
    }
    await ChatHistory.deleteOne({ user: req.user._id, agent: agentId })
    res.json({ ok: true })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== 模型配置 =====
router.get('/model-configs', auth, checkRole(['admin']), async (req, res) => {
  try {
    const list = await ModelConfig.find({ deletedAt: null }).sort({ updatedAt: -1 })
    res.json({ configs: list.map((c) => c.toSafeJSON()), total: list.length })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/model-configs', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { name, endpoint, protocol = 'openai', modelId, apiKey } = req.body || {}
    if (!name || String(name).trim().length === 0) {
      return res.status(400).json({ error: '名称必填' })
    }
    if (!endpoint || !isValidHttpUrl(endpoint)) {
      return res.status(400).json({ error: '接口地址格式错误' })
    }
    if (!modelId || String(modelId).trim().length === 0) {
      return res.status(400).json({ error: '模型 ID 必填' })
    }
    const existing = await ModelConfig.findOne({ name: String(name).trim(), deletedAt: null })
    if (existing) {
      return res.status(409).json({ error: '名称已存在' })
    }
    const config = new ModelConfig({
      name: String(name).trim(),
      endpoint: String(endpoint).trim(),
      protocol: protocol === 'custom' ? 'custom' : 'openai',
      modelId: String(modelId).trim()
    })
    config.setApiKey(String(apiKey || ''))
    await config.save()
    res.status(201).json(config.toSafeJSON())
  } catch ({ message }) {
    if (message && message.includes('validation')) {
      return res.status(400).json({ error: message })
    }
    if (message && message.includes('E11000')) {
      return res.status(409).json({ error: '名称已存在' })
    }
    res.status(500).json({ error: message })
  }
})

router.put('/model-configs/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await ModelConfig.findOne({ _id: req.params.id, deletedAt: null })
    if (!config) return res.status(404).json({ error: '模型配置不存在' })
    const { name, endpoint, protocol, modelId, apiKey } = req.body || {}
    if (name !== undefined) {
      const trimmed = String(name).trim()
      if (trimmed.length === 0) return res.status(400).json({ error: '名称必填' })
      const dup = await ModelConfig.findOne({ name: trimmed, deletedAt: null, _id: { $ne: config._id } })
      if (dup) return res.status(409).json({ error: '名称已存在' })
      config.name = trimmed
    }
    if (endpoint !== undefined) {
      if (!isValidHttpUrl(endpoint)) return res.status(400).json({ error: '接口地址格式错误' })
      config.endpoint = String(endpoint).trim()
    }
    if (protocol !== undefined) config.protocol = protocol === 'custom' ? 'custom' : 'openai'
    if (modelId !== undefined) {
      if (String(modelId).trim().length === 0) return res.status(400).json({ error: '模型 ID 必填' })
      config.modelId = String(modelId).trim()
    }
    // 密钥留空表示保持不变
    if (apiKey !== undefined && String(apiKey).trim().length > 0) {
      config.setApiKey(String(apiKey).trim())
    }
    await config.save()
    res.json(config.toSafeJSON())
  } catch ({ message }) {
    if (message && message.includes('validation')) {
      return res.status(400).json({ error: message })
    }
    res.status(500).json({ error: message })
  }
})

router.delete('/model-configs/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await ModelConfig.findOne({ _id: req.params.id, deletedAt: null })
    if (!config) return res.status(404).json({ error: '模型配置不存在' })
    config.deletedAt = new Date()
    await config.save()
    res.json({ message: '已删除' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/model-configs/fetch-models', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { endpoint, protocol = 'openai', apiKey, id } = req.body || {}
    if (!endpoint || !isValidHttpUrl(endpoint)) {
      return res.status(400).json({ error: '接口地址格式错误' })
    }
    const key = await resolveRequestApiKey(apiKey, id)
    if (!key) return res.status(400).json({ error: '请输入 API Key' })
    const url = resolveModelsUrl(endpoint, protocol)
    let resp
    try {
      resp = await fetch(url, {
        headers: { Authorization: `Bearer ${key}` },
        signal: AbortSignal.timeout(15000)
      })
    } catch (e) {
      const msg = (e.name === 'TimeoutError' || e.name === 'AbortError') ? '请求超时' : '接口地址无法访问'
      return res.status(400).json({ error: msg })
    }
    if (resp.status === 401 || resp.status === 403) {
      return res.status(400).json({ error: '鉴权失败，请检查 API Key' })
    }
    if (!resp.ok) {
      return res.status(400).json({ error: `模型列表请求失败（HTTP ${resp.status}）` })
    }
    const data = await resp.json().catch(() => null)
    const models = parseModelsResponse(data)
    if (!models || models.length === 0) {
      return res.status(400).json({ error: '模型列表格式无法识别' })
    }
    res.json({ models, url })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/model-configs/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { endpoint, protocol = 'openai', apiKey, modelId, id } = req.body || {}
    if (!endpoint || !isValidHttpUrl(endpoint)) {
      return res.status(400).json({ error: '接口地址格式错误' })
    }
    if (!modelId || String(modelId).trim().length === 0) {
      return res.status(400).json({ error: '模型 ID 必填' })
    }
    const key = await resolveRequestApiKey(apiKey, id)
    if (!key) return res.status(400).json({ error: '请输入 API Key' })
    const url = resolveChatUrl(endpoint)
    let resp
    try {
      resp = await fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${key}`
        },
        body: JSON.stringify({
          model: String(modelId).trim(),
          messages: [{ role: 'user', content: 'ping' }],
          max_tokens: 1
        }),
        signal: AbortSignal.timeout(20000)
      })
    } catch (e) {
      const msg = (e.name === 'TimeoutError' || e.name === 'AbortError') ? '测试请求超时' : '网络不可达'
      return res.status(400).json({ error: msg })
    }
    if (resp.status === 401 || resp.status === 403) {
      return res.status(400).json({ error: '鉴权失败，请检查 API Key' })
    }
    if (resp.status === 404) {
      return res.status(400).json({ error: '接口不存在或模型不存在' })
    }
    const data = await resp.json().catch(() => null)
    if (!resp.ok) {
      const detail = data?.error?.message || data?.message || ''
      return res.status(400).json({ error: `测试失败（HTTP ${resp.status}）${detail ? '：' + detail : ''}` })
    }
    res.json({ ok: true, model: data?.model || String(modelId).trim() })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== Notion 画廊 =====
router.get('/notion/gallery', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne({})
    const token = config?.notion?.token
    const databaseId = config?.notion?.databaseId
    if (!token || !databaseId) {
      return res.status(400).json({ error: '未配置 Notion 凭据，请先在 Notion 设置中配置' })
    }
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 30))
    const search = String(req.query.search || '').trim()
    const result = await listImages({ token, databaseId, page, limit, search })
    res.json(result)
  } catch ({ message, status }) {
    res.status(status || 500).json({ error: message })
  }
})

// ===== 链接批量导入 =====
// 导入任务列表（网页导入与链接导入共用，供日志页回看）
// SMTP 连通性测试：使用当前表单值即时发送，不落库、不记录密码
router.post('/smtp/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { smtp, email } = req.body || {}
    const host = String(smtp?.host || '').trim()
    const port = Number(smtp?.port)
    const from = String(smtp?.from || '').trim()
    const username = String(smtp?.username || '').trim()
    const toEmail = String(email || '').trim()
    if (!host) return res.status(400).json({ error: '请填写 SMTP 服务器地址' })
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      return res.status(400).json({ error: '请填写正确的 SMTP 端口（1-65535）' })
    }
    if (!from) return res.status(400).json({ error: '请填写发件人邮箱地址' })
    if (!username) return res.status(400).json({ error: '请填写 SMTP 用户名' })
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(toEmail)) {
      return res.status(400).json({ error: '请填写正确的收件邮箱' })
    }
    try {
      await sendTestMail({
        host,
        port,
        secure: String(smtp?.secure || 'none') === 'ssl' ? 'ssl' : 'none',
        from,
        fromName: String(smtp?.fromName || ''),
        username,
        password: String(smtp?.password || '')
      }, toEmail)
      res.json({ success: true })
    } catch (error) {
      res.status(400).json({ error: `测试邮件发送失败：${error?.message || '未知错误'}` })
    }
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 压缩包导入历史列表（仅登录用户任务；终态续期 30 天，pending/processing 24h）
router.get('/zip-imports', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 20))
    const status = ['pending', 'processing', 'done', 'failed'].includes(req.query.status) ? req.query.status : null
    const query = { ...(status ? { status } : {}) }
    const [tasks, total] = await Promise.all([
      ZipImportJob.find(query)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .select('token fileName status total processed counts failureReason backup user tourist email ip createdAt updatedAt')
        .populate('user', 'username email')
        .lean(),
      ZipImportJob.countDocuments(query)
    ])
    res.json({ tasks, total, page, limit })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 压缩包导入任务详情（含条目级日志）
router.get('/zip-imports/:token', auth, checkRole(['admin']), async (req, res) => {
  try {
    const job = await ZipImportJob.findOne({ token: req.params.token })
      .select('token fileName status total processed counts errors logs failureReason backup albumId user tourist email ip createdAt updatedAt')
      .populate('user', 'username email')
      .lean()
    if (!job) return res.status(404).json({ error: '导入任务不存在' })
    res.json(job)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.get('/import-batch', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 20))
    const type = ['link', 'web', 'collect', 'cloud'].includes(req.query.type) ? req.query.type : null
    const query = { deletedAt: null, ...(type ? { type } : {}) }
    const [tasks, total] = await Promise.all([
      ImportTask.find(query)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .select('name type status progress meta createdAt updatedAt')
        .lean(),
      ImportTask.countDocuments(query)
    ])
    res.json({ tasks, total, page, limit })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/import-batch', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { name, links } = req.body || {}
    if (!Array.isArray(links) || links.length === 0) {
      return res.status(400).json({ error: '请至少输入一个链接' })
    }
    if (links.length > 200) {
      return res.status(400).json({ error: '单次最多 200 个链接' })
    }
    const task = new ImportTask({
      name: name || '导入任务',
      links,
      createdBy: req.user._id,
      status: 'pending',
      progress: { total: links.length, processed: 0, succeeded: 0, failed: 0 },
      results: links.map((link) => ({ link, status: 'pending' }))
    })
    await task.save()
    // 异步执行导入（不等待）
    runImportTask(task._id).catch(() => {})
    res.status(201).json({ taskId: task._id, status: task.status })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.get('/import-batch/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.id, deletedAt: null })
    if (!task) return res.status(404).json({ error: '任务不存在' })
    res.json({
      _id: task._id,
      name: task.name,
      type: task.type,
      meta: task.meta,
      status: task.status,
      progress: task.progress,
      results: task.results,
      createdAt: task.createdAt,
      updatedAt: task.updatedAt
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

router.post('/import-batch/:id/cancel', auth, checkRole(['admin']), async (req, res) => {
  try {
    const task = await ImportTask.findOne({ _id: req.params.id, deletedAt: null })
    if (!task) return res.status(404).json({ error: '任务不存在' })
    if (['pending', 'waiting_cloud', 'running'].includes(task.status)) {
      task.status = 'cancelled'
      await task.save()
    }
    res.json({ message: task.status === 'cancelled' ? '已取消' : '无需取消' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 链接库列表：分页 + 导入状态筛选 + 标题/URL 搜索
router.get('/link-entries', auth, checkRole(['admin']), async (req, res) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1)
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit) || 20))
    const query = {}
    if (['unimported', 'imported', 'partial'].includes(req.query.status)) {
      query.status = req.query.status
    }
    const q = String(req.query.q || '').trim()
    if (q) {
      const rx = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i')
      query.$or = [{ title: rx }, { url: rx }]
    }
    const [entries, total] = await Promise.all([
      LinkEntry.find(query)
        .sort({ createdAt: -1 })
        .skip((page - 1) * limit)
        .limit(limit)
        .select('url title sourceListUrl status importedAt importedCount failedCount createdAt')
        .lean(),
      LinkEntry.countDocuments(query)
    ])
    res.json({ entries, total, page, limit })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 删除链接库条目（不影响已导入图片）
router.delete('/link-entries/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const result = await LinkEntry.deleteOne({ _id: req.params.id })
    if (!result.deletedCount) return res.status(404).json({ error: '条目不存在' })
    res.json({ success: true })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 校验定时收集请求体，返回错误信息或规范化数据
const validateScheduleBody = (body, { partial = false } = {}) => {
  const data = {}
  if (body.url !== undefined || !partial) {
    let u
    try { u = new URL(String(body.url || '').trim()) } catch {
      return { error: '请提供有效的列表页地址' }
    }
    if (!['http:', 'https:'].includes(u.protocol)) return { error: '仅支持 http/https 地址' }
    data.url = u.href
  }
  if (body.pageFrom !== undefined || body.pageTo !== undefined || !partial) {
    const from = Number(body.pageFrom ?? data.pageFrom ?? 1)
    const to = Number(body.pageTo ?? 1)
    if (!Number.isInteger(from) || !Number.isInteger(to) || from < 1 || to < from) {
      return { error: '页码范围无效' }
    }
    if (to - from + 1 > 1000) return { error: '单个收集任务最多 1000 页' }
    data.pageFrom = from
    data.pageTo = to
  }
  if (body.pageUrlPattern !== undefined) {
    const p = String(body.pageUrlPattern || '').trim()
    if (p && !p.includes('{page}')) return { error: '页码模板需包含 {page} 占位符' }
    data.pageUrlPattern = p
  }
  if (body.selector !== undefined) data.selector = String(body.selector || '').slice(0, 200)
  if (body.intervalMinutes !== undefined || !partial) {
    const m = Number(body.intervalMinutes ?? 1440)
    if (!Number.isInteger(m) || m < 1 || m > 525600) return { error: '间隔需在 1 分钟到 1 年之间' }
    data.intervalMinutes = m
  }
  if (body.earlyStop !== undefined) data.earlyStop = Boolean(body.earlyStop)
  if (body.enabled !== undefined) data.enabled = Boolean(body.enabled)
  return { data }
}

// 定时收集列表
router.get('/link-schedules', auth, checkRole(['admin']), async (req, res) => {
  try {
    const schedules = await LinkSchedule.find()
      .sort({ createdAt: -1 })
      .select('url pageFrom pageTo pageUrlPattern selector intervalMinutes earlyStop enabled lastRunAt lastTaskId createdAt')
      .lean()
    res.json({ schedules })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 创建定时收集
router.post('/link-schedules', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { error, data } = validateScheduleBody(req.body || {})
    if (error) return res.status(400).json({ error })
    const schedule = await LinkSchedule.create({ ...data, createdBy: req.user._id })
    res.status(201).json({ schedule })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 更新定时收集（开关/参数）
router.patch('/link-schedules/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { error, data } = validateScheduleBody(req.body || {}, { partial: true })
    if (error) return res.status(400).json({ error })
    const schedule = await LinkSchedule.findByIdAndUpdate(req.params.id, { $set: data }, { new: true })
    if (!schedule) return res.status(404).json({ error: '计划不存在' })
    res.json({ schedule })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 立即运行一次定时收集
router.post('/link-schedules/:id/run', auth, checkRole(['admin']), async (req, res) => {
  try {
    const schedule = await LinkSchedule.findById(req.params.id)
    if (!schedule) return res.status(404).json({ error: '计划不存在' })
    if (schedule.lastTaskId) {
      const t = await ImportTask.findById(schedule.lastTaskId).select('status').lean()
      if (t && ['pending', 'running'].includes(t.status)) {
        return res.status(400).json({ error: '上一次收集任务尚未结束' })
      }
    }
    const { startCollectTask } = await import('../routes/parse.js')
    const host = new URL(schedule.url).host
    const { taskId } = await startCollectTask({
      listUrl: schedule.url,
      pageFrom: schedule.pageFrom,
      pageTo: schedule.pageTo,
      pageUrlPattern: schedule.pageUrlPattern,
      selector: schedule.selector,
      earlyStop: schedule.earlyStop,
      createdBy: req.user._id,
      name: `手动运行：${host}`.slice(0, 64),
      meta: { scheduleId: String(schedule._id) }
    })
    schedule.lastRunAt = new Date()
    schedule.lastTaskId = taskId
    await schedule.save()
    res.status(201).json({ taskId })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 删除定时收集
router.delete('/link-schedules/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const result = await LinkSchedule.deleteOne({ _id: req.params.id })
    if (!result.deletedCount) return res.status(404).json({ error: '计划不存在' })
    res.json({ success: true })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 异步执行导入任务（内部 HTTP 自调用 /api/parse 与 /api/parse/store，完整复用解析转存链路）
export const runImportTask = async (taskId) => {
  const task = await ImportTask.findById(taskId)
  if (!task) return
  task.status = 'running'
  await task.save()
  try {
    const jwt = (await import('jsonwebtoken')).default
    const port = process.env.PORT || 25519
    const base = `http://127.0.0.1:${port}`
    const creator = task.createdBy
      ? await User.findById(task.createdBy)
      : await User.findOne({ role: 'admin' })
    if (!creator) throw new Error('未找到执行用户')
    const token = jwt.sign({ userId: creator._id }, process.env.JWT_SECRET, { expiresIn: '2h' })
    const headers = {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    }
    const httpPost = async (path, body) => {
      const resp = await fetch(`${base}${path}`, {
        method: 'POST',
        headers,
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(120000)
      })
      const data = await resp.json().catch(() => ({}))
      if (!resp.ok) {
        throw new Error(data.error || `HTTP ${resp.status}`)
      }
      return data
    }

    for (let i = 0; i < task.links.length; i++) {
      if (task.status === 'cancelled') break
      const link = task.links[i]
      const result = task.results[i]
      // 重试场景：已完成条目不重复处理
      if (!result || ['success', 'skipped'].includes(result.status)) continue
      try {
        // 解析
        result.status = 'parsing'
        await task.save()
        const parsed = await httpPost('/api/parse', { url: link })
        result.status = 'parsed'
        await task.save()

        // 选择媒体：全部图片（最多 10 张）+ 视频
        const items = []
        if (Array.isArray(parsed.images)) {
          parsed.images.slice(0, 10).forEach((_, idx) => items.push({ type: 'image', index: idx }))
        }
        if (parsed.videoUrl) items.push({ type: 'video', index: 0 })
        if (!items.length) {
          result.status = 'failed'
          result.error = '解析无有效媒体'
          task.progress.processed = task.results.filter((r) => ['success', 'failed', 'skipped'].includes(r.status)).length
          task.progress.failed = task.results.filter((r) => r.status === 'failed').length
          await task.save()
          continue
        }

        // 转存
        result.status = 'storing'
        await task.save()
        const stored = await httpPost('/api/parse/store', {
          url: link,
          items,
          isPublic: 'true'
        })
        const firstOk = (stored.succeeded || [])[0]
        result.status = 'success'
        result.imageId = firstOk?._id || null
      } catch (e) {
        result.status = 'failed'
        result.error = e.message || '导入失败'
      }
      task.progress.processed = task.results.filter((r) => ['success', 'failed', 'skipped'].includes(r.status)).length
      task.progress.succeeded = task.results.filter((r) => r.status === 'success').length
      task.progress.failed = task.results.filter((r) => r.status === 'failed').length
      await task.save()
    }

    if (task.status !== 'cancelled') {
      task.status = task.progress.failed === 0 ? 'completed' : 'failed'
    }
    await task.save()
  } catch (e) {
    task.status = 'failed'
    await task.save()
  }
}

const REFRESH_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'

const DIRECT_MEDIA_EXT_RE = /\.(jpe?g|png|gif|webp|bmp|avif|mp4|mov|webm|m4v|mkv)(\?|#|$)/i

const canonicalMediaUrl = (value) => {
  try {
    const parsed = new URL(String(value || '').trim())
    return `${parsed.hostname.toLowerCase()}${decodeURIComponent(parsed.pathname)}`
  } catch {
    return String(value || '').trim()
  }
}

const isHttpUrl = (value) => /^https?:\/\//i.test(String(value || '').trim())

// 直链媒体 URL：扩展名命中，或路径落在本站文件域名上（无法当分享页解析）
const isDirectMediaUrl = (value, fileHosts) => {
  const raw = String(value || '').trim()
  if (!/^https?:\/\//i.test(raw)) return false
  try {
    const parsed = new URL(raw)
    if (DIRECT_MEDIA_EXT_RE.test(parsed.pathname)) return true
    const host = parsed.hostname.toLowerCase()
    return fileHosts.has(host) || [...fileHosts].some(h => host.endsWith(`.${h}`))
  } catch {
    return false
  }
}

const collectFileHosts = (config) => {
  const hosts = new Set()
  const siteUrl = config?.site?.url
  if (siteUrl) {
    try { hosts.add(new URL(siteUrl).hostname.toLowerCase()) } catch { /* skip */ }
  }
  const storage = config?.storage || {}
  for (const key of ['r2', 'oss', 'cos', 's3', 'qiniu', 'upyun', 'webdav', 'sftp', 'ftp']) {
    const d = storage[key]?.domain || storage[key]?.publicUrl || storage[key]?.endpoint
    if (typeof d === 'string' && d.includes('.')) {
      try { hosts.add(new URL(d.includes('://') ? d : `https://${d}`).hostname.toLowerCase()) } catch { /* skip */ }
    }
  }
  return hosts
}

const mediaReachable = async (url, referer) => {
  try {
    const resp = await fetch(url, {
      method: 'GET',
      headers: {
        'User-Agent': REFRESH_UA,
        Range: 'bytes=0-1023',
        ...(referer ? { Referer: referer } : {})
      },
      signal: AbortSignal.timeout(15000)
    })
    if (!resp.ok) return false
    const type = String(resp.headers.get('content-type') || '').toLowerCase()
    return type.startsWith('image/') || type.startsWith('video/') || type === 'application/octet-stream'
  } catch {
    return false
  }
}

// 解析来源元数据回填：记录帖子位置与图片唯一标识，便于后续按 id 找回
router.post('/albums/:albumId/images/:imageId/source-meta', auth, async (req, res) => {
  try {
    if (!req.isService && req.user?.role !== 'admin') {
      return res.status(403).json({ error: '需要管理员权限' })
    }
    const { albumId, imageId } = req.params
    if (!mongoose.isValidObjectId(albumId) || !mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '参数格式错误' })
    }
    const body = req.body || {}
    const updates = {}
    const text = (value, max) => String(value || '').trim().slice(0, max)
    if (body.sourcePageUrl !== undefined) updates.sourcePageUrl = text(body.sourcePageUrl, 2000) || null
    if (body.platform !== undefined) updates.platform = text(body.platform, 32) || null
    if (body.originUrl !== undefined) updates.originUrl = text(body.originUrl, 2000) || null
    if (body.sourceImageId !== undefined) updates.sourceImageId = text(body.sourceImageId, 128) || null
    if (body.sourceIndex !== undefined) {
      const idx = Number.parseInt(body.sourceIndex, 10)
      updates.sourceIndex = Number.isInteger(idx) && idx >= 0 ? idx : null
    }
    if (body.sourceImageCount !== undefined) {
      const count = Number.parseInt(body.sourceImageCount, 10)
      updates.sourceImageCount = Number.isInteger(count) && count > 0 ? count : null
    }
    if (!Object.keys(updates).length) {
      return res.status(400).json({ error: '没有要更新的字段' })
    }
    const image = await Image.findOneAndUpdate(
      { _id: imageId, album: albumId },
      { $set: updates },
      { new: true }
    ).select('_id sourcePageUrl sourceIndex sourceImageId sourceImageCount')
    if (!image) return res.status(404).json({ error: '图片不存在' })
    res.json({ ok: true, imageId: String(image._id), source: image.toObject() })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

// 原图 Telegram 冷备：记录 document file_id，仅存元数据，原图按需拉取
router.get('/albums/:albumId/images/:imageId/telegram-original', auth, async (req, res) => {
  try {
    if (!req.isService && req.user?.role !== 'admin') {
      return res.status(403).json({ error: '需要管理员权限' })
    }
    const { albumId, imageId } = req.params
    if (!mongoose.isValidObjectId(albumId) || !mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '参数格式错误' })
    }
    const image = await Image.findOne({ _id: imageId, album: albumId })
      .select('_id platform originalUrl originUrl sourcePageUrl sourceIndex sourceImageId sourceImageCount telegramOriginalFileId telegramOriginalMessageId telegramOriginalChatId telegramOriginalSize telegramOriginalAt')
      .lean()
    if (!image) return res.status(404).json({ error: '图片不存在' })
    res.json({ ok: true, imageId: String(image._id), original: image })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

router.post('/albums/:albumId/images/:imageId/telegram-original', auth, async (req, res) => {
  try {
    if (!req.isService && req.user?.role !== 'admin') {
      return res.status(403).json({ error: '需要管理员权限' })
    }
    const { albumId, imageId } = req.params
    if (!mongoose.isValidObjectId(albumId) || !mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '参数格式错误' })
    }
    const body = req.body || {}
    const fileId = String(body.fileId || '').trim().slice(0, 512)
    if (!fileId) return res.status(400).json({ error: '缺少 fileId' })
    const messageId = String(body.messageId || '').trim().slice(0, 64) || null
    const chatId = String(body.chatId || '').trim().slice(0, 64) || null
    const size = Math.max(0, Number.parseInt(body.size, 10) || 0)
    const image = await Image.findOneAndUpdate(
      { _id: imageId, album: albumId },
      {
        $set: {
          telegramOriginalFileId: fileId,
          telegramOriginalMessageId: messageId,
          telegramOriginalChatId: chatId,
          telegramOriginalSize: size,
          telegramOriginalAt: new Date()
        }
      },
      { new: true }
    ).select('_id telegramOriginalFileId telegramOriginalMessageId telegramOriginalChatId telegramOriginalSize telegramOriginalAt')
    if (!image) return res.status(404).json({ error: '图片不存在' })
    res.json({ ok: true, imageId: String(image._id), archive: image.toObject() })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

// 失效图片重新拉取：
// - 有分享页 sourcePageUrl → 回到来源链接解析
// - 仅有直链/镜像 → 逐个探测，可达则清 broken
// - 既无分享页、镜像也全挂 → 明确报「没有可重新拉取的来源页面」
router.post('/albums/:albumId/images/:imageId/refresh-source', auth, async (req, res) => {
  try {
    if (!req.isService && req.user?.role !== 'admin') {
      return res.status(403).json({ error: '需要管理员权限' })
    }
    const { albumId, imageId } = req.params
    if (!mongoose.isValidObjectId(albumId) || !mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '参数格式错误' })
    }
    const image = await Image.findOne({ _id: imageId, album: albumId })
      .select('name filename url thumb originUrl sourcePageUrl sourcePageTitle originalUrl r2Url telegramUrl filePath mediaType platform broken brokenAt brokenReason')
      .exec()
    if (!image) return res.status(404).json({ error: '图片不存在' })

    const { config, base } = await getParseBase()
    const fileHosts = collectFileHosts(config)
    const pageUrl = String(image.sourcePageUrl || '').trim()
    const originUrl = String(image.originUrl || '').trim()
    const pageIsMedia = isDirectMediaUrl(pageUrl, fileHosts)
    const originIsMedia = isDirectMediaUrl(originUrl, fileHosts)
    const pageUsable = isHttpUrl(pageUrl) && !pageIsMedia
    const originIsShare = isHttpUrl(originUrl) && !originIsMedia

    // 优先分享页解析；origin 本身是分享链接且无 page 时也可解析
    const parseUrl = pageUsable ? pageUrl : (originIsShare ? originUrl : '')

    if (parseUrl) {
      const hasRules = (config?.parse?.rules || []).some(r => r && r.enabled !== false)
      if (!base && !hasRules) {
        return res.status(501).json({ error: '解析服务未配置' })
      }
      const result = await parseShareUrl(parseUrl, config, base)
      const candidates = []
      ;(result.images || []).forEach((url, index) => {
        candidates.push({ url, origin: (result.origins || [])[index] || url })
      })
      if (result.videoUrl) candidates.push({ url: result.videoUrl, origin: result.videoUrl })
      if (!candidates.length) {
        return res.status(404).json({ error: '来源链接未解析到可用的图片或视频' })
      }
      const wanted = canonicalMediaUrl(originUrl || image.url)
      const matched = candidates.find(item => canonicalMediaUrl(item.origin) === wanted || canonicalMediaUrl(item.url) === wanted)
        || (candidates.length === 1 ? candidates[0] : null)
      if (!matched) {
        return res.status(404).json({ error: '来源链接已找不到这张图片' })
      }
      if (!(await mediaReachable(matched.url, parseUrl))) {
        return res.status(502).json({ error: '新地址仍无法访问，请稍后重试或删除' })
      }
      image.url = matched.url
      image.thumb = matched.url
      image.originUrl = matched.origin || matched.url
      image.broken = false
      image.brokenAt = null
      image.brokenReason = null
      await image.save()
      return res.json({ ok: true, imageId: String(image._id), url: matched.url, sourcePageUrl: parseUrl })
    }

    // 无分享页：探测现有直链与镜像，任一可达即恢复
    const probeList = []
    const seen = new Set()
    for (const raw of [image.url, image.thumb, originUrl, image.r2Url, image.originalUrl, image.telegramUrl, image.filePath]) {
      const candidate = String(raw || '').trim()
      if (!isHttpUrl(candidate)) continue
      const key = canonicalMediaUrl(candidate)
      if (seen.has(key)) continue
      seen.add(key)
      probeList.push(candidate)
    }
    if (!probeList.length) {
      return res.status(400).json({ error: '该图片没有可重新拉取的来源页面，只能删除' })
    }

    const referer = pageUsable ? pageUrl : undefined
    let healthy = null
    for (const candidate of probeList) {
      if (await mediaReachable(candidate, referer)) {
        healthy = candidate
        break
      }
    }
    if (!healthy) {
      return res.status(404).json({ error: '该图片没有可重新拉取的来源页面，媒体文件已失效，只能删除' })
    }

    const prevUrl = String(image.url || '')
    image.url = healthy
    if (!image.thumb || image.thumb === prevUrl || image.thumb === image.url) {
      image.thumb = healthy
    } else if (!(await mediaReachable(image.thumb, referer))) {
      image.thumb = healthy
    }
    image.broken = false
    image.brokenAt = null
    image.brokenReason = null
    await image.save()
    return res.json({
      ok: true,
      imageId: String(image._id),
      url: image.url,
      sourcePageUrl: pageUrl || image.url,
      restoredFrom: healthy === prevUrl ? 'primary' : 'mirror'
    })
  } catch (error) {
    res.status(error.status || 500).json({ error: error.message })
  }
})

export default router 
