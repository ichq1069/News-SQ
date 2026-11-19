import express from 'express'
import bcrypt from 'bcryptjs'
import crypto from 'crypto'
import mongoose from 'mongoose'
import { User } from '../models/User.js'
import { signAccessToken, verifyAccessToken } from '../utils/jwt.js'
import { Album, AlbumVisit } from '../models/Album.js'
import { Image } from '../models/Image.js'
import { AlbumAccessRequest } from '../models/AlbumAccessRequest.js'
import { auth } from '../middleware/auth.js'
import { sendAlbumNotify, albumRequestMail } from '../utils/mailer.js'
import { createReviewNotification } from '../utils/reviewNotify.js'
import { attachCoverFallback, attachCoverFallbackOne } from '../utils/cover.js'
import { Config } from '../models/Config.js'
import { normalizeHost, normalizeSlug } from '../utils/domain.js'
import { createAlbumSession, resolveAlbumSession, reportAlbumStay } from '../services/albumSession.js'
import { buildAlbumCutoff, cutoffLabel } from '../utils/albumCutoff.js'
import { prewarmDisplay } from './display.js'

const router = express.Router()

// 密码尝试限速：key = ip_albumId，5 次/10 分钟
const unlockAttempts = new Map()
const UNLOCK_MAX = 5
const UNLOCK_WINDOW = 10 * 60 * 1000

const isUnlockBlocked = (key) => {
  const entry = unlockAttempts.get(key)
  if (!entry) return false
  if (Date.now() - entry.firstAt > UNLOCK_WINDOW) {
    unlockAttempts.delete(key)
    return false
  }
  return entry.count >= UNLOCK_MAX
}

const recordUnlockFail = (key) => {
  const entry = unlockAttempts.get(key)
  if (!entry || Date.now() - entry.firstAt > UNLOCK_WINDOW) {
    unlockAttempts.set(key, { count: 1, firstAt: Date.now() })
  } else {
    entry.count += 1
  }
}

// 服务账号调用：后台服务（如小程序代理）以共享密钥直连公开接口读取相册统计与手记
const isServiceRequest = (req) => {
  const expected = String(process.env.STB_SERVICE_TOKEN || '')
  const provided = String(req.header('X-STB-Service-Token') || '')
  if (!expected || !provided) return false
  const a = Buffer.from(provided)
  const b = Buffer.from(expected)
  return a.length === b.length && crypto.timingSafeEqual(a, b)
}

// 相册访问授权：public 直通；restricted 走相册主/白名单/访问凭证；private 仅相册主
// 管理员在后台需要预览任意相册，因此授予全量访问权限
const authorizeAlbumAccess = async (album, req) => {
  if (isServiceRequest(req)) return { ok: true }
  const accessToken = req.header('x-album-access-token')
  if (accessToken) {
    try {
      const session = await resolveAlbumSession(album._id, accessToken)
      if (session) return { ok: true, session }
    } catch (error) {
      console.error('相册会话校验失败:', error.message)
    }
  }
  if (album.permission === 'public') return { ok: true }
  const userId = req.user?._id
  if (userId && req.user.role === 'admin') return { ok: true }
  const ownerId = album.user?._id ?? album.user
  if (userId && String(ownerId) === String(userId)) return { ok: true }
  if (album.permission === 'private') {
    return { ok: false, status: 404, payload: { error: '相册不存在或不是公开相册' } }
  }
  if (userId && album.whitelist.some(id => String(id) === String(userId))) return { ok: true }
  const token = accessToken
  if (token) {
    try {
      const payload = verifyAccessToken(token)
      if (payload.sub === 'album-access' && String(payload.albumId) === String(album._id)) {
        return { ok: true }
      }
    } catch { /* 无效凭证按未授权处理 */ }
  }
  const pending = userId
    ? await AlbumAccessRequest.exists({ album: album._id, user: userId, status: 'pending' })
    : null
  return {
    ok: false,
    status: 401,
    payload: {
      error: '需要访问授权',
      reason: pending ? 'request_pending' : (userId ? 'request' : (album.accessPassword ? 'password_required' : 'login_required')),
      hasPassword: !!album.accessPassword,
      albumName: album.name
    }
  }
}

// 获取公共用户基本信息 (POST 请求)
router.post('/users/:userId', async (req, res) => {
  try {
    const { userId } = req.params
    const user = await User.findById(userId).select('username avatar founder createdAt').exec()
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    res.json(user)
  } catch (error) {
    console.error('获取公共用户信息失败:', error)
    res.status(500).json({ error: error.message })
  }
})

// 相册主域名 + 后缀 → 相册：供前端在独立域名下只展示该相册分享页
router.get('/albums/by-domain', async (req, res) => {
  try {
    const config = await Config.findOne().select('site.albumDomain site.albumDomains').lean()
    const primary = normalizeHost(config?.site?.albumDomain)
    const aliases = (config?.site?.albumDomains || [])
      .map(item => normalizeHost(item))
      .filter(Boolean)
    const allowed = new Set([primary, ...aliases].filter(Boolean))
    if (!allowed.size) return res.status(404).json({ error: '后台尚未配置相册主域名' })
    const host = normalizeHost(req.query.domain || req.hostname)
    if (!host || !allowed.has(host)) {
      return res.status(404).json({ error: '该域名不是相册主域名' })
    }
    const slug = normalizeSlug(req.query.slug)
    if (!slug) return res.status(400).json({ error: '相册后缀无效' })
    const album = await Album.findOne({ domainSlug: slug })
      .select('_id name permission user domainSlug')
      .populate('user', 'username')
      .lean()
    if (!album) return res.status(404).json({ error: '该后缀未绑定相册' })
    res.json({
      album: {
        _id: String(album._id),
        name: album.name,
        permission: album.permission,
        owner: album.user?.username || '',
        slug: album.domainSlug,
        baseDomain: host
      }
    })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 获取用户公开的相册列表
router.post('/users/:userId/albums', async (req, res) => {
  try {
    const { userId } = req.params
    const { page = 1, limit = 10 } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    // 查询属于该用户且权限为公开的相册
    const albums = await Album.find({ user: userId, permission: 'public' })
      .sort({ createdAt: -1 })
      .populate('coverImage', 'thumb url')
      .skip(skip)
      .limit(limitMath)
      .exec()

    const total = await Album.countDocuments({ user: userId, permission: 'public' })
    await attachCoverFallback(albums)
    res.json({ albums, total })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 游客可上传的公开相册（开启游客上传开关的公开相册）
router.get('/albums/allow-tourist-upload', async (req, res) => {
  try {
    const { page = 1, limit = 50 } = req.query
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const filter = { allowTouristUpload: true, permission: 'public' }
    const albums = await Album.find(filter)
      .sort({ createdAt: -1 })
      .populate('coverImage', 'thumb url')
      .skip(skip)
      .limit(limitMath)
      .exec()
    const total = await Album.countDocuments(filter)
    await attachCoverFallback(albums)
    res.json({ albums, total })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 全站公开图集列表（圈子广场），返回至少含一张图片的公开/私域相册
router.post('/albums', async (req, res) => {
  try {
    const { page = 1, limit = 12, keyword, sort } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    const match = { permission: { $in: ['public', 'restricted'] } }
    const trimmed = keyword && String(keyword).trim()
    if (trimmed) {
      match.name = { $regex: String(keyword).trim(), $options: 'i' }
    }
    const sortMap = {
      updatedAt: { updatedAt: -1, createdAt: -1 },
      imageCount: { imageCount: -1, createdAt: -1 },
      followerCount: { followerCount: -1, createdAt: -1 },
      createdAt: { createdAt: -1 }
    }
    const sortSpec = sortMap[sort] || sortMap.updatedAt
    const [aggregated] = await Album.aggregate([
      { $match: match },
      { $lookup: { from: 'images', localField: '_id', foreignField: 'album', pipeline: [{ $match: { status: { $nin: ['pending', 'rejected'] } } }], as: 'imgDocs' } },
      {
        $addFields: {
          imageCount: { $size: '$imgDocs' },
          followerCount: { $ifNull: ['$followerCount', 0] }
        }
      },
      { $sort: sortSpec },
      { $project: { imgDocs: 0 } },
      {
        $facet: {
          list: [{ $skip: skip }, { $limit: limitMath }],
          total: [{ $count: 'count' }]
        }
      }
    ])
    const albums = await Album.populate(aggregated.list, [
      { path: 'coverImage', select: 'thumb url' },
      { path: 'user', select: 'username' }
    ])
    const total = aggregated.total[0]?.count || 0
    await attachCoverFallback(albums)
    res.json({ albums, total })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 公众号专属链接：用入口令牌交换短期相册会话，会话绑定相册与可见时间范围
router.post('/albums/:albumId/session', async (req, res) => {
  try {
    const { albumId } = req.params
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(404).json({ error: '相册不存在' })
    }
    const album = await Album.findById(albumId).select('_id').lean()
    if (!album) return res.status(404).json({ error: '相册不存在' })
    const token = String((req.body || {}).token || '')
    if (!token) return res.status(400).json({ error: '缺少访问令牌' })
    let result
    try {
      result = await createAlbumSession({ albumId, token, req })
    } catch (error) {
      if (error?.code === 11000) return res.status(410).json({ error: '该链接已使用，请回公众号重新获取' })
      if (error?.name === 'TokenExpiredError') return res.status(410).json({ error: '访问令牌已过期，请回公众号重新获取' })
      if (String(error?.message || '').includes('ALBUM_LINK_SECRET')) return res.status(503).json({ error: '相册链接密钥未配置' })
      return res.status(error?.status || 403).json({ error: error?.message || '访问令牌无效' })
    }
    res.json(result)
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 网页相册停留上报：用相册会话令牌校验身份，按天回传后台统计
const stayReports = new Map()
router.post('/albums/:albumId/stay', async (req, res) => {
  try {
    const { albumId } = req.params
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(404).json({ error: '相册不存在' })
    }
    const body = req.body || {}
    const token = String(body.token || '')
    const seconds = Math.max(0, Math.min(Number(body.seconds) || 0, 3600))
    if (!token) return res.status(400).json({ error: '缺少相册会话' })
    if (seconds < 5) return res.json({ ok: true, seconds: 0 })
    const session = await resolveAlbumSession(albumId, token)
    if (!session) return res.status(401).json({ error: '相册会话已失效' })
    if (Date.now() - (stayReports.get(session.tokenHash) || 0) < 3000) {
      return res.json({ ok: true, seconds: 0 })
    }
    if (stayReports.size > 5000) stayReports.clear()
    stayReports.set(session.tokenHash, Date.now())
    reportAlbumStay({ session, seconds, req })
    res.json({ ok: true, seconds })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 游客访问计数：设备指纹 + 唯一索引去重，首次访问才累加
router.post('/albums/:albumId/view', async (req, res) => {
  try {
    const { albumId } = req.params
    const { fingerprint } = req.body || {}
    if (typeof fingerprint !== 'string' || fingerprint.length < 8 || fingerprint.length > 64) {
      return res.status(400).json({ error: '无效的设备标识' })
    }
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(404).json({ error: '相册不存在' })
    }
    const album = await Album.findById(albumId).select('viewCount')
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    let counted = false
    try {
      await AlbumVisit.create({ album: album._id, fingerprint })
      await Album.updateOne({ _id: album._id }, { $inc: { viewCount: 1 } })
      counted = true
    } catch (error) {
      if (error?.code !== 11000) throw error
    }
    const viewCount = counted
      ? (album.viewCount || 0) + 1
      : (album.viewCount || 0)
    res.json({ viewCount, counted })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 私域相册密码解锁，签发相册访问凭证
router.post('/albums/:albumId/unlock', async (req, res) => {
  try {
    const { albumId } = req.params
    const { password } = req.body
    const album = await Album.findById(albumId).exec()
    if (!album || album.permission !== 'restricted') {
      return res.status(404).json({ error: '相册不存在或不是私域相册' })
    }
    if (!album.accessPassword) {
      return res.status(400).json({ error: '该相册未设置访问密码，请使用申请访问' })
    }
    const key = `${req.ip}_${albumId}`
    if (isUnlockBlocked(key)) {
      return res.status(429).json({ error: '尝试次数过多，请 10 分钟后再试' })
    }
    const matched = await bcrypt.compare(String(password || ''), album.accessPassword)
    if (!matched) {
      recordUnlockFail(key)
      return res.status(401).json({ error: '访问密码错误', reason: 'password_invalid' })
    }
    unlockAttempts.delete(key)
    // 会话级凭证：配合前端 sessionStorage，关闭页面后再次打开链接需重新验证
    const token = signAccessToken(
      { sub: 'album-access', albumId: String(album._id) },
      '12h'
    )
    res.json({ token, message: '解锁成功' })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 登录用户提交私域相册访问申请
router.post('/albums/:albumId/access-request', auth, async (req, res) => {
  try {
    const { albumId } = req.params
    const { message } = req.body
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const album = await Album.findById(albumId).exec()
    if (!album || album.permission !== 'restricted') {
      return res.status(404).json({ error: '相册不存在或不是私域相册' })
    }
    if (String(album.user) === String(req.user._id)) {
      return res.status(400).json({ error: '相册创建者无需申请' })
    }
    if (album.whitelist.some(id => String(id) === String(req.user._id))) {
      return res.status(400).json({ error: '已在白名单中' })
    }
    const existing = await AlbumAccessRequest.findOne({
      album: album._id, user: req.user._id, status: 'pending'
    })
    if (existing) {
      return res.status(200).json({ message: '申请已在审批中', request: existing })
    }
    const request = await AlbumAccessRequest.create({
      album: album._id,
      user: req.user._id,
      message: message ? String(message).slice(0, 200) : ''
    })
    // 通知相册主（fire-and-forget，失败不影响提交）
    try {
      const owner = await User.findById(album.user).select('email')
      const mail = await albumRequestMail({
        kind: 'request',
        albumName: album.name,
        applicant: req.user.username,
        message: request.message
      })
      sendAlbumNotify({ to: owner?.email, subject: mail.subject, html: mail.html })
    } catch (error) {
      console.error('申请通知触发失败:', error.message)
    }
    // 站内通知：待审批申请计入审核角标（fire-and-forget）
    createReviewNotification({
      type: 'access_request',
      albumId: album._id,
      albumName: album.name,
      applicant: req.user.username
    })
    res.status(201).json({ message: '申请已提交，等待相册创建者审批', request })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 获取公开相册内的图片列表（相册权限即分享授权）
router.post('/albums/:albumId/images', async (req, res) => {
  try {
    const { albumId } = req.params
    // 分享页可选携带登录身份（相册主/白名单浏览自己管理的私域相册）
    const authHeader = req.header('Authorization')
    if (authHeader?.startsWith('Bearer ')) {
      try {
        const decoded = verifyAccessToken(authHeader.replace('Bearer ', ''))
        const user = await User.findById(decoded.userId)
        if (user) req.user = user
      } catch { /* 非法 token 按游客处理 */ }
    }
    const { page = 1, limit = 20, sort, mediaType = 'all', sortField = 'capturedAt', day = '' } = req.body
    const dayKey = typeof day === 'string' ? day.trim() : ''
    if (dayKey && !/^\d{4}-\d{2}-\d{2}$/.test(dayKey)) {
      return res.status(400).json({ error: 'day 参数错误' })
    }
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    if (!['all', 'image', 'video'].includes(mediaType)) {
      return res.status(400).json({ error: 'mediaType 参数错误' })
    }
    if (!['capturedAt', 'createdAt'].includes(sortField)) {
      return res.status(400).json({ error: 'sortField 参数错误' })
    }
    // 时间排序：asc 最早在前 / desc 最新在前（默认）
    const sortDir = sort === 'asc' ? 1 : -1
    const skip = (pageMath - 1) * limitMath
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const album = await Album.findById(albumId)
      .populate('user', 'username')
      .populate('coverImage', 'thumb url')
      .exec()
    if (!album) {
      return res.status(404).json({ error: '相册不存在或不是公开相册' })
    }
    const access = await authorizeAlbumAccess(album, req)
    if (!access.ok) {
      return res.status(access.status).json(access.payload)
    }
    // 相册公开即分享授权，不再按图片 isPublic 过滤；待审/已拒绝图片在公开读取侧统一隐藏
    const mediaFilter = mediaType === 'all' ? {} : { mediaType }
    const cutoffFilter = buildAlbumCutoff(access.session)
    // aggregate 不做类型转换，album 需显式转 ObjectId，否则匹配不到
    const query = { album: new mongoose.Types.ObjectId(albumId), ...mediaFilter, status: { $nin: ['pending', 'rejected'] }, broken: { $ne: true }, ...cutoffFilter }
    // capturedAt 缺失时回退 createdAt 排序，与需求的回退语义一致
    const sortSpec = { _sortTime: sortDir }
    const pipeline = [
      { $match: query },
      { $addFields: { _sortTime: { $ifNull: [`$${sortField}`, '$createdAt'] } } }
    ]
    // 日期筛选：按所选排序口径的自然日（北京时间）过滤
    if (dayKey) {
      const from = new Date(`${dayKey}T00:00:00+08:00`)
      const to = new Date(from.getTime() + 24 * 3600 * 1000)
      pipeline.push({ $match: { _sortTime: { $gte: from, $lt: to } } })
    }
    const images = await Image.aggregate([
      ...pipeline,
      { $sort: sortSpec },
      { $skip: skip },
      { $limit: limitMath },
      {
        $project: {
          _sortTime: 0,
          __v: 0
        }
      }
    ])
    let total
    if (dayKey) {
      const counted = await Image.aggregate([...pipeline, { $count: 'total' }])
      total = counted[0]?.total || 0
    } else {
      total = await Image.countDocuments(query)
    }
    // 首页附带头图统计：照片数 / 视频数 / 关注数
    let stats = null
    if (pageMath === 1) {
      const [photos, videos] = await Promise.all([
        Image.countDocuments({ album: albumId, mediaType: 'image', status: { $nin: ['pending', 'rejected'] }, broken: { $ne: true }, ...cutoffFilter }),
        Image.countDocuments({ album: albumId, mediaType: 'video', status: { $nin: ['pending', 'rejected'] }, broken: { $ne: true }, ...cutoffFilter })
      ])
      stats = { photos, videos, followers: album.followerCount || 0, viewCount: album.viewCount || 0 }
    }
    // 分享响应不暴露访问密码哈希与白名单成员
    if (access.session) {
      const cover = await Image.findOne({ album: new mongoose.Types.ObjectId(albumId), mediaType: { $ne: 'video' }, status: { $nin: ['pending', 'rejected'] }, broken: { $ne: true }, ...cutoffFilter }).sort({ createdAt: -1 }).select('thumb url').lean()
      album.coverFallback = cover ? { _id: cover._id, thumb: cover.thumb, url: cover.url } : null
      album.coverImage = null
    } else {
      await attachCoverFallbackOne(album)
    }
    const { accessPassword, whitelist, ...albumPublic } = album.toObject()
    const viewerIsOwner = !!req.user && String(album.user?._id ?? album.user) === String(req.user._id)
    res.json({ images, total, album: albumPublic, stats, viewerIsOwner, cutoff: access.session?.cutoff || null, dateMode: access.session?.dateMode || '', dayStart: access.session?.dayStart || null, dayEnd: access.session?.dayEnd || null, cutoffLabel: cutoffLabel(access.session) })
    // 首屏预生成缩略图：响应发出后再预热，避免冷缓存时前端 40 张图串行排队
    if (pageMath === 1 && images.length) {
      const urls = images
        .filter((item) => item.mediaType !== 'video')
        .map((item) => item.thumb || item.url)
        .filter(Boolean)
      setImmediate(() => { prewarmDisplay(urls) })
    }
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 日历视图：按自然日（北京时间）统计相册内可见内容数量
router.post('/albums/:albumId/daily-counts', async (req, res) => {
  try {
    const { albumId } = req.params
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const authHeader = req.header('Authorization')
    if (authHeader?.startsWith('Bearer ')) {
      try {
        const decoded = verifyAccessToken(authHeader.replace('Bearer ', ''))
        const user = await User.findById(decoded.userId)
        if (user) req.user = user
      } catch { /* 非法 token 按游客处理 */ }
    }
    const album = await Album.findById(albumId).select('_id permission user whitelist accessPassword').exec()
    if (!album) {
      return res.status(404).json({ error: '相册不存在或不是公开相册' })
    }
    const access = await authorizeAlbumAccess(album, req)
    if (!access.ok) {
      return res.status(access.status).json(access.payload)
    }
    const { sortField = 'capturedAt', dateMode = '', mediaType = 'all' } = req.body || {}
    const mediaFilter = ['image', 'video'].includes(mediaType) ? { mediaType } : {}
    const field = sortField === 'createdAt'
      ? '$createdAt'
      : { $ifNull: ['$capturedAt', { $ifNull: ['$date', '$createdAt'] }] }
    const cutoffFilter = buildAlbumCutoff(access.session)
    const query = {
      album: new mongoose.Types.ObjectId(albumId),
      status: { $nin: ['pending', 'rejected'] },
      broken: { $ne: true },
      ...mediaFilter,
      ...cutoffFilter
    }
    const rows = await Image.aggregate([
      { $match: query },
      { $addFields: { _day: { $dateToString: { format: '%Y-%m-%d', date: field, timezone: 'Asia/Shanghai' } } } },
      { $match: { _day: { $ne: null } } },
      { $group: { _id: '$_day', count: { $sum: 1 } } },
      { $sort: { _id: 1 } }
    ])
    const days = rows.map((row) => ({ day: row._id, count: row.count }))
    res.json({
      albumId: String(albumId),
      sortField: sortField === 'createdAt' ? 'createdAt' : 'capturedAt',
      days,
      total: days.reduce((sum, item) => sum + item.count, 0),
      cutoff: access.session?.cutoff || null,
      dayStart: access.session?.dayStart || null,
      dayEnd: access.session?.dayEnd || null
    })
  } catch (error) {
    console.error('日历统计失败:', error.message)
    res.status(500).json({ error: error.message })
  }
})

// 标记原图失效：小程序预览加载失败时上报；先探测直链，仍可达则跳过，避免瞬时网络抖动误标
const BROKEN_PROBE_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'

const mediaStillReachable = async (url) => {
  const target = String(url || '').trim()
  if (!/^https?:\/\//i.test(target)) return false
  try {
    const resp = await fetch(target, {
      method: 'GET',
      headers: {
        'User-Agent': BROKEN_PROBE_UA,
        Range: 'bytes=0-1023'
      },
      signal: AbortSignal.timeout(8000),
      redirect: 'follow'
    })
    if (!resp.ok) return false
    const type = String(resp.headers.get('content-type') || '').toLowerCase()
    if (type.startsWith('image/') || type.startsWith('video/') || type === 'application/octet-stream') return true
    // 部分 CDN 不回 content-type，有 body 且非 HTML 错误页也视为可达
    return !type.includes('text/html')
  } catch {
    return false
  }
}

router.post('/albums/:albumId/images/:imageId/broken', async (req, res) => {
  try {
    const { albumId, imageId } = req.params
    if (!mongoose.isValidObjectId(albumId) || !mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '参数格式错误' })
    }
    const authHeader = req.header('Authorization')
    if (authHeader?.startsWith('Bearer ')) {
      try {
        const decoded = verifyAccessToken(authHeader.replace('Bearer ', ''))
        const user = await User.findById(decoded.userId)
        if (user) req.user = user
      } catch { /* 非法 token 按游客处理 */ }
    }
    const album = await Album.findById(albumId).select('_id permission user whitelist accessPassword').exec()
    if (!album) {
      return res.status(404).json({ error: '相册不存在或不是公开相册' })
    }
    const access = await authorizeAlbumAccess(album, req)
    if (!access.ok) {
      return res.status(access.status).json(access.payload)
    }
    const reason = String(req.body?.reason || 'preview').slice(0, 40)
    const existing = await Image.findOne({ _id: imageId, album: albumId })
      .select('_id url thumb originUrl originalUrl r2Url telegramUrl broken')
      .exec()
    if (!existing) {
      return res.status(404).json({ error: '图片不存在' })
    }
    // 任一镜像仍可达 → 不标失效（客户端预览失败常为瞬时抖动）
    const candidates = [existing.url, existing.thumb, existing.originUrl, existing.originalUrl, existing.r2Url, existing.telegramUrl]
    const seen = new Set()
    for (const raw of candidates) {
      const candidate = String(raw || '').trim()
      if (!candidate || seen.has(candidate)) continue
      seen.add(candidate)
      if (await mediaStillReachable(candidate)) {
        return res.json({ ok: true, skipped: true, imageId: String(existing._id), reason: 'still_accessible' })
      }
    }
    const image = await Image.findOneAndUpdate(
      { _id: imageId, album: albumId },
      { $set: { broken: true, brokenAt: new Date(), brokenReason: reason } },
      { new: true }
    ).select('_id broken')
    if (!image) {
      return res.status(404).json({ error: '图片不存在' })
    }
    res.json({ ok: true, imageId: String(image._id) })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 失效图片列表：管理员在小程序里重新拉取或删除
router.post('/albums/:albumId/broken-images', async (req, res) => {
  try {
    const { albumId } = req.params
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const authHeader = req.header('Authorization')
    if (authHeader?.startsWith('Bearer ')) {
      try {
        const decoded = verifyAccessToken(authHeader.replace('Bearer ', ''))
        const user = await User.findById(decoded.userId)
        if (user) req.user = user
      } catch { /* 非法 token 按游客处理 */ }
    }
    const album = await Album.findById(albumId).select('_id permission user whitelist accessPassword').exec()
    if (!album) {
      return res.status(404).json({ error: '相册不存在或不是公开相册' })
    }
    const access = await authorizeAlbumAccess(album, req)
    if (!access.ok) {
      return res.status(access.status).json(access.payload)
    }
    const { page = 1, limit = 50 } = req.body || {}
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.min(100, Math.max(1, parseInt(limit)))
    const base = { album: new mongoose.Types.ObjectId(albumId), broken: true }
    const [rows, total] = await Promise.all([
      Image.find(base)
        .sort({ brokenAt: -1 })
        .skip((pageMath - 1) * limitMath)
        .limit(limitMath)
        .select('name filename thumb url originUrl sourcePageUrl mediaType brokenAt brokenReason')
        .lean(),
      Image.countDocuments(base)
    ])
    res.json({ albumId: String(albumId), images: rows, total })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

// 手记：按日期聚合的相册内非空图片备注（分页返回扁平列表，前端按自然日分组）
router.post('/albums/:albumId/notes', async (req, res) => {
  try {
    const { albumId } = req.params
    const authHeader = req.header('Authorization')
    if (authHeader?.startsWith('Bearer ')) {
      try {
        const decoded = verifyAccessToken(authHeader.replace('Bearer ', ''))
        const user = await User.findById(decoded.userId)
        if (user) req.user = user
      } catch { /* 非法 token 按游客处理 */ }
    }
    const { page = 1, limit = 20, sort, sortField = 'capturedAt' } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    if (!['capturedAt', 'createdAt'].includes(sortField)) {
      return res.status(400).json({ error: 'sortField 参数错误' })
    }
    const sortDir = sort === 'asc' ? 1 : -1
    const skip = (pageMath - 1) * limitMath
    if (!mongoose.isValidObjectId(albumId)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const album = await Album.findById(albumId)
      .populate('user', 'username')
      .populate('coverImage', 'thumb url')
      .exec()
    if (!album) {
      return res.status(404).json({ error: '相册不存在或不是公开相册' })
    }
    const access = await authorizeAlbumAccess(album, req)
    if (!access.ok) {
      return res.status(access.status).json(access.payload)
    }
    const cutoffFilter = buildAlbumCutoff(access.session)
    const query = { album: new mongoose.Types.ObjectId(albumId), remarks: { $exists: true, $nin: ['', null] }, status: { $nin: ['pending', 'rejected'] }, broken: { $ne: true }, ...cutoffFilter }
    const notes = await Image.aggregate([
      { $match: query },
      { $addFields: { _sortTime: { $ifNull: [`$${sortField}`, '$createdAt'] } } },
      { $sort: { _sortTime: sortDir } },
      { $skip: skip },
      { $limit: limitMath },
      {
        $project: {
          _sortTime: 0,
          __v: 0
        }
      }
    ])
    const total = await Image.countDocuments(query)
    // 首页附带头图统计，与 images 接口一致
    let stats = null
    if (pageMath === 1) {
      const [photos, videos] = await Promise.all([
        Image.countDocuments({ album: albumId, mediaType: 'image', status: { $nin: ['pending', 'rejected'] }, ...cutoffFilter }),
        Image.countDocuments({ album: albumId, mediaType: 'video', status: { $nin: ['pending', 'rejected'] }, ...cutoffFilter })
      ])
      stats = { photos, videos, followers: album.followerCount || 0, viewCount: album.viewCount || 0 }
    }
    if (access.session) {
      const cover = await Image.findOne({ album: new mongoose.Types.ObjectId(albumId), mediaType: { $ne: 'video' }, status: { $nin: ['pending', 'rejected'] }, ...cutoffFilter }).sort({ createdAt: -1 }).select('thumb url').lean()
      album.coverFallback = cover ? { _id: cover._id, thumb: cover.thumb, url: cover.url } : null
      album.coverImage = null
    } else {
      await attachCoverFallbackOne(album)
    }
    const { accessPassword, whitelist, ...albumPublic } = album.toObject()
    const viewerIsOwner = !!req.user && String(album.user?._id ?? album.user) === String(req.user._id)
    res.json({ notes, total, album: albumPublic, stats, viewerIsOwner, cutoff: access.session?.cutoff || null, dateMode: access.session?.dateMode || '', dayStart: access.session?.dayStart || null, dayEnd: access.session?.dayEnd || null, cutoffLabel: cutoffLabel(access.session) })
  } catch (error) {
    res.status(500).json({ error: error.message })
  }
})

export default router
