import path from 'path'
import fs from 'fs/promises'
import { Image } from '../models/Image.js'
import { Config } from '../models/Config.js'
import { User } from '../models/User.js'
import { uploadToTelegram } from '../utils/oss.js'

const BATCH_LIMIT = Number(process.env.TELEGRAM_MIRROR_BATCH) || 50
const INTERVAL_MS = Number(process.env.TELEGRAM_MIRROR_INTERVAL_MS) || 180000
const SEND_GAP_MS = Number(process.env.TELEGRAM_MIRROR_SEND_GAP_MS) || 400
const MAX_429_WAIT_MS = Number(process.env.TELEGRAM_MIRROR_MAX_429_WAIT_MS) || 30000
const FAIL_COOLDOWN_MS = Number(process.env.TELEGRAM_MIRROR_FAIL_COOLDOWN_MS) || 6 * 60 * 60 * 1000
const MAX_MIRROR_FAILS = Number(process.env.TELEGRAM_MIRROR_MAX_FAILS) || 5

let timer = null
let running = false

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

const parseRetryAfterMs = (message) => {
  const matched = /retry after (\d+)/i.exec(String(message || ''))
  if (!matched) return 2000
  return Math.min((Number(matched[1]) || 2) * 1000 + 500, MAX_429_WAIT_MS)
}

const isRateLimited = (error) => {
  const message = String(error?.message || error || '')
  return error?.statusCode === 429 || /429|Too Many Requests|retry after/i.test(message)
}

// 补推一轮：取缺 Telegram 镜像的图片，逐张上传并写回
export const runTelegramMirrorOnce = async () => {
  if (running) return { ok: 0, fail: 0, skipped: 0 }
  running = true
  try {
    const config = await Config.findOne().lean()
    const storage = config?.storage
    const telecfg = storage?.telegram || {}
    if (!telecfg.botToken || !telecfg.chatId) {
      return { ok: 0, fail: 0, skipped: 0, reason: 'telegram_not_configured' }
    }

    const cooldownBefore = new Date(Date.now() - FAIL_COOLDOWN_MS)
    const images = await Image.find({
      $and: [
        {
          $or: [
            { telegramUrl: null },
            { telegramUrl: { $exists: false } },
            { telegramUrl: '' }
          ]
        },
        { type: { $ne: 'telegram' } },
        { broken: { $ne: true } },
        {
          $or: [
            { mirrorAttemptAt: null },
            { mirrorAttemptAt: { $exists: false } },
            { mirrorAttemptAt: { $lt: cooldownBefore } }
          ]
        }
      ]
    })
      .select('name filename url filePath type user mediaType telegramUrl mirrorAttemptAt mirrorFailCount')
      .limit(BATCH_LIMIT)
      .lean()

    if (!images.length) return { ok: 0, fail: 0, skipped: 0 }

    let ok = 0
    let fail = 0
    for (const doc of images) {
      try {
        let user = null
        if (doc.user) {
          user = await User.findById(doc.user).select('username _id').lean()
        }
        // 本地有文件用相对路径，否则用公网 URL（Telegram 侧拉取）
        let source = String(doc.url || '')
        if (doc.type !== 'cloud' && doc.filePath) {
          const abs = path.isAbsolute(doc.filePath)
            ? doc.filePath
            : path.join(process.cwd(), doc.filePath)
          try {
            await fs.access(abs)
            source = doc.filePath
          } catch {
            // 本地文件缺失，回退公网 URL
          }
        }
        if (!/^https?:\/\//i.test(source) && !path.isAbsolute(source) && !source.startsWith('uploads')) {
          fail += 1
          await Image.updateOne(
            { _id: doc._id },
            { $set: { mirrorAttemptAt: new Date(), mirrorFailCount: (doc.mirrorFailCount || 0) + 1 } }
          )
          continue
        }
        let result
        try {
          result = await uploadToTelegram(source, doc.filename, user, storage)
        } catch (uploadError) {
          if (isRateLimited(uploadError)) {
            const waitMs = parseRetryAfterMs(uploadError.message)
            console.warn(`Telegram 镜像补推限流，等待 ${waitMs}ms 后重试（${doc.filename}）`)
            await sleep(waitMs)
            result = await uploadToTelegram(source, doc.filename, user, storage)
          } else {
            throw uploadError
          }
        }
        await Image.updateOne(
          { _id: doc._id, $or: [{ telegramUrl: null }, { telegramUrl: { $exists: false } }, { telegramUrl: '' }] },
          { $set: { telegramUrl: result.url, telegramFileId: result.fileId, mirrorAttemptAt: new Date(), mirrorFailCount: 0 } }
        )
        ok += 1
        await sleep(SEND_GAP_MS)
      } catch (error) {
        fail += 1
        if (isRateLimited(error)) {
          const waitMs = parseRetryAfterMs(error.message)
          console.warn(`Telegram 镜像补推限流终止本轮，等待 ${waitMs}ms（${doc.filename}）:`, error.message)
          await sleep(waitMs)
          break
        }
        console.warn(`Telegram 镜像补推失败（${doc.filename}）:`, error.message)
        const failCount = (doc.mirrorFailCount || 0) + 1
        const set = { mirrorAttemptAt: new Date(), mirrorFailCount: failCount }
        if (failCount >= MAX_MIRROR_FAILS) {
          set.broken = true
          set.brokenAt = new Date()
          set.brokenReason = 'telegram_mirror_failed'
        }
        await Image.updateOne({ _id: doc._id }, { $set: set })
      }
    }
    console.log(`Telegram 镜像补推: ok=${ok} fail=${fail} batch=${images.length}`)
    return { ok, fail, skipped: 0 }
  } finally {
    running = false
  }
}

export const startTelegramMirrorScheduler = () => {
  if (timer) return
  const tick = () => {
    runTelegramMirrorOnce().catch((error) => {
      console.error('Telegram 镜像补推检查失败:', error.message)
    })
  }
  // 启动后稍等再跑，避免与冷启动争抢
  setTimeout(tick, 15000).unref?.()
  timer = setInterval(tick, INTERVAL_MS)
  if (timer.unref) timer.unref()
  console.log(`Telegram 镜像补推已启动：每 ${INTERVAL_MS / 1000}s 一轮，每轮最多 ${BATCH_LIMIT} 张`)
}

export const stopTelegramMirrorScheduler = () => {
  if (timer) clearInterval(timer)
  timer = null
}
