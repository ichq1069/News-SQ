import express from 'express'
import multer from 'multer'
import path from 'path'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { Config } from '../models/Config.js'
import { testStorageSource } from '../utils/storageTest.js'
import sharp from 'sharp'
import fs from 'fs/promises'

const router = express.Router()

// 配置文件上传
const storage = multer.diskStorage({
  destination: async (req, file, cb) => {
    try {
      // 确保临时目录存在
      await fs.mkdir(path.join('uploads', 'temp'), { recursive: true })
      cb(null, path.join('uploads', 'temp'))
    } catch ({ message }) {
      cb(error)
    }
  },
  filename: (req, file, cb) => {
    cb(null, `temp_${Date.now()}${path.extname(file.originalname)}`)
  }
})

const upload = multer({
  storage, fileFilter: (req, file, cb) => {
    if (file.mimetype.startsWith('image/')) {
      cb(null, true)
    } else {
      cb(new Error('只能上传图片文件'))
    }
  }
})

// 获取系统配置
router.post('/config', auth, checkRole(['admin']), async (req, res) => {
  try {
    await Config.initialize()
    let config = await Config.findOne()
    const { _id, __v, ...configWithoutId } = config.toObject()
    res.json(configWithoutId)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 各存储类型必填凭证，保存时校验
const STORAGE_REQUIRED = {
  local: [],
  oss: ['accessKeyId', 'accessKeySecret', 'bucket'],
  cos: ['secretId', 'secretKey', 'bucket', 'region'],
  s3: ['accessKeyId', 'secretAccessKey', 'bucket'],
  r2: ['accountId', 'accessKeyId', 'secretAccessKey', 'bucket'],
  qiniu: ['accessKey', 'secretKey', 'bucket'],
  upyun: ['service', 'operator', 'password'],
  sftp: ['host', 'username'],
  ftp: ['host', 'username'],
  webdav: ['url'],
  telegram: ['botToken', 'chatId'],
  github: ['token', 'owner', 'repo']
}

// 校验存储源列表：非空、名称唯一、凭证完整、默认源必须启用
const validateStorageSources = (storage) => {
  const sources = storage.sources
  if (!Array.isArray(sources) || sources.length === 0) {
    return '至少需要配置一个存储源'
  }
  const names = new Set()
  for (const source of sources) {
    if (!source || !source.name || !source.type) {
      return '存储源的名称与类型不能为空'
    }
    if (names.has(source.name)) {
      return `存储源名称重复：${source.name}`
    }
    names.add(source.name)
    const required = STORAGE_REQUIRED[source.type] || []
    const cfg = source[source.type] || {}
    const missing = required.filter(key => cfg[key] === undefined || cfg[key] === null || cfg[key] === '')
    if (missing.length > 0) {
      return `存储源「${source.name}」缺少必填项：${missing.join('、')}`
    }
  }
  const enabledSources = sources.filter(s => s.enabled)
  if (enabledSources.length === 0) {
    return '至少需要启用一个存储源'
  }
  const defaultSource = sources.find(s => s.id === storage.defaultSourceId && s.enabled)
  if (!defaultSource) {
    return '默认存储源必须指向一个启用中的存储源'
  }
  return ''
}

// 更新系统配置
router.put('/config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const body = req.body
    if (body.storage) {
      const error = validateStorageSources(body.storage)
      if (error) {
        return res.status(400).json({ error })
      }
      // 同步遗留单存储字段，兼容旧读取路径
      const defaultSource = body.storage.sources.find(s => s.id === body.storage.defaultSourceId)
      body.storage.type = defaultSource.type
      if (defaultSource[defaultSource.type]) {
        body.storage[defaultSource.type] = defaultSource[defaultSource.type]
      }
    }
    await Config.findOneAndUpdate({}, { $set: body }, { new: true, upsert: true })
    res.status(200).json({ message: '站点配置保存成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 存储源连接测试：保存前验证凭证与连通性
router.post('/storage/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { source } = req.body
    if (!source || !source.type) {
      return res.status(400).json({ error: '缺少存储源或类型' })
    }
    const required = STORAGE_REQUIRED[source.type]
    if (!required) {
      return res.status(400).json({ error: `不支持测试的存储类型：${source.type}` })
    }
    const cfg = source[source.type] || {}
    const missing = required.filter(key => cfg[key] === undefined || cfg[key] === null || cfg[key] === '')
    if (missing.length > 0) {
      return res.status(400).json({ error: `存储源缺少必填项：${missing.join('、')}` })
    }
    const message = await testStorageSource(source)
    res.json({ success: true, message })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 上传水印图片
router.post('/upload-watermark', auth, checkRole(['admin']), upload.single('image'), async (req, res) => {
  try {
    const { file } = req
    if (!file) {
      return res.status(400).json({ error: '请选择要上传的图片' })
    }
    // 确保水印目录存在
    await fs.mkdir(path.join('uploads', 'watermarks'), { recursive: true })
    // 生成水印文件名
    const watermarkFilename = `watermark_${Date.now()}.png`
    const watermarkPath = path.join('uploads', 'watermarks', watermarkFilename)
    // 处理水印图片
    await sharp(file.path)
      .resize(200) // 限制水印大小
      .png() // 转换为PNG格式以支持透明度
      .toFile(watermarkPath)
    // 删除临时文件
    await fs.unlink(file.path)
    const relativePath = `/uploads/watermarks/${watermarkFilename}`
    // 更新配置中的水印图片路径
    await Config.findOneAndUpdate({}, { 'watermark.image.path': relativePath }, { upsert: true })
    res.json({ path: relativePath })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

export default router 