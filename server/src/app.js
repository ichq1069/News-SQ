import express from 'express'
import cors from 'cors'
import mongoose from 'mongoose'
import dotenv from 'dotenv'
import bodyParser from 'body-parser'
import authRoutes from './routes/auth.js'
import oauthRoutes from './routes/oauth.js'
import imageRoutes from './routes/images.js'
import adminRoutes from './routes/admin.js'
import configRoutes from './routes/config.js'
import logsRoutes from './routes/logs.js'
import unifiedRoutes from './routes/unified.js'
import { errorHandler } from './middleware/errorHandler.js'
import { Config } from './models/Config.js'
import path from 'path'
import fs from 'fs'
import requestIP from 'request-ip'
import { fileURLToPath } from 'url'
import publicRoutes from './routes/public.js'
import parseRoutes from './routes/parse.js'
import storageGroupRoutes from './routes/storageGroups.js'
import displayRoutes from './routes/display.js'
import { initializeImageVisibility } from './utils/initImageVisibility.js'
import { initializeMediaTypes } from './utils/initMediaTypes.js'
import { startLinkScheduler } from './services/linkScheduler.js'
import { startCloudImportScheduler } from './services/cloudImportScheduler.js'
import { startImportTaskWatchdog } from './services/importTaskWatchdog.js'
import { recoverZipJobs } from './services/zipImportQueue.js'
import { startTelegramMirrorScheduler } from './services/telegramMirrorScheduler.js'

dotenv.config()

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const app = express()

app.set('trust proxy', false) // default is false
app.use(requestIP.mw({ attributeName: 'clientIP' }))
// 中间件：仅允许本站与显式配置的跨域来源（逗号分隔 CORS_ORIGINS）
const allowedOrigins = new Set(
  String(process.env.CORS_ORIGINS || 'https://stb.wo58.cn')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
)
const isAllowedOrigin = (origin) => {
  if (!origin) return true
  if (allowedOrigins.has(origin)) return true
  try {
    const host = new URL(origin).hostname
    return host === 'localhost' || host === '127.0.0.1'
  } catch {
    return false
  }
}
app.use(cors({
  origin (origin, callback) {
    callback(null, isAllowedOrigin(origin))
  },
  credentials: true
}))
// 4mb：网页导入单次可提交约 1000 条 Google 图片 URL（单条约 2.5KB）
app.use(express.json({ limit: '4mb' }))
app.use(bodyParser.urlencoded({ extended: true }))
app.use(bodyParser.json({ limit: '4mb' }))
app.use('/uploads', express.static('uploads', {
  // 文件名含毫秒时间戳不会被覆盖，允许浏览器强缓存一年，灯箱二次打开直接命中本地缓存
  maxAge: '365d',
  immutable: true
}))

// 路由
app.use('/api/auth', authRoutes)
app.use('/api/images', displayRoutes)
app.use('/api', imageRoutes)
app.use('/oauth', oauthRoutes)
app.use('/api/admin/unified', unifiedRoutes)
app.use('/api/admin', adminRoutes)
app.use('/api/admin', configRoutes)
app.use('/api/admin', logsRoutes)
app.use('/api/admin/storage-groups', storageGroupRoutes)
app.use('/api/public', publicRoutes)
app.use('/api/parse', parseRoutes)

// 静态文件服务：Vite 产物带内容哈希，允许 CDN/浏览器强缓存；index.html 每次回源校验
app.use(express.static(path.join(__dirname, '../public'), {
  setHeaders(res, filePath) {
    if (filePath.includes(`${path.sep}assets${path.sep}`)) {
      res.setHeader('Cache-Control', 'public, max-age=31536000, immutable')
    } else if (filePath.endsWith('index.html')) {
      res.setHeader('Cache-Control', 'no-cache')
    }
  }
}))

// 旧版 index.html 可能被 CDN 缓存，仍引用已下线的入口文件名；统一回退到当前入口，避免整站白屏
app.get(/^\/assets\/index-[A-Za-z0-9_-]+\.js$/, (req, res, next) => {
  const requested = path.join(__dirname, '../public', req.path)
  if (fs.existsSync(requested)) return next()
  try {
    const html = fs.readFileSync(path.join(__dirname, '../public/index.html'), 'utf8')
    const match = html.match(/\/assets\/(index-[A-Za-z0-9_-]+\.js)/)
    if (!match) return next()
    res.set('Cache-Control', 'no-cache').type('application/javascript')
    return res.sendFile(path.join(__dirname, '../public/assets', match[1]))
  } catch {
    return next()
  }
})

// 所有未匹配的路由都返回前端页面；API 路径未匹配时按 404 处理（如下线的 /api/notion-files）
app.get('*', (req, res, next) => {
  if (req.path.startsWith('/api')) {
    return res.status(404).json({ error: `Cannot GET ${req.path}` })
  }
  // 构建产物缺失时返回 404，避免把 index.html 当作 JS/CSS 回给 CDN 造成错误缓存
  if (req.path.startsWith('/assets/') || /\.(js|css|map|png|jpe?g|gif|svg|webp|ico|woff2?|ttf)$/i.test(req.path)) {
    return res.status(404).type('text/plain').send('Not Found')
  }
  res.set('Cache-Control', 'no-cache')
  res.sendFile(path.join(__dirname, '../public/index.html'))
})

// 错误处理
app.use(errorHandler)

// 数据库连接配置
const connectDB = async () => {
  const maxRetries = 5
  let retries = 0

  while (retries < maxRetries) {
    try {
      await mongoose.connect(process.env.MONGODB_URI, {
        serverSelectionTimeoutMS: 5000, // 超时时间
        socketTimeoutMS: 45000, // Socket 超时时间
      })
      console.log('MongoDB数据库连接成功')
      // 初始化配置
      await Config.initialize()
      // 补齐历史图片的公开状态字段
      await initializeImageVisibility()
      // 补齐历史图片的媒体类型字段
      await initializeMediaTypes()
      return
    } catch (error) {
      retries++
      console.log(`MongoDB连接尝试${retries}失败：`, error.message)
      if (retries === maxRetries) {
        console.error(`在${maxRetries}次尝试后连接到MongoDB失败`)
        throw error
      }
      // 等待 5 秒后重试
      await new Promise(resolve => setTimeout(resolve, 5000))
    }
  }
}

// 启动服务器
const startServer = async () => {
  try {
    await connectDB()
    await recoverZipJobs()
    app.listen(process.env.PORT, () => {
      console.log(`后端服务正在${process.env.PORT}端口上运行`)
      startLinkScheduler()
      startCloudImportScheduler()
      startImportTaskWatchdog()
      startTelegramMirrorScheduler()
    })
  } catch (error) {
    console.error('启动后端服务失败：', error)
    process.exit(1)
  }
}

startServer() 