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
import { StorageGroup } from '../models/StorageGroup.js'
import { sanitizeTags, TAGS_MAX_COUNT } from '../utils/tags.js'
import { Config } from '../models/Config.js'
import { NotionSync } from '../models/NotionSync.js'
import { NotionStoredFile } from '../models/NotionStoredFile.js'
import { getNotionContext, pushImage, queryNotionDatabase, queryPageBlocks } from '../services/notion.js'
import sharp from 'sharp'
import fs from 'fs/promises'
import path from 'path'
import bcrypt from 'bcryptjs'

const router = express.Router()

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
  const { searchQuery, type, tags, albumId, username, dateFrom, dateTo } = body
  const conditions = []
  if (type) {
    conditions.push({ type: String(type).trim() })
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

// 筛选面板数据源：标签词表、相册、存储类型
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
      return res.json({ succeeded: 0, failed: 0, total: 0, failures: [] })
    }
    const query = conditions.length > 0 ? { $and: conditions } : {}
    const images = await Image.find(query)
      .sort({ date: -1 })
      .limit(NOTION_BATCH_LIMIT)
      .populate('user', 'username')
      .populate('album', 'name')

    const retryOnlyFailed = req.body?.retryOnlyFailed === true || req.body?.retryOnlyFailed === 'true'
    let targets = images
    if (retryOnlyFailed) {
      const failedIds = (await NotionSync.find({ status: 'failed' }).distinct('image'))
        .map(String)
      targets = images.filter(img => failedIds.includes(String(img._id)))
    }

    let succeeded = 0
    const failures = []
    for (const image of targets) {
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
      total: targets.length,
      failures: failures.slice(0, 20),
      truncated: images.length >= NOTION_BATCH_LIMIT
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

const BACKFILL_MAX_BYTES = 50 * 1024 * 1024
const BACKFILL_DEFAULT_LIMIT = 50

// 收集单页可回填的文件引用：数据库属性列（file/external）+ 页面正文图片块
const collectBackfillRefs = async (page) => {
  const refs = []
  const seen = new Set()
  const add = (name, url, key, extra = {}) => {
    if (!url || seen.has(key)) return
    seen.add(key)
    refs.push({ name, url, key, ...extra })
  }

  const props = page.properties || {}
  for (const prop of Object.values(props)) {
    const files = Array.isArray(prop?.files) ? prop.files : []
    for (const item of files) {
      if (item.type === 'file' && item.file?.url) {
        add(item.name, item.file.url, `${page.id}:${item.name || item.file.url}`)
      } else if (item.type === 'external' && item.external?.url) {
        add(item.name, item.external.url, `${page.id}:${item.name || item.external.url}`, { external: true })
      }
    }
  }

  // 正文块：图片块支持 Notion 托管（file）与外链（external）
  let cursor = null
  for (let round = 0; round < 5; round++) {
    let data
    try {
      data = await queryPageBlocks({ pageId: page.id, cursor })
    } catch {
      break
    }
    for (const block of data.results || []) {
      if (block.type !== 'image') continue
      const img = block.image || {}
      if (img.type === 'file' && img.file?.url) {
        const name = decodeURIComponent((img.file.url.split('/').pop() || '').split('?')[0]) || `block-${block.id}`
        add(name, img.file.url, `${page.id}:block:${block.id}`, { blockId: block.id })
      } else if (img.type === 'external' && img.external?.url) {
        const raw = (img.external.url.split('/').pop() || '').split('?')[0]
        let name = ''
        try { name = decodeURIComponent(raw) } catch { name = raw }
        add(name || `block-${block.id}`, img.external.url, `${page.id}:block:${block.id}`, { blockId: block.id, external: true })
      }
    }
    if (!data.hasMore || !data.cursor) break
    cursor = data.cursor
  }
  return refs
}

// 从 Notion 数据库回填存量文件为图片记录：分批执行，前端携带 cursor 连续调用直至 done
router.post('/notion/backfill', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const ctx = getNotionContext(config)
    if (!ctx.ready) {
      return res.status(400).json({ error: ctx.error })
    }
    const limit = Math.min(Math.max(Number(req.body?.limit) || BACKFILL_DEFAULT_LIMIT, 1), 200)
    const cursor = req.body?.cursor || null

    const { results, hasMore, cursor: nextCursor } = await queryNotionDatabase({ cursor, pageSize: 100 })
    const sources = (config.storage && config.storage.sources) || []
    const notionSource = sources.find(s => s.type === 'notion') || null
    const localPath = (config.storage && config.storage.local && config.storage.local.path) || '/'
    const thumbDir = path.join('uploads', localPath, 'thumbnails')
    await fs.mkdir(thumbDir, { recursive: true })

    let scanned = 0
    let created = 0
    let skipped = 0
    const failures = []
    let exhausted = false

    for (const page of results) {
      if (exhausted) break
      const refs = await collectBackfillRefs(page)
      for (const ref of refs) {
        if (scanned >= limit) {
          exhausted = true
          break
        }
        scanned += 1
        const name = ref.name || `notion-file-${scanned}`
        const key = ref.key
        try {
          const existing = await NotionStoredFile.findOne({ notionFileKey: key })
          if (existing) {
            skipped += 1
            continue
          }
          const resp = await fetch(ref.url, { signal: AbortSignal.timeout(60000) })
          if (!resp.ok) {
            throw new Error(`文件下载失败 HTTP ${resp.status}`)
          }
          const declared = Number(resp.headers.get('content-length') || 0)
          if (declared > BACKFILL_MAX_BYTES) {
            throw new Error('文件超过 50MB 回填上限')
          }
          const buffer = Buffer.from(await resp.arrayBuffer())
          if (buffer.length > BACKFILL_MAX_BYTES) {
            throw new Error('文件超过 50MB 回填上限')
          }
          const md5 = crypto.createHash('md5').update(buffer).digest('hex')
          const sha1 = crypto.createHash('sha1').update(buffer).digest('hex')
          if (await Image.exists({ md5 })) {
            skipped += 1
            continue
          }
          let meta = null
          try {
            meta = await sharp(buffer).metadata()
          } catch {
            meta = null
          }
          if (!meta || !meta.width || !meta.height) {
            throw new Error('不是有效图片')
          }
          const ext = (meta.format || 'jpeg').replace('jpeg', 'jpg')
          const thumbName = `thumb_backfill_${Date.now()}_${scanned}.${ext}`
          await sharp(buffer).resize({
            width: Math.round(meta.width * 0.5),
            height: Math.round(meta.height * 0.5),
            fit: 'inside',
            withoutEnlargement: true
          }).toFile(path.join(thumbDir, thumbName))

          const filePath = `notion/${page.id}/${name}`
          const url = `/api/notion-files/${encodeURIComponent(filePath)}`
          const image = await Image.create({
            name,
            filename: name,
            url,
            thumb: `/uploads${localPath}thumbnails/${thumbName}`,
            md5,
            sha1,
            width: meta.width,
            height: meta.height,
            date: page.created_time ? new Date(page.created_time) : new Date(),
            ip: 'backfill',
            size: buffer.length,
            type: 'notion',
            storageSourceId: notionSource ? notionSource.id : null,
            user: null,
            filePath,
            source: 'upload'
          })
          await NotionStoredFile.create({
            filePath,
            pageId: page.id,
            filename: name,
            notionFileKey: key,
            sourceUrl: ref.external ? ref.url : '',
            blockId: ref.blockId || null,
            image: image._id
          })
          created += 1
        } catch (error) {
          failures.push({ page: page.id, name, error: error.message })
        }
      }
    }

    res.json({
      done: !hasMore,
      cursor: hasMore ? nextCursor : null,
      scanned,
      created,
      skipped,
      failures: failures.slice(0, 20)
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
    // 允许修改备注与标签
    const allowedUpdates = ['remarks', 'tags']
    const actualUpdates = {}
    Object.keys(updates).forEach(key => {
      if (allowedUpdates.includes(key)) {
        actualUpdates[key] = updates[key]
      }
    })
    if (Object.keys(actualUpdates).length === 0) {
      return res.status(400).json({ error: '没有要更新的字段' })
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

// 删除任意图片
router.delete('/images/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    // 查询当前图片信息
    const imageInfo = await Image.findById(id)
    if (!imageInfo) {
      return res.status(404).json({ error: '图片不存在' })
    }
    await deleteImage(imageInfo, id)
    res.json({ message: '删除成功' })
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
    // 获取时间范围
    const now = new Date()
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
    const weekStart = new Date(now.setDate(now.getDate() - now.getDay()))
    const monthStart = new Date(now.getFullYear(), now.getMonth(), 1)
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
    res.json({ albums: albumsWithCount, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 搜索用户
router.post('/users/search', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { username } = req.body
    if (!username) {
      return res.json({ users: [] })
    }
    // 查询用户
    const users = await User.find(
      { username: { $regex: username, $options: 'i' } },
      'username _id'
    ).limit(10)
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
router.post('/albums/new', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { userId, name, permission, accessPassword } = req.body
    if (!userId || !name || !permission) {
      return res.status(400).json({ error: '用户ID、相册名称和权限为必填项' })
    }
    if (!['public', 'private', 'restricted'].includes(permission)) {
      return res.status(400).json({ error: '无效的权限值' })
    }
    // 验证用户是否存在
    const user = await User.findById(userId)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 创建相册
    const album = new Album({
      user: userId,
      name,
      permission,
      ...(typeof accessPassword === 'string' && accessPassword.trim()
        ? { accessPassword: await bcrypt.hash(accessPassword.trim(), 10) }
        : {})
    })
    await album.save()
    // 返回创建后的相册信息（包含用户信息）
    const createdAlbum = await Album.findById(album._id)
      .populate('user', 'username')
      .lean()
    res.json({ message: '相册创建成功', album: createdAlbum })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 更新相册
router.put('/albums/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const { name, permission, accessPassword } = req.body
    // 验证相册是否存在
    const album = await Album.findById(id)
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    // 验证权限值是否有效
    if (permission && !['public', 'private', 'restricted'].includes(permission)) {
      return res.status(400).json({ error: '无效的权限值' })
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
  } catch ({ message }) {
    res.status(500).json({ error: message })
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

export default router 