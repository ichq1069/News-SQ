import AdmZip from 'adm-zip'
import path from 'path'
import fs from 'fs/promises'
import { ZipImportJob } from '../models/ZipImportJob.js'
import { User } from '../models/User.js'
import { Config } from '../models/Config.js'
import { UploadLog } from '../models/UploadLog.js'
import { VIDEO_EXTENSIONS } from '../utils/videoMeta.js'
import { Album } from '../models/Album.js'
import { sendAlbumNotify, imageReviewMail } from '../utils/mailer.js'
import { uploadToR2 } from '../utils/oss.js'
import { startOfShanghaiDay } from '../utils/shanghaiTime.js'

// 每处理 BATCH_SIZE 条持久化一次进度
const BATCH_SIZE = 10
// 条目级日志上限，超出后追加一条截断占位
const MAX_JOB_LOGS = 2000
// 任务终态续期：保留 30 天供导入历史回看（schema 默认 24h 用于 pending/processing）
const TERMINAL_RETENTION_MS = 30 * 24 * 60 * 60 * 1000

const queue = []
let pumping = false

const entryExt = (entryName) => path.extname(String(entryName || '')).toLowerCase().slice(1)

// 条目路径清洗：反斜杠归一、拒绝穿越与绝对路径，仅保留安全的文件名
const safeEntryName = (entryName) => {
  const normalized = String(entryName || '').replace(/\\/g, '/').trim()
  if (!normalized || normalized.startsWith('/') || /^[a-zA-Z]:/.test(normalized)) return null
  const segments = normalized.split('/')
  // 拒绝路径穿越（..）与空段，仅保留纯文件名
  if (segments.some(seg => seg === '..' || seg === '.')) return null
  const base = segments[segments.length - 1]
  if (!base || base === '.' || base === '..') return null
  return base
}

const cleanupJobFiles = async (job) => {
  const extractDir = path.join('uploads', 'tmp', 'zip-import', job.token)
  await fs.rm(extractDir, { recursive: true, force: true }).catch(() => {})
  if (job.zipPath) await fs.unlink(job.zipPath).catch(() => {})
}

const failJob = async (job, reason) => {
  job.status = 'failed'
  job.failureReason = reason
  job.updatedAt = new Date()
  job.expiresAt = new Date(Date.now() + TERMINAL_RETENTION_MS)
  job.markModified('counts')
  job.markModified('logs')
  job.markModified('expiresAt')
  await job.save().catch(() => {})
}

// 游客压缩包导入完成回执：汇总告知已提交审核（单封，随任务完成发送）
const notifyZipUploader = async (job) => {
  if (!job.tourist || !job.email || !job.albumId || !job.counts?.imported) return
  try {
    const album = await Album.findById(job.albumId).select('name').lean()
    if (!album) return
    const mail = await imageReviewMail({
      kind: 'submitted',
      albumName: album.name,
      filename: `${job.counts.imported} 个文件`
    })
    await sendAlbumNotify({ to: job.email, subject: mail.subject, html: mail.html })
  } catch (error) {
    console.error('压缩包待审回执发送失败:', error.message)
  }
}

const backupZipToR2 = async (job, config) => {
  if (job.backup?.status === 'done') return
  const r2 = config?.storage?.r2
  if (!r2?.accountId || !r2?.accessKeyId || !r2?.secretAccessKey || !r2?.bucket) {
    job.backup = { status: 'skipped', key: '', url: '', error: '未配置 R2', at: new Date() }
    await ZipImportJob.updateOne({ _id: job._id }, { $set: { backup: job.backup } }).catch(() => {})
    pushZipLog(job, job.fileName || '压缩包', 'backup', '未配置 R2，已跳过备份')
    job.markModified('logs')
    await job.save().catch(() => {})
    return
  }
  job.backup = { status: 'uploading', key: '', url: '', error: '', at: null }
  await ZipImportJob.updateOne({ _id: job._id }, { $set: { backup: job.backup } }).catch(() => {})
  try {
    const safeName = path.basename(job.fileName || `${job.token}.zip`)
      .replace(/[^\w.\-\u4e00-\u9fa5]+/g, '_')
      .slice(0, 120) || `${job.token}.zip`
    const day = new Date().toISOString().slice(0, 10)
    const key = `zip-import/${day}/${job.token}-${safeName}`
    const url = await uploadToR2(job.zipPath, { r2 }, key)
    job.backup = { status: 'done', key, url, error: '', at: new Date() }
    await ZipImportJob.updateOne({ _id: job._id }, { $set: { backup: job.backup } }).catch(() => {})
    pushZipLog(job, safeName, 'backup', '压缩包已上传 R2 备份')
    job.markModified('logs')
    await job.save().catch(() => {})
  } catch (error) {
    const reason = error?.message || 'R2 备份失败'
    job.backup = { status: 'failed', key: '', url: '', error: reason, at: new Date() }
    await ZipImportJob.updateOne({ _id: job._id }, { $set: { backup: job.backup } }).catch(() => {})
    pushZipLog(job, job.fileName || '压缩包', 'backup', `R2 备份失败：${reason}`)
    job.markModified('logs')
    await job.save().catch(() => {})
  }
}

const runJob = async (token) => {
  const job = await ZipImportJob.findOne({ token })
  if (!job || job.status !== 'pending') return
  job.status = 'processing'
  job.updatedAt = new Date()
  await job.save()

  const extractDir = path.join('uploads', 'tmp', 'zip-import', token)
  let backupTask = null
  try {
    const config = await Config.findOne()
    const { site, upload } = config
    // 压缩包备份与解压转存并行执行，备份失败不影响导入
    backupTask = backupZipToR2(job, config)

    const allowedFormats = new Set(
      (upload.allowedFormats || []).map(value => String(value).toLowerCase().replace(/^\./, ''))
    )
    const maxTotalBytes = (Number(process.env.ZIP_IMPORT_MAX_TOTAL_MB) || 2048) * 1024 * 1024
    const maxSizeBytes = upload.maxSize * 1024 * 1024
    const dailyLimit = Number(upload.dailyLimit) || 0
    const user = job.user ? await User.findById(job.user) : null
    const isuser = !job.tourist
    const pseudoReq = {
      user: user || undefined,
      ip: job.ip || '',
      body: {
        albumId: job.albumId ? String(job.albumId) : '',
        isPublic: job.isPublic ? 'true' : 'false',
        tags: job.tags,
        email: job.email
      }
    }

    let entries
    try {
      entries = new AdmZip(job.zipPath).getEntries().filter(entry => !entry.isDirectory)
    } catch ({ message }) {
      await failJob(job, `压缩包无法读取：${message}`)
      return
    }
    const maxEntries = Number(process.env.ZIP_IMPORT_MAX_ENTRIES) || 10000
    if (entries.length > maxEntries) {
      await failJob(job, `压缩包条目数超过上限 ${maxEntries}`)
      return
    }
    const totalBytes = entries.reduce((sum, entry) => sum + (entry.header?.size || 0), 0)
    if (totalBytes > maxTotalBytes) {
      await failJob(job, '压缩包解压后数据量超出上限，任务已中止')
      return
    }
    const importableEntries = new Set(entries.filter(entry => {
      const ext = entryExt(entry.entryName)
      return allowedFormats.has(ext) && !VIDEO_EXTENSIONS.has(ext)
    }))
    if (importableEntries.size === 0) {
      await failJob(job, '压缩包内没有可导入的图片')
      return
    }
    job.total = importableEntries.size
    await job.save()

    await fs.mkdir(extractDir, { recursive: true })

    const { uploadImageToStorage } = await import('../routes/images.js')
    let processedSinceSave = 0
    let extractedBytes = 0
    let seq = 0

    // 单条导入：条目落盘后走既有上传链（含 MD5 与感知指纹判重）
    const importEntry = async (baseName, entry) => {
      const targetPath = path.join(extractDir, `${seq++}-${baseName}`)
      let data
      try {
        data = await entry.getData()
      } catch {
        job.counts.failed++
        pushError(job, baseName, '读取压缩包条目失败')
        pushZipLog(job, baseName, 'fail', '读取压缩包条目失败')
        return
      }
      if (data.length > maxSizeBytes) {
        job.counts.skippedTooLarge++
        pushZipLog(job, baseName, 'skip', `超出单文件大小上限（${Math.round(maxSizeBytes / 1024 / 1024)}MB）`)
        return
      }
      await fs.writeFile(targetPath, data)
      extractedBytes += data.length
      try {
        const image = await uploadImageToStorage(
          { path: targetPath, size: data.length, originalname: baseName },
          pseudoReq,
          isuser,
          { trustAlbum: true }
        )
        if (image.dedup === 'phash') {
          job.counts.phashHits++
          pushZipLog(job, baseName, 'phash', phashReason(image.dedupInfo))
        } else if (image.dedup === 'md5') {
          job.counts.md5Hits++
          if (image.dedupInfo?.inTarget) job.counts.md5Linked++
          else job.counts.md5Unlinked++
          pushZipLog(job, baseName, 'md5', md5Reason(image.dedupInfo))
        } else {
          job.counts.imported++
          pushZipLog(job, baseName, 'imported', job.albumId ? '新图片入库并关联目标相册' : '新图片入库（独立图片）')
        }
      } catch (error) {
        job.counts.failed++
        pushError(job, baseName, error?.message || '导入失败')
        pushZipLog(job, baseName, 'fail', error?.message || '导入失败')
      }
    }

    for (const entry of entries) {
      const ext = entryExt(entry.entryName)
      const baseName = safeEntryName(entry.entryName)
      const importable = importableEntries.has(entry)
      if (!baseName) {
        // 路径穿越与绝对路径等不安全条目
        job.counts.skippedUnsafe++
        pushZipLog(job, entry.entryName || '(非法路径)', 'skip', '路径不安全，已跳过')
      } else if (!importable) {
        // 非图片（视频、文档、内嵌套压缩包等）跳过
        job.counts.skippedNonImage++
        pushZipLog(job, baseName, 'skip', '非图片格式（视频/文档/压缩包等），已跳过')
      } else if (entry.header?.size > maxSizeBytes) {
        job.counts.skippedTooLarge++
        pushZipLog(job, baseName, 'skip', `超出单文件大小上限（${Math.round(maxSizeBytes / 1024 / 1024)}MB）`)
      } else if (extractedBytes + (entry.header?.size || 0) > maxTotalBytes) {
        await failJob(job, '压缩包解压后数据量超出上限，任务已中止')
        return
      } else if (dailyLimit) {
        // 每日上传限额逐条应用：耗尽即中止任务
        // 写入后再复核一次，关闭与并发单张上传的 count-then-act 窗口
        const startOfDay = startOfShanghaiDay()
        const used = await UploadLog.countDocuments({
          user: site.anonymousUpload ? null : (job.user || null),
          createdAt: { $gte: startOfDay }
        })
        if (used >= dailyLimit) {
          await failJob(job, '已达到每日上传限制，任务已中止')
          return
        }
        await importEntry(baseName, entry)
        const usedAfter = await UploadLog.countDocuments({
          user: site.anonymousUpload ? null : (job.user || null),
          createdAt: { $gte: startOfDay }
        })
        if (usedAfter > dailyLimit) {
          await failJob(job, '已达到每日上传限制，任务已中止')
          return
        }
      } else {
        await importEntry(baseName, entry)
      }
      if (importable) job.processed++

      processedSinceSave++
      if (processedSinceSave >= BATCH_SIZE) {
        processedSinceSave = 0
        job.updatedAt = new Date()
        job.markModified('counts')
        job.markModified('logs')
        await job.save()
      }
    }

    job.status = 'done'
    job.updatedAt = new Date()
    job.expiresAt = new Date(Date.now() + TERMINAL_RETENTION_MS)
    job.markModified('counts')
    job.markModified('logs')
    job.markModified('expiresAt')
    await job.save()
    notifyZipUploader(job)
  } catch (error) {
    await failJob(job, error?.message || '任务执行异常')
  } finally {
    if (backupTask) await backupTask.catch(() => {})
    await cleanupJobFiles(job)
  }
}

// errors 明细上限 50 条
const pushError = (job, name, reason) => {
  if (job.errors.length < 50) job.errors.push({ name, reason })
}

// 条目级日志上限 2000 条，超出追加一条截断占位后停止记录
const pushZipLog = (job, name, action, reason) => {
  if (job.logs.length >= MAX_JOB_LOGS) {
    const last = job.logs[job.logs.length - 1]
    if (last?.action !== 'truncated') {
      job.logs.push({ name: '', action: 'truncated', reason: `日志超出 ${MAX_JOB_LOGS} 条上限，后续条目已截断` })
    }
    return
  }
  job.logs.push({ name, action, reason })
}

// 秒传/去重去向文案（供条目日志与前端提示展示）
const dedupWhere = (info) => (info?.currentAlbumName ? `原相册「${info.currentAlbumName}」` : '独立图片')

const md5Reason = (info) => {
  if (!info) return 'MD5 命中已有图片'
  if (info.inTarget) return 'MD5 命中已有图片，已关联到目标相册'
  if (!info.ownerIsSubmitter) return `MD5 命中他人图片，保持原归属（${dedupWhere(info)}）未关联`
  return `MD5 命中本人图片，保持原归属（${dedupWhere(info)}）未关联`
}

const phashReason = (info) => {
  if (!info) return '感知去重命中已有图片，未入库'
  if (info.inTarget) return '感知去重命中，已关联到目标相册'
  return `感知去重命中，未入库，保持原归属（${dedupWhere(info)}）`
}

const pump = async () => {
  if (pumping) return
  pumping = true
  try {
    while (queue.length > 0) {
      const token = queue.shift()
      try {
        await runJob(token)
      } catch (error) {
        console.error(`压缩包导入任务 ${token} 执行异常:`, error?.message || error)
      }
    }
  } finally {
    pumping = false
  }
}

// 入队并触发串行泵（全局并发 1）
export const enqueueZipJob = (token) => {
  if (!queue.includes(token)) queue.push(token)
  if (!pumping) void pump()
}

// 启动恢复：pending 重入队，processing 标记中断失败
export const recoverZipJobs = async () => {
  try {
    const interrupted = await ZipImportJob.find({ status: 'processing' })
    for (const job of interrupted) {
      await failJob(job, '服务重启导致任务中断')
      await cleanupJobFiles(job)
    }
    const pending = await ZipImportJob.find({ status: 'pending' }).sort({ createdAt: 1 })
    for (const job of pending) enqueueZipJob(job.token)
    if (interrupted.length > 0 || pending.length > 0) {
      console.log(`压缩包导入恢复：中断 ${interrupted.length} 个，重入队 ${pending.length} 个`)
    }
  } catch (error) {
    console.error('压缩包导入任务恢复失败:', error?.message || error)
  }
}
