import AdmZip from 'adm-zip'
import path from 'path'
import fs from 'fs/promises'
import { ZipImportJob } from '../models/ZipImportJob.js'
import { User } from '../models/User.js'
import { Config } from '../models/Config.js'
import { UploadLog } from '../models/UploadLog.js'
import { VIDEO_EXTENSIONS } from '../utils/videoMeta.js'

// 每处理 BATCH_SIZE 条持久化一次进度
const BATCH_SIZE = 10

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
  job.markModified('counts')
  await job.save().catch(() => {})
  await cleanupJobFiles(job)
}

const runJob = async (token) => {
  const job = await ZipImportJob.findOne({ token })
  if (!job || job.status !== 'pending') return
  job.status = 'processing'
  job.updatedAt = new Date()
  await job.save()

  const extractDir = path.join('uploads', 'tmp', 'zip-import', token)
  try {
    const config = await Config.findOne()
    const { site, upload } = config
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
        return
      }
      if (data.length > maxSizeBytes) {
        job.counts.skippedTooLarge++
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
        if (image.dedup === 'phash') job.counts.phashHits++
        else if (image.dedup === 'md5') job.counts.md5Hits++
        else job.counts.imported++
      } catch (error) {
        job.counts.failed++
        pushError(job, baseName, error?.message || '导入失败')
      }
    }

    for (const entry of entries) {
      const ext = entryExt(entry.entryName)
      const baseName = safeEntryName(entry.entryName)
      if (!baseName) {
        // 路径穿越与绝对路径等不安全条目
        job.counts.skippedUnsafe++
      } else if (!allowedFormats.has(ext) || VIDEO_EXTENSIONS.has(ext)) {
        // 非图片（视频、文档、内嵌套压缩包等）跳过
        job.counts.skippedNonImage++
      } else if (entry.header?.size > maxSizeBytes) {
        job.counts.skippedTooLarge++
      } else if (extractedBytes + (entry.header?.size || 0) > maxTotalBytes) {
        await failJob(job, '压缩包解压后数据量超出上限，任务已中止')
        return
      } else if (dailyLimit) {
        // 每日上传限额逐条应用：耗尽即中止任务
        const startOfDay = new Date()
        startOfDay.setHours(0, 0, 0, 0)
        const used = await UploadLog.countDocuments({
          user: site.anonymousUpload ? null : (job.user || null),
          createdAt: { $gte: startOfDay }
        })
        if (used >= dailyLimit) {
          await failJob(job, '已达到每日上传限制，任务已中止')
          return
        }
        await importEntry(baseName, entry)
      } else {
        await importEntry(baseName, entry)
      }
      job.processed++

      processedSinceSave++
      if (processedSinceSave >= BATCH_SIZE) {
        processedSinceSave = 0
        job.updatedAt = new Date()
        job.markModified('counts')
        await job.save()
      }
    }

    job.status = 'done'
    job.updatedAt = new Date()
    job.markModified('counts')
    await job.save()
    await cleanupJobFiles(job)
  } catch (error) {
    await failJob(job, error?.message || '任务执行异常')
  }
}

// errors 明细上限 50 条
const pushError = (job, name, reason) => {
  if (job.errors.length < 50) job.errors.push({ name, reason })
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
