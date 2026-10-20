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
import { errorHandler } from './middleware/errorHandler.js'
import { Config } from './models/Config.js'
import path from 'path'
import requestIP from 'request-ip'
import { fileURLToPath } from 'url'
import publicRoutes from './routes/public.js'
import parseRoutes from './routes/parse.js'
import storageGroupRoutes from './routes/storageGroups.js'
import { initializeImageVisibility } from './utils/initImageVisibility.js'
import { initializeMediaTypes } from './utils/initMediaTypes.js'
import { startLinkScheduler } from './services/linkScheduler.js'
import { startCloudImportScheduler } from './services/cloudImportScheduler.js'
import { startImportTaskWatchdog } from './services/importTaskWatchdog.js'
import { recoverZipJobs } from './services/zipImportQueue.js'

dotenv.config()

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const app = express()

app.set('trust proxy', false) // default is false
app.use(requestIP.mw({ attributeName: 'clientIP' }))
// 中间件
app.use(cors())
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
app.use('/api', imageRoutes)
app.use('/oauth', oauthRoutes)
app.use('/api/admin', adminRoutes)
app.use('/api/admin', configRoutes)
app.use('/api/admin', logsRoutes)
app.use('/api/admin/storage-groups', storageGroupRoutes)
app.use('/api/public', publicRoutes)
app.use('/api/parse', parseRoutes)

// 静态文件服务
app.use(express.static(path.join(__dirname, '../public')))

// 所有未匹配的路由都返回前端页面；API 路径未匹配时按 404 处理（如下线的 /api/notion-files）
app.get('*', (req, res, next) => {
  if (req.path.startsWith('/api')) {
    return res.status(404).json({ error: `Cannot GET ${req.path}` })
  }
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
    })
  } catch (error) {
    console.error('启动后端服务失败：', error)
    process.exit(1)
  }
}

startServer() 