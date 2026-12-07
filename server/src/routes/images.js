import express from 'express'
import multer from 'multer'
import path from 'path'
import sharp from 'sharp'
import { User } from '../models/User.js'
import { auth } from '../middleware/auth.js'
import { verifyAccessToken } from '../utils/jwt.js'
import { Image } from '../models/Image.js'
import { DuplicateUpload } from '../models/DuplicateUpload.js'
import { Album } from '../models/Album.js'
import { Config } from '../models/Config.js'
import { UploadLog } from '../models/UploadLog.js'
import { checkDailyLimit, enforceDailyUploadAfterLog } from '../middleware/checkDailyLimit.js'
import { checkIpWhitelist } from '../middleware/checkIpWhitelist.js'
import {
  uploadToOSS, uploadToCOS, uploadToS3,
  uploadToR2, getUploadToken, uploadToQiNiu,
  uploadToUpyun, uploadToSftp, uploadToFtp,
  uploadToWebdav, uploadToTelegram, uploadToGithub
} from '../utils/oss.js'
import fs from 'fs/promises'
import crypto from 'crypto'
import {
  tencentCheckImageSecurity,
  aliyunCheckImageSecurity,
  nsfwjsCheckImageSecurity
} from '../utils/security.js'
import { resolveStorage } from '../utils/storage.js'
import { calculateMD5, calculateSHA1 } from '../utils/hash.js'
import { computePhash, findPhashDuplicate } from '../utils/phash.js'
import { assertTagsLimit, sanitizeTags } from '../utils/tags.js'
import { autoPush } from '../services/notion.js'
import { createReviewNotification } from '../utils/reviewNotify.js'
import { sendAlbumNotify, imageReviewMail } from '../utils/mailer.js'
import { getCaptureTime } from '../utils/exif.js'
import { getVideoMeta, VIDEO_EXTENSIONS } from '../utils/videoMeta.js'
import { ZipImportJob } from '../models/ZipImportJob.js'
import { enqueueZipJob } from '../services/zipImportQueue.js'

const router = express.Router()

// 解析客户端 IP：非本地的 req.ip 优先，其次前端上报的非本地 ip，最后回落本地值
const resolveClientIp = (req) => {
  const reqIp = req.ip || ''
  const rawBodyIp = req.body && typeof req.body.ip === 'string' ? req.body.ip : ''
  const isLocal = (value) => !value || value.includes('127.0.0.1') || value.includes('::1')
  // 服务令牌调用只会转发可信的客户端 IP
  if (req.isService && !isLocal(rawBodyIp)) return rawBodyIp
  if (!isLocal(reqIp)) return reqIp
  if (!isLocal(rawBodyIp)) return rawBodyIp
  return reqIp || rawBodyIp
}

// 配置文件上传
const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, 'uploads')
  },
  filename: (req, file, cb) => {
    cb(null, Date.now() + path.extname(file.originalname))
  }
})

const upload = multer({
  storage, fileFilter: async (req, file, cb) => {
    try {
      const { upload } = await Config.findOne()
      const ext = path.extname(file.originalname).toLowerCase().slice(1)
      if (!upload.allowedFormats.includes(ext)) {
        return cb(new Error('不支持的图片格式'))
      }
      cb(null, true)
    } catch (error) {
      cb(error)
    }
  }
})

// 创建目录
const checkAndCreateDir = async (dirPath) => {
  try {
    await fs.access(dirPath)
  } catch (error) {
    try {
      await fs.mkdir(dirPath, { recursive: true })
    } catch (mkdirError) {
      throw mkdirError
    }
  }
}

// 图片广场
router.post('/images', async (req, res) => {
  try {
    const { site } = await Config.findOne()
    if (!site.gallery) {
      res.status(403).json({ error: '图片广场功能未开启' })
      return
    }
    const { page, limit, tags } = req.body
    const token = req.header('Authorization')?.replace('Bearer ', '')
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath
    // 可见性条件：只显示用户公开且已通过审核的图片
    const visibilityCondition = { isPublic: true, status: { $nin: ['pending', 'rejected'] } }
    const query = { ...visibilityCondition }
    if (tags && tags.length > 0) {
      let tagsArray = Array.isArray(tags) ? tags : tags.split(',').map(tag => tag.trim()).filter(tag => tag.length > 0)
      if (tagsArray.length > 0) {
        const tagSearchCondition = { tags: { $in: tagsArray } }
        // 构建 $and 查询：公开 + 标签
        query.$and = [visibilityCondition, tagSearchCondition]
        delete query.isPublic
      }
    }
    // 查询图片
    let imageQuery = Image.find(query)
      .populate('album', 'name permission user')
      .select(!token ? 'url thumb type tags album mediaType duration width height' : '')
      .sort({ date: -1 })
      .skip(skip)
      .limit(limitMath)
    if (token) {
      imageQuery = imageQuery.populate('user', 'username')
    }
    const total = await Image.countDocuments(query)
    const images = await imageQuery
    images.forEach(img => {
      // 私有相册不在广场暴露名称与归属
      if (img.album && img.album.permission !== 'public') {
        img.album = null
      }
    })
    res.json({
      images,
      total
    })
  } catch ({ message }) {
    res.status(500).json({ error: '获取图片广场图片失败: ' + message })
  }
})

// 添加文件命名规则处理函数
// overrideExt：指定扩展名（视频等不套用图片 convertFormat）
export const generateFileName = async (file, req, isuser, overrideExt) => {
  const { upload } = await Config.findOne()
  // 获取文件信息
  const ext = path.extname(file.originalname).toLowerCase().slice(1)
  const filename = path.basename(file.originalname, path.extname(file.originalname))
  const time = Date.now()
  const uniqid = time.toString(36) + Math.random().toString(36).slice(2)
  const md5 = req.body.md5
  const sha1 = await calculateSHA1(file.path)
  const uuid = crypto.randomUUID()
  const uid = isuser ? req.user._id : 'guest'
  // 获取日期信息
  const date = new Date()
  const Y = date.getFullYear()
  const y = Y.toString().slice(2)
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  const Ymd = `${Y}${m}${d}`
  // 替换变量
  return upload.namingRule
    .replace(/{Y}/g, Y)
    .replace(/{y}/g, y)
    .replace(/{m}/g, m)
    .replace(/{d}/g, d)
    .replace(/{Ymd}/g, Ymd)
    .replace(/{filename}/g, filename)
    .replace(/{ext}/g, overrideExt || upload.convertFormat || ext)
    .replace(/{time}/g, time)
    .replace(/{uniqid}/g, uniqid)
    .replace(/{md5}/g, md5)
    .replace(/{sha1}/g, sha1)
    .replace(/{uuid}/g, uuid)
    .replace(/{uid}/g, uid)
}

// 按存储类型推送文件到目标存储源（图片上传与解析视频存入共用）
export const pushFileToStorage = async ({ storage, processedPath, processedFilename, uploadPath, user }) => {
  let url = '', filePath = ''
  switch (storage.type) {
    case 'local':
      url = `/${uploadPath}${processedFilename}`
      filePath = url
      break
    case 'oss':
      // 上传到OSS
      const ossPath = `${storage.oss.path}${processedFilename}`
      filePath = ossPath
      // 上传到OSS后删除本地文件 
      try {
        url = await uploadToOSS(processedPath, ossPath, storage)
      } catch ({ message }) {
        throw new Error('上传到OSS失败: ' + message)
      }
      break
    case 'cos':
      // 上传到COS
      const cosPath = `${storage.cos.filePath}/${processedFilename}`
      filePath = cosPath
      try {
        url = await uploadToCOS(processedPath, cosPath, storage)
      } catch ({ message }) {
        throw new Error('上传到COS失败: ' + message)
      }
      break
    case 's3':
      // 上传到S3
      filePath = `${storage.s3.directory}/${processedFilename}`
      try {
        url = await uploadToS3(`${uploadPath}${processedFilename}`, storage)
      } catch ({ message }) {
        throw new Error('上传到S3失败: ' + message)
      }
      break
    case 'r2':
      // 上传到R2
      filePath = `${storage.r2.directory}/${processedFilename}`
      try {
        url = await uploadToR2(`${uploadPath}${processedFilename}`, storage)
      } catch (error) {
        throw new Error(`R2上传失败:${error?.message || error}`)
      }
      break
    case 'qiniu':
      // 上传到七牛
      filePath = `/${processedFilename}`
      try {
        // 获取上传凭证
        const token = await getUploadToken(storage)
        // 上传到七牛
        const urlInfo = await uploadToQiNiu(token, processedPath, processedFilename, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`七牛上传失败:${error?.message || error}`)
      }
      break
    case 'upyun':
      // 上传到七牛
      filePath = `${storage.upyun.directory}/${processedFilename}`
      try {
        const urlInfo = await uploadToUpyun(processedPath, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`又拍云上传失败:${error?.message || error}`)
      }
      break
    case 'sftp':
      // 上传到SFTP
      filePath = `${storage.sftp.directory}/${processedFilename}`
      try {
        const urlInfo = await uploadToSftp(processedPath, processedFilename, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`SFTP上传失败:${error?.message || error}`)
      }
      break
    case 'ftp':
      // 上传到FTP
      filePath = `${storage.ftp.directory}/${processedFilename}`
      try {
        const urlInfo = await uploadToFtp(processedPath, processedFilename, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`FTP上传失败:${error?.message || error}`)
      }
      break
    case 'webdav':
      // 上传到WEBDAV
      filePath = `${storage.webdav.directory}/${processedFilename}`
      try {
        const urlInfo = await uploadToWebdav(processedPath, processedFilename, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`WebDAV上传失败:${error?.message || error}`)
      }
      break
    case 'telegram':
      try {
        const urlInfo = await uploadToTelegram(processedPath, processedFilename, user, storage)
        if (urlInfo) {
          url = urlInfo.url
          filePath = urlInfo.fileId
        }
      } catch (error) {
        throw new Error(`Telegram上传失败:${error?.message || error}`)
      }
      break
    case 'github':
      filePath = `${storage.github.directory}/${processedFilename}`
      try {
        const urlInfo = await uploadToGithub(processedPath, processedFilename, user, storage)
        if (urlInfo) {
          url = urlInfo
        }
      } catch (error) {
        throw new Error(`Github上传失败:${error?.message || error}`)
      }
      break
    default:
      throw new Error('未知的存储类型')
  }
  return { url, filePath }
}

// multer 1.x 依赖的 busboy 0.x 将 multipart filename 按 latin1 解码，此处恢复 utf8 中文文件名
const decodeUploadFilename = (file) => {
  if (!file || typeof file.originalname !== 'string' || !file.originalname) return file
  const raw = file.originalname
  if (raw.charCodeAt(0) > 0xff || !/[\u0080-\u00ff]/.test(raw)) return file
  const decoded = Buffer.from(raw, 'latin1').toString('utf8')
  if (decoded && decoded !== raw && !decoded.includes('\uFFFD')) file.originalname = decoded
  return file
}

// 多副本镜像：向 R2 / Telegram 追加同一文件的副本；配置缺失或副本失败时保留主存储结果不阻断
export const pushImageMirrors = async (image, storage, user) => {
  if (!image || !storage) return
  const localRelPath = `uploads${storage.local?.path || '/'}${image.filename}`
  const r2cfg = storage.r2 || {}
  if (storage.type === 'r2') {
    image.r2Url = image.url
    image.r2Key = null
  } else if (r2cfg.accountId && r2cfg.accessKeyId && r2cfg.secretAccessKey && r2cfg.bucket && r2cfg.publicUrl) {
    try {
      image.r2Key = localRelPath
      image.r2Url = await uploadToR2(localRelPath, storage)
    } catch (error) {
      console.warn(`R2 镜像上传失败（${image.filename}）:`, error.message)
      image.r2Url = null
      image.r2Key = null
    }
  }
  const telecfg = storage.telegram || {}
  if (storage.type === 'telegram') {
    image.telegramUrl = image.url
    image.telegramFileId = null
  } else if (telecfg.botToken && telecfg.chatId) {
    try {
      const result = await uploadToTelegram(localRelPath, image.filename, user, storage)
      image.telegramUrl = result.url
      image.telegramFileId = result.fileId
    } catch (error) {
      console.warn(`Telegram 镜像上传失败（${image.filename}）:`, error.message)
      image.telegramUrl = null
      image.telegramFileId = null
    }
  }
}

// 云端入库图片（无本地文件）：按公网 URL 直推 Telegram 群；配置缺失或失败时不阻断导入
export const pushCloudImageMirrors = async (image, storage, user) => {
  if (!image || !storage || !image.url) return
  const telecfg = storage.telegram || {}
  if (storage.type === 'telegram') {
    image.telegramUrl = image.url
    image.telegramFileId = null
    await image.save().catch(() => {})
    return
  }
  if (!telecfg.botToken || !telecfg.chatId) return
  try {
    const result = await uploadToTelegram(image.url, image.filename, user, storage)
    image.telegramUrl = result.url
    image.telegramFileId = result.fileId
    await image.save().catch(() => {})
  } catch (error) {
    console.warn(`云端导入 Telegram 推送失败（${image.filename}）:`, error.message)
  }
}

// 待审上传提交回执：告知上传者图片已进入审核（fire-and-forget）
const notifyPendingUploader = async ({ email, albumId, filename }) => {
  if (!email || !albumId) return
  try {
    const album = await Album.findById(albumId).select('name').lean()
    if (!album) return
    const mail = await imageReviewMail({ kind: 'submitted', albumName: album.name, filename })
    await sendAlbumNotify({ to: email, subject: mail.subject, html: mail.html })
  } catch (error) {
    console.error('待审回执邮件发送失败:', error.message)
  }
}

// 视频上传：复制文件后走与图片一致的存储源、去重与入库流程
const uploadVideoToStorage = async ({ file, req, isuser, md5, storage, sourceId, bodyIp, albumId, needsReview = false, tags, width, height, duration, format, storageFallback, sourceMeta = {} }) => {
  const uploadPath = 'uploads' + storage.local.path
  await checkAndCreateDir(uploadPath)
  const processedFilename = await generateFileName(file, req, isuser, format)
  const processedPath = path.join(uploadPath, processedFilename)
  await checkAndCreateDir(path.dirname(processedPath))
  await fs.copyFile(file.path, processedPath)
  const processedStats = await fs.stat(processedPath)
  const sha1 = await calculateSHA1(processedPath)
  const { url, filePath } = await pushFileToStorage({ storage, processedPath, processedFilename, uploadPath, user: req.user })
  try {
    await new Promise(resolve => setTimeout(resolve, 100))
    await fs.unlink(file.path)
  } catch (unlinkError) {
    console.error('删除临时文件失败:', unlinkError)
  }
  const isPublic = String(req.body?.isPublic ?? 'true').toLowerCase() !== 'false'
  const capturedAt = new Date()
  const image = new Image({
    name: file.originalname,
    url,
    thumb: null,
    md5,
    sha1,
    tags,
    type: storage.type,
    storageSourceId: sourceId,
    user: isuser ? req.user._id : null,
    isPublic,
    album: albumId,
    status: needsReview ? 'pending' : 'approved',
    uploaderEmail: needsReview ? (req.body?.email || (isuser ? req.user?.email : null) || null) : null,
    reviewSource: needsReview ? (isuser ? 'member' : 'guest') : null,
    width,
    height,
    date: capturedAt,
    ip: bodyIp,
    size: processedStats.size,
    filePath,
    filename: processedFilename,
    mediaType: 'video',
    duration,
    capturedAt,
    ...sourceMeta
  })
  await image.save()
  if (storageFallback) {
    image.storageFallback = storageFallback
  }
  autoPush(image._id)
  // 游客待审视频：站内通知 + 邮件提醒（fire-and-forget）
  if (image.status === 'pending') {
    createReviewNotification({
      type: 'tourist_upload',
      albumId,
      applicant: image.uploaderEmail || undefined
    })
    notifyPendingUploader({ email: image.uploaderEmail, albumId, filename: image.name })
  }
  const log = new UploadLog({
    user: isuser ? req.user._id : null,
    ip: bodyIp,
    image: image._id,
    originalName: file.originalname,
    size: processedStats.size,
    format,
    md5,
    width,
    height,
    sha1,
    filename: processedFilename
  })
  await log.save()
  if (req.dailyUploadGuard) {
    const enforced = await enforceDailyUploadAfterLog(log, req.dailyUploadGuard)
    if (!enforced.ok) {
      const { deleteImage } = await import('../utils/deleteImage.js')
      await deleteImage(image, image._id).catch(() => {})
      throw new Error(enforced.error)
    }
  }
  return image
}


// 跨相册重复上传：不直接移动已有图片，交管理员决定加入当前相册或忽略
const ensureDuplicateRequest = async ({ image, albumId, req, isuser, dedupType = 'md5', source = '' }) => {
  if (!albumId || !image?._id) return null
  if (image.album && String(image.album) === String(albumId)) return null
  const existing = await DuplicateUpload.findOne({
    image: image._id,
    targetAlbum: albumId,
    status: 'pending'
  })
  if (existing) return existing
  const reviewSource = source || (isuser ? (String(image.user) === String(req.user?._id) ? 'owner' : 'member') : 'guest')
  try {
    const request = await DuplicateUpload.create({
      image: image._id,
      targetAlbum: albumId,
      sourceAlbum: image.album,
      uploaderEmail: String(req.body?.email || req.user?.email || ''),
      reviewSource,
      dedupType,
      status: 'pending'
    })
    const album = await Album.findById(albumId).select('name').lean()
    createReviewNotification({
      type: 'duplicate_upload',
      albumId,
      albumName: album?.name,
      applicant: String(req.body?.email || req.user?.email || '')
    })
    return request
  } catch (error) {
    if (error?.code === 11000) {
      return DuplicateUpload.findOne({ image: image._id, targetAlbum: albumId, status: 'pending' })
    }
    throw error
  }
}

// 上传图片相关函数
export const uploadImageToStorage = async (file, req, isuser, opts = {}) => {
  decodeUploadFilename(file)
  const md5 = await calculateMD5(file.path)
  try {
    const config = await Config.findOne()
    const { site, upload, watermark, ai } = config
    // 按用户存储组解析上传目标，游客与未分组用户走站点默认存储源
    const { storage, sourceId } = await resolveStorage(req.user, config)
    const bodyIp = resolveClientIp(req)
    // 检查有没有填写网站URL
    if (!site.url) {
      throw new Error('请先配置网站URL')
    }
    // 检查文件大小
    if (file.size > upload.maxSize * 1024 * 1024) {
      throw new Error(`文件大小不能超过 ${upload.maxSize}MB`)
    }
    // 目标相册：登录用户上传到本人相册直接归属；他人相册需开启游客上传，
    // 按游客审核语义进入待审（touristAlbum）。zip 队列提交时已校验过归属，走 trustAlbum 直通
    let albumId = null
    let touristAlbum = false
    if (req.body?.albumId) {
      if (isuser && !opts.trustAlbum) {
        const targetAlbum = await Album.findById(req.body.albumId)
        if (targetAlbum) {
          if (String(targetAlbum.user) === String(req.user._id)) {
            albumId = targetAlbum._id
          } else if (targetAlbum.allowTouristUpload) {
            albumId = targetAlbum._id
            touristAlbum = true
          } else {
            throw new Error('该相册不允许游客上传')
          }
        }
      } else {
        albumId = req.body.albumId
      }
    }
    // 非本人相册的上传一律进入审核（游客或登录用户）；服务端可显式覆盖审核结果
    const needsReview = opts.review !== undefined
      ? Boolean(opts.review)
      : Boolean(albumId) && (!isuser || touristAlbum)
    // 解析入库来源元数据：帖子位置、图片唯一标识与总数
    const sourceMeta = (() => {
      const body = req.body || {}
      if (String(body.source || '').toLowerCase() !== 'parse' && !body.sourcePageUrl && !body.sourceImageId) return {}
      const meta = { source: 'parse' }
      const platform = String(body.platform || '').trim()
      if (platform) meta.platform = platform.slice(0, 32)
      const originUrl = String(body.originUrl || '').trim()
      if (originUrl) meta.originUrl = originUrl.slice(0, 2000)
      const pageUrl = String(body.sourcePageUrl || '').trim()
      if (pageUrl) meta.sourcePageUrl = pageUrl.slice(0, 2000)
      const pageTitle = String(body.sourcePageTitle || '').trim()
      if (pageTitle) meta.sourcePageTitle = pageTitle.slice(0, 300)
      const idx = Number.parseInt(body.sourceIndex, 10)
      if (Number.isInteger(idx) && idx >= 0) meta.sourceIndex = idx
      const count = Number.parseInt(body.sourceImageCount, 10)
      if (Number.isInteger(count) && count > 0) meta.sourceImageCount = count
      const imageId = String(body.sourceImageId || '').trim()
      if (imageId) meta.sourceImageId = imageId.slice(0, 128)
      return meta
    })()
    // 上传时打标：清洗后随图片入库
    const tags = assertTagsLimit(req.body?.tags)
    const fileExt = path.extname(file.originalname).toLowerCase().slice(1)
    const isVideo = VIDEO_EXTENSIONS.has(fileExt)
    // 获取媒体信息：视频走 mp4box 解析，图片走 sharp
    let format, width, height, duration = null, capturedAt = null
    if (isVideo) {
      const videoMeta = await getVideoMeta(file.path)
      width = videoMeta.width
      height = videoMeta.height
      duration = videoMeta.duration
      format = fileExt
    } else {
      const imageMeta = await sharp(file.path).metadata()
      format = imageMeta.format
      width = imageMeta.width
      height = imageMeta.height
      // 游客/非相册主投递按推送相册时间入库，避免 EXIF 旧日期把新图排进历史分组
      const pushTime = new Date()
      const albumPushedByVisitor = Boolean(albumId) && (!isuser || touristAlbum || opts.review !== undefined)
      capturedAt = albumPushedByVisitor ? pushTime : ((await getCaptureTime(file.path)) || pushTime)
      // 检查图片格式
      if (!upload.allowedFormats.includes(format)) {
        throw new Error('不支持的图片格式')
      }
    }
    // 检查图片尺寸
    if (upload.minWidth && width < upload.minWidth) {
      throw new Error(`图片宽度不能小于 ${upload.minWidth}px`)
    }
    if (upload.minHeight && height < upload.minHeight) {
      throw new Error(`图片高度不能小于 ${upload.minHeight}px`)
    }
    // 查找已存在的图片
    const existingImage = await Image.findOne({ md5 })
    if (existingImage) {
      // 同一来源页面的重复入库：补齐帖子位置与图片唯一标识，便于后续按 id 找回
      if (Object.keys(sourceMeta).length) {
        const samePage = !existingImage.sourcePageUrl || !sourceMeta.sourcePageUrl || String(existingImage.sourcePageUrl) === String(sourceMeta.sourcePageUrl)
        if (samePage) {
          Object.assign(existingImage, sourceMeta)
          await existingImage.save()
        }
      }
      // 删除上传的图片
      await fs.unlink(file.path)
      // 秒传去向：同一相册直接返回；跨相册交管理员决定，导入任务仍按原归属自动落位
      const ownerIsSubmitter = Boolean(existingImage.user) && String(existingImage.user) === String(req.user?._id)
      let inTarget = Boolean(albumId) && existingImage.album && String(existingImage.album) === String(albumId)
      if (!inTarget && albumId && opts.trustAlbum && ownerIsSubmitter) {
        existingImage.album = albumId
        await existingImage.save()
        inTarget = true
      }
      let currentAlbumName = null
      if (!inTarget && existingImage.album) {
        const oldAlbum = await Album.findById(existingImage.album).select('name').lean()
        currentAlbumName = oldAlbum?.name || null
      }
      if (!inTarget && albumId) {
        const request = await ensureDuplicateRequest({
          image: existingImage,
          albumId,
          req,
          isuser,
          dedupType: 'md5',
          source: opts.trustAlbum ? 'import' : ''
        })
        return {
          ...existingImage.toObject(),
          dedup: 'md5',
          dedupInfo: { inTarget, ownerIsSubmitter, currentAlbumName },
          pendingDuplicate: true,
          duplicateRequestId: request?._id ? String(request._id) : '',
          duplicateMessage: `该文件已在相册「${currentAlbumName || '未归属'}」，已提交管理员确认是否加入当前相册`
        }
      }
      // 返回已上传图片的信息（dedup: 'md5' 供导入队列区分秒传与新入库）
      return {
        ...existingImage.toObject(),
        dedup: 'md5',
        dedupInfo: { inTarget, ownerIsSubmitter, currentAlbumName }
      }
    }
    // 感知指纹去重：图片始终计算指纹入库，比对受开关与阈值控制
    let phash = null
    if (!isVideo) {
      try {
        phash = await computePhash(file.path)
      } catch {
        // 指纹计算失败时放弃感知信息，上传流程继续
        phash = null
      }
      // 游客/他人相册的待审上传跳过感知去重，避免相似图片被静默丢弃
      if (phash && upload.dedupEnabled !== false && !needsReview) {
        try {
          const threshold = Number.isInteger(upload.phashThreshold) ? upload.phashThreshold : 4
          const nearDuplicate = await findPhashDuplicate(phash, threshold)
          if (nearDuplicate) {
            await fs.unlink(file.path)
            const ownerIsSubmitter = Boolean(nearDuplicate.user) && String(nearDuplicate.user) === String(req.user?._id)
            let inTarget = Boolean(albumId) && nearDuplicate.album && String(nearDuplicate.album) === String(albumId)
            if (!inTarget && albumId && opts.trustAlbum && ownerIsSubmitter) {
              nearDuplicate.album = albumId
              await nearDuplicate.save()
              inTarget = true
            }
            let currentAlbumName = null
            if (!inTarget && nearDuplicate.album) {
              const oldAlbum = await Album.findById(nearDuplicate.album).select('name').lean()
              currentAlbumName = oldAlbum?.name || null
            }
            if (!inTarget && albumId) {
              const request = await ensureDuplicateRequest({
                image: nearDuplicate,
                albumId,
                req,
                isuser,
                dedupType: 'phash',
                source: opts.trustAlbum ? 'import' : ''
              })
              return {
                ...nearDuplicate.toObject(),
                dedup: 'phash',
                dedupInfo: { inTarget, ownerIsSubmitter, currentAlbumName },
                pendingDuplicate: true,
                duplicateRequestId: request?._id ? String(request._id) : '',
                duplicateMessage: `该文件与相册「${currentAlbumName || '未归属'}」中的图片相似，已提交管理员确认是否加入当前相册`
              }
            }
            return {
              ...nearDuplicate.toObject(),
              dedup: 'phash',
              dedupInfo: { inTarget, ownerIsSubmitter, currentAlbumName }
            }
          }
        } catch {
          // 比对失败时跳过感知判重，上传流程继续
        }
      }
    }
    // 视频文件跳过图片处理链，直接走视频入库流程
    if (isVideo) {
      return uploadVideoToStorage({
        file, req, isuser, md5, storage, sourceId, bodyIp, albumId, needsReview, tags,
        width, height, duration, format, storageFallback: storage.storageFallback, sourceMeta
      })
    }
    let securityResult, labelResults
    // 如果启用了内容安全检测（视频跳过面向图片的检测链）
    if (ai.enabled && !isVideo) {
      // 先上传到临时位置
      const tempPath = path.join('uploads', 'temp', `${Date.now()}.${path.extname(file.originalname)}`)
      await fs.mkdir(path.dirname(tempPath), { recursive: true })
      await fs.copyFile(file.path, tempPath)
      switch (ai.type) {
        case 'tencent':
          try {
            if (file.size >= 10 * 1024 * 1024) {
              throw new Error('图片大小超过腾讯云图片审查服务最大图片10MB限制')
            }
            // 进行内容安全检测
            const tencent = await tencentCheckImageSecurity(tempPath)
            securityResult = tencent.safe
            labelResults = tencent.Label
            // 删除临时文件
            await fs.unlink(tempPath)
            if (ai.action === 'mark' && tencent.safe === 'Block') {
              throw new Error('图片中包含敏感内容, 已被删除')
            }
          } catch (error) {
            throw error
          }
          break
        case 'aliyun':
          try {
            if (file.size >= 20 * 1024 * 1024) {
              throw new Error('图片大小超过阿里云图片审查服务最大图片20MB限制')
            }
            // 检查图片尺寸
            if (width >= 30000 || height >= 30000) {
              throw new Error('图片高宽超过阿里云图片审查服务最大高宽30000px限制')
            }
            // 进行内容安全检测
            const aliyun = await aliyunCheckImageSecurity(tempPath)
            securityResult = aliyun.safe
            labelResults = aliyun.label
            // 删除临时文件
            await fs.unlink(tempPath)
            if (ai.action === 'mark' && aliyun.safe === 'high') {
              throw new Error('图片中包含敏感内容, 已被删除')
            }
          } catch (error) {
            throw error
          }
          break
        case 'nsfwjs':
          try {
            // 进行内容安全检测
            const nsfwjs = await nsfwjsCheckImageSecurity(tempPath)
            securityResult = nsfwjs.safe
            labelResults = nsfwjs.label
            // 删除临时文件
            await fs.unlink(tempPath)
            if (ai.action === 'mark' && nsfwjs.safe === 'Block') {
              throw new Error('图片中包含敏感内容, 已被删除')
            }
          } catch (error) {
            throw error
          }
          break
        default:
          throw new Error('未知的安全检测类型')
      }
    }
    // 处理图片
    let imageProcessor = sharp(file.path)
    // 生成缩略图
    const thumbnailPath = path.join('uploads', storage.local.path, 'thumbnails')
    await checkAndCreateDir(thumbnailPath)
    const thumbnailFilename = `thumb_${Date.now()}.${upload.convertFormat || format}`
    const thumbnailFullPath = path.join(thumbnailPath, thumbnailFilename)
    // 生成缩略图（这里设置缩略图尺寸为 200x200，保持比例）
    await imageProcessor.clone().resize({
      width: Math.round(width * 0.5),
      height: Math.round(height * 0.5),
      fit: 'inside',
      withoutEnlargement: true
    }).toFile(thumbnailFullPath)
    // 调整尺寸
    if (upload.maxWidth || upload.maxHeight) {
      imageProcessor = imageProcessor.resize({
        width: upload.maxWidth || undefined,
        height: upload.maxHeight || undefined,
        fit: 'inside'
      })
    }
    // 转换格式
    if (upload.convertFormat) {
      switch (upload.convertFormat.toLowerCase()) {
        case 'jpeg':
        case 'jpg':
          imageProcessor = imageProcessor.jpeg()
          break
        case 'png':
          imageProcessor = imageProcessor.png()
          break
        case 'webp':
          // 检查是否为 GIF 动画
          const metadata = await imageProcessor.metadata()
          if (metadata.pages && metadata.pages > 1) {
            // 如果是多帧 GIF，使用 toFormat 方法
            imageProcessor = imageProcessor.toFormat('webp', {
              animated: true,
              effort: 6
            })
          } else {
            // 单帧图片
            imageProcessor = imageProcessor.webp()
          }
          break
        case 'gif':
          imageProcessor = imageProcessor.gif()
          break
        default:
          imageProcessor = imageProcessor.jpeg()
      }
    }
    if (upload.qualityOpen) {
      // 质量参数按目标格式设置：优先转换格式，未配置转换时保持源格式
      const targetFormat = String(upload.convertFormat || format).toLowerCase()
      switch (targetFormat) {
        case 'jpeg':
        case 'jpg':
          imageProcessor = imageProcessor.jpeg({
            quality: upload.quality
          })
          break
        case 'png':
          imageProcessor = imageProcessor.png({
            quality: upload.quality
          })
          break
        case 'webp':
          imageProcessor = imageProcessor.webp({
            quality: upload.quality
          })
          break
      }
    }
    // 添加水印
    if (watermark.enabled) {
      if (watermark.type === 'text' && watermark.text.content) {
        // 添加文字水印
        const { content, fontSize, color, position } = watermark.text
        // 创建文字水印
        const svgText = `
            <svg width="100%" height="100%">
              <style>
                .watermark {
                  font-size: ${fontSize}px;
                  fill: ${color};
                  font-family: Arial, sans-serif;
                }
              </style>
              <text class="watermark" x="50%" y="50%" text-anchor="middle" dominant-baseline="middle">
                ${content}
              </text>
            </svg>
          `
        // 根据位置计算偏移
        let gravity
        switch (position) {
          case 'top-left':
            gravity = 'northwest'
            break
          case 'top-right':
            gravity = 'northeast'
            break
          case 'bottom-left':
            gravity = 'southwest'
            break
          case 'bottom-right':
            gravity = 'southeast'
            break
          case 'center':
            gravity = 'center'
            break
          default:
            gravity = 'southeast'
        }
        // 添加文字水印
        imageProcessor = imageProcessor.composite([{
          input: Buffer.from(svgText),
          gravity,
          top: 10,
          left: 10
        }])
      } else if (watermark.type === 'image' && watermark.image.path) {
        // 添加图片水印
        const { path: watermarkPath, opacity, position } = watermark.image
        // 读取水印图片
        const watermarkBuffer = await sharp(path.join(process.cwd(), watermarkPath))
          .resize(200) // 调整水印大小
          .toBuffer()
        // 根据位置计算偏移
        let gravity
        switch (position) {
          case 'top-left':
            gravity = 'northwest'
            break
          case 'top-right':
            gravity = 'northeast'
            break
          case 'bottom-left':
            gravity = 'southwest'
            break
          case 'bottom-right':
            gravity = 'southeast'
            break
          case 'center':
            gravity = 'center'
            break
          default:
            gravity = 'southeast'
        }
        // 添加图片水印
        imageProcessor = imageProcessor.composite([{
          input: watermarkBuffer,
          gravity,
          top: 10,
          left: 10,
          blend: 'over'
        }])
      }
    }
    // 保存处理后的图片
    const uploadPath = 'uploads' + storage.local.path
    checkAndCreateDir(uploadPath)
    // 生成文件名
    const processedFilename = await generateFileName(file, req, isuser)
    const processedPath = path.join(uploadPath, processedFilename)
    // 确保目录存在
    await checkAndCreateDir(path.dirname(processedPath))
    await imageProcessor.toFile(processedPath)
    // 获取处理后的文件大小
    const processedStats = await fs.stat(processedPath)
    const processedSize = processedStats.size
    // 计算处理后的图片的 SHA-1 值
    const sha1 = await calculateSHA1(processedPath)
    const { url, filePath } = await pushFileToStorage({ storage, processedPath, processedFilename, uploadPath, user: req.user })
    // 保留原图副本：推送到当前存储源，失败仅告警且不影响主图
    let originalUrl = null
    let originalPath = null
    let originalFilename = null
    if (upload.keepOriginal) {
      try {
        originalFilename = await generateFileName(file, req, isuser, fileExt)
        const originalLocalPath = path.join(uploadPath, originalFilename)
        await checkAndCreateDir(path.dirname(originalLocalPath))
        await fs.copyFile(file.path, originalLocalPath)
        const pushed = await pushFileToStorage({
          storage,
          processedPath: originalLocalPath,
          processedFilename: originalFilename,
          uploadPath,
          user: req.user
        })
        originalUrl = pushed.url
        originalPath = pushed.filePath
        if (storage.type !== 'local') {
          await fs.unlink(originalLocalPath)
        }
      } catch ({ message }) {
        console.warn('保留原图失败:', message)
        originalUrl = null
        originalPath = null
        originalFilename = null
      }
    }
    // 清理本地未处理的图片源文件
    try {
      // 等待一小段时间确保文件不再被使用
      await new Promise(resolve => setTimeout(resolve, 100))
      await fs.unlink(file.path)
    } catch (unlinkError) {
      console.error('删除临时文件失败:', unlinkError)
    }
    // 缩略图路径
    const thumb = `/${uploadPath}thumbnails/${thumbnailFilename}`
    // 保存图片记录，添加 SHA-1 值
    // isPublic 缺省为公开，multipart 表单传 'true'/'false' 字符串
    const isPublic = String(req.body?.isPublic ?? 'true').toLowerCase() !== 'false'
    const image = new Image({
      name: file.originalname,
      url,
      thumb,
      md5,
      sha1,
      tags,
      safe: securityResult,
      label: labelResults,
      type: storage.type,
      storageSourceId: sourceId,
      user: isuser ? req.user._id : null,
      isPublic,
      album: albumId,
      // 非本人相册的上传（游客或登录用户）进入待审核；本人相册直接通过
      status: needsReview ? 'pending' : 'approved',
      uploaderEmail: needsReview ? (req.body?.email || (isuser ? req.user?.email : null) || null) : null,
      reviewSource: needsReview ? (isuser ? 'member' : 'guest') : null,
      width,
      height,
      date: capturedAt,
      ip: bodyIp,
      size: processedSize,
      filePath,
      filename: processedFilename,
      mediaType: 'image',
      capturedAt,
      phash,
      originalUrl,
      originalPath,
      originalFilename,
      ...sourceMeta
    })
    // 保存图片信息
    await image.save()
    // 游客待审图片：站内通知 + 邮件提醒（fire-and-forget）
    if (image.status === 'pending') {
      createReviewNotification({
        type: 'tourist_upload',
        albumId,
        applicant: image.uploaderEmail || undefined
      })
      notifyPendingUploader({ email: image.uploaderEmail, albumId, filename: image.name })
    }
    // 遗留 notion 源回退本地：随响应返回提示字段（不入库）
    if (storage.storageFallback) {
      image.storageFallback = storage.storageFallback
    }
    // 上传入库后后台自动推送 Notion（fire-and-forget，不阻塞上传响应）
    autoPush(image._id)
    // 上传日志也添加 SHA-1 值
    const log = new UploadLog({
      user: isuser ? req.user._id : null,
      ip: bodyIp,
      image: image._id,
      originalName: file.originalname,
      size: processedSize,
      format,
      md5,
      width,
      height,
      sha1,
      filename: processedFilename,
    })
    await log.save()
    if (req.dailyUploadGuard) {
      const enforced = await enforceDailyUploadAfterLog(log, req.dailyUploadGuard)
      if (!enforced.ok) {
        const { deleteImage } = await import('../utils/deleteImage.js')
        await deleteImage(image, image._id).catch(() => {})
        throw new Error(enforced.error)
      }
    }
    return image
  } catch ({ message }) {
    try {
      // 等待一小段时间确保文件不再被使用
      await new Promise(resolve => setTimeout(resolve, 100))
      await fs.unlink(file.path)
    } catch (unlinkError) {
      console.error('删除临时文件失败:', unlinkError)
    }
    throw new Error(message)
  }
}

// 用户上传
router.post('/upload', auth, upload.single('image'), checkIpWhitelist, checkDailyLimit, async (req, res) => {
  try {
    const image = await uploadImageToStorage(req.file, req, true)
    res.status(201).json(image)
  } catch ({ message }) {
    if (message && message.includes('图片中包含敏感内容, 已被删除')) {
      const { ip, ai } = await Config.findOne()
      const bodyIp = resolveClientIp(req)
      if (ai.autoBlack && ip.enabled && ip.blacklist.indexOf(bodyIp) === -1) {
        ip.blacklist.push(bodyIp)
        await Config.findOneAndUpdate({}, { $set: { ip } }, { new: true, upsert: true })
        return res.status(400).json({ error: '当前上传IP已被拉黑' })
      }
    }
    return res.status(400).json({ error: message })
  }
})

// 游客上传
router.post('/tourist/upload', upload.single('image'), checkIpWhitelist, checkDailyLimit, async (req, res) => {
  try {
    const { albumId, email } = req.body
    // 相册游客上传：校验相册开关与上传邮箱
    if (albumId) {
      const album = await Album.findById(albumId)
      if (!album || !album.allowTouristUpload) {
        await fs.unlink(req.file.path).catch(() => {})
        return res.status(403).json({ error: '该相册不允许游客上传' })
      }
      const emailStr = String(email || '').trim()
      const isEmail = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailStr)
      const isQq = /^\d{5,12}$/.test(emailStr)
      if (!emailStr || (!isEmail && !isQq)) {
        await fs.unlink(req.file.path).catch(() => {})
        return res.status(400).json({ error: '请填写正确的QQ号或邮箱' })
      }
      req.body.email = isQq ? `${emailStr}@qq.com` : emailStr
    }
    const image = await uploadImageToStorage(req.file, req, false)
    res.status(201).json(image)
  } catch ({ message }) {
    if (message && message.includes('图片中包含敏感内容, 已被删除')) {
      const { ip, ai } = await Config.findOne()
      const bodyIp = resolveClientIp(req)
      if (ai.autoBlack && ip.enabled && ip.blacklist.indexOf(bodyIp) === -1) {
        ip.blacklist.push(bodyIp)
        await Config.findOneAndUpdate({}, { $set: { ip } }, { new: true, upsert: true })
        return res.status(400).json({ error: '当前上传IP已被拉黑' })
      }
    }
    return res.status(400).json({ error: message })
  }
})

// XHS 小程序相册上传：服务令牌调用，落到指定相册，按游客审核语义入库
router.post('/images/albums/:albumId/upload', auth, upload.single('image'), checkIpWhitelist, checkDailyLimit, async (req, res) => {
  const file = req.file
  const fail = (status, error) => {
    if (file?.path) fs.unlink(file.path).catch(() => {})
    return res.status(status).json({ error })
  }
  if (!req.isService) return fail(403, '仅服务令牌可调用')
  if (!file) return fail(400, '请选择图片文件')
  try {
    const album = await Album.findById(req.params.albumId)
    if (!album) return fail(404, '目标相册不存在')
    const owner = await User.findById(album.user)
    if (!owner) return fail(404, '相册所有者不存在')
    const emailStr = String(req.body?.email || '').trim()
    const isEmail = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailStr)
    const isQq = /^\d{5,12}$/.test(emailStr)
    if (!isEmail && !isQq) return fail(400, '上传邮箱无效')
    const email = isQq ? `${emailStr}@qq.com` : emailStr
    req.user = owner
    // 服务端解析入库可要求直接过审，其余场景仍按相册设置进入审核
    const autoApprove = String(req.body?.autoApprove || '') === '1'
    req.body = { ...req.body, albumId: String(album._id), email }
    const image = await uploadImageToStorage(file, req, true, {
      review: autoApprove ? false : Boolean(album.allowTouristUpload)
    })
    return res.status(201).json({
      id: String(image._id),
      status: image.pendingDuplicate ? 'pending' : image.status || 'pending',
      dedup: image.dedup || '',
      pendingDuplicate: Boolean(image.pendingDuplicate),
      url: image.url || '',
      thumb: image.thumb || '',
      r2Url: image.r2Url || ''
    })
  } catch ({ message }) {
    return fail(400, message || '上传失败')
  }
})

// 压缩包导入：multer 落盘至 uploads/tmp/zip-import/<token>.zip
const zipUpload = multer({
  storage: multer.diskStorage({
    destination: (req, file, cb) => {
      const dir = path.join('uploads', 'tmp', 'zip-import')
      fs.mkdir(dir, { recursive: true })
        .then(() => cb(null, dir))
        .catch(cb)
    },
    filename: (req, file, cb) => {
      const token = crypto.randomBytes(16).toString('hex')
      req.zipToken = token
      cb(null, `${token}.zip`)
    }
  }),
  limits: { fileSize: (Number(process.env.ZIP_IMPORT_MAX_ZIP_MB) || 2048) * 1024 * 1024 },
  fileFilter: (req, file, cb) => {
    if (path.extname(file.originalname).toLowerCase() !== '.zip') {
      return cb(new Error('仅支持 .zip 压缩包'))
    }
    cb(null, true)
  }
})

const cleanupZipFile = (file) => {
  if (file?.path) fs.unlink(file.path).catch(() => {})
}

const handleZipSubmit = async (req, res, isuser) => {
  if (!req.file) return res.status(400).json({ error: '请选择压缩包文件' })
  try {
    // 同用户（游客按 IP）活动任务互斥
    const activeFilter = isuser
      ? { user: req.user._id, status: { $in: ['pending', 'processing'] } }
      : { tourist: true, ip: resolveClientIp(req), status: { $in: ['pending', 'processing'] } }
    const active = await ZipImportJob.findOne(activeFilter).select('token')
    if (active) {
      cleanupZipFile(req.file)
      return res.status(409).json({ error: '已有导入任务正在进行中', duplicateActive: active.token })
    }

    // 压缩包结构、条目数与解压总量在后台任务中校验，上传接口只负责落盘与入队
    const { albumId, email } = req.body
    // 游客上传到相册：校验相册开关与上传邮箱（与单图游客上传一致）
    if (albumId && !isuser) {
      const album = await Album.findById(albumId)
      if (!album || !album.allowTouristUpload) {
        cleanupZipFile(req.file)
        return res.status(403).json({ error: '该相册不允许游客上传' })
      }
      if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(email))) {
        cleanupZipFile(req.file)
        return res.status(400).json({ error: '请填写正确的上传邮箱' })
      }
    }
    // 登录用户：本人相册或管理角色（admin/founder）可导入，越权目标直接失败
    if (albumId && isuser) {
      const album = await Album.findById(albumId)
      if (!album) {
        cleanupZipFile(req.file)
        return res.status(403).json({ error: '目标相册不存在' })
      }
      const owns = String(album.user) === String(req.user._id)
      const privileged = req.user.founder || req.user.role === 'admin'
      if (!owns && !privileged) {
        cleanupZipFile(req.file)
        return res.status(403).json({ error: '仅可导入到本人相册' })
      }
    }

    const job = new ZipImportJob({
      token: req.zipToken,
      status: 'pending',
      user: isuser ? req.user._id : null,
      tourist: !isuser,
      ip: resolveClientIp(req),
      email: isuser ? '' : String(email || ''),
      albumId: albumId || null,
      isPublic: String(req.body?.isPublic ?? 'true').toLowerCase() !== 'false',
      tags: sanitizeTags(req.body?.tags),
      zipPath: req.file.path,
      fileName: String(req.file.originalname || ''),
      total: 0
    })
    await job.save()
    enqueueZipJob(job.token)
    res.status(202).json({ token: job.token, total: job.total, status: job.status, backup: job.backup })
  } catch ({ message }) {
    cleanupZipFile(req.file)
    res.status(400).json({ error: message })
  }
}

// 用户提交压缩包导入
router.post('/upload/zip', auth, zipUpload.single('zip'), checkIpWhitelist, checkDailyLimit, async (req, res) => {
  await handleZipSubmit(req, res, true)
})

// 游客提交压缩包导入
router.post('/tourist/upload/zip', zipUpload.single('zip'), checkIpWhitelist, checkDailyLimit, async (req, res) => {
  await handleZipSubmit(req, res, false)
})

// 导入进度查询：登录者凭归属校验，游客凭 token 校验
const attachUserIfPresent = async (req, res, next) => {
  try {
    const raw = req.header('Authorization')?.replace('Bearer ', '')
    if (raw) {
      const decoded = verifyAccessToken(raw)
      const user = await User.findById(decoded.userId)
      if (user) req.user = user
    }
  } catch {
    // 无有效登录态时按游客处理，由任务归属继续校验
  }
  next()
}

router.get('/upload/zip/:token', attachUserIfPresent, async (req, res) => {
  try {
    // 轮询默认保持轻量；终态后前端按需 withLogs=1 拉取条目级日志
    const withLogs = req.query.withLogs === '1'
    const job = await ZipImportJob.findOne({ token: req.params.token })
      .select(
        withLogs
          ? 'status total processed counts errors logs failureReason backup user tourist createdAt updatedAt'
          : 'status total processed counts errors failureReason backup user tourist createdAt updatedAt'
      )
    if (!job) return res.status(404).json({ error: '导入任务不存在' })
    if (req.user && job.user && String(job.user) !== String(req.user._id)) {
      return res.status(403).json({ error: '无权查看该导入任务' })
    }
    res.json({
      status: job.status,
      total: job.total,
      processed: job.processed,
      counts: job.counts,
      errors: job.errors,
      failureReason: job.failureReason,
      backup: job.backup,
      ...(withLogs ? { logs: job.logs || [] } : {})
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 上传用户头像
router.post('/upload-avatar', auth, upload.single('image'), async (req, res) => {
  const { file, user } = req
  try {
    const { site, upload } = await Config.findOne()
    // 检查有没有填写网站URL
    if (!site.url) {
      throw new Error('请先配置网站URL')
    }
    if (!file) {
      return res.status(400).json({ error: '请选择要上传的图片' })
    }
    if (file.size > upload.maxSize * 1024 * 1024) {
      throw new Error(`文件大小不能超过 ${upload.maxSize}MB`)
    }
    // 获取图片信息
    const { format, width, height } = await sharp(file.path).metadata()
    // 检查图片格式
    if (!upload.allowedFormats.includes(format)) {
      throw new Error('不支持的图片格式')
    }
    // 检查图片尺寸
    if (upload.minWidth && width < upload.minWidth) {
      throw new Error(`图片宽度不能小于 ${upload.minWidth}px`)
    }
    if (upload.minHeight && height < upload.minHeight) {
      throw new Error(`图片高度不能小于 ${upload.minHeight}px`)
    }
    // 处理头像图片
    const imageProcessor = sharp(file.path)
      .resize(100, 100, {
        fit: 'cover',
        position: 'center'
      }).webp({ quality: 80 })
    // 生成文件名
    const filename = `avatar_${user._id}_${Date.now()}.webp`
    const uploadPath = 'uploads/avatars'
    await checkAndCreateDir(uploadPath)
    const filePath = path.join(uploadPath, filename)
    // 保存处理后的图片
    await imageProcessor.toFile(filePath)
    const url = `/${uploadPath}/${filename}`
    // 更新用户头像
    const userinfo = await User.findById(user._id)
    userinfo.avatar = url
    await userinfo.save()
    if (user.avatar) {
      const name = user.avatar.replace(`${uploadPath}/`, '')
      // 删除旧的头像
      await fs.unlink(path.join(uploadPath, name))
    }
    // 清理临时文件
    await fs.unlink(file.path)
    res.json({ message: user.avatar ? '头像上传成功, 旧头像已删除' : '头像上传成功', avatar: url })
  } catch ({ message }) {
    await fs.unlink(file.path)
    res.status(400).json({ error: message })
  }
})

export default router