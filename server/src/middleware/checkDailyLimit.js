import { UploadLog } from '../models/UploadLog.js'
import { Config } from '../models/Config.js'
import { startOfShanghaiDay } from '../utils/shanghaiTime.js'

// 预检查 + 挂载复核上下文；写入 UploadLog 后调用 enforceDailyUploadAfterLog 关闭并发窗口
export const checkDailyLimit = async (req, res, next) => {
  try {
    const { upload, site } = await Config.findOne()
    if (!site.anonymousUpload && !req.user) {
      return res.status(403).json({ error: '未开启匿名上传' })
    }
    if (!upload.dailyLimit) return next()
    const today = startOfShanghaiDay()
    const count = await UploadLog.countDocuments({
      user: site.anonymousUpload ? null : req.user._id,
      createdAt: { $gte: today }
    })
    if (count >= upload.dailyLimit) {
      return res.status(403).json({ error: '已达到每日上传限制' })
    }
    req.dailyUploadGuard = {
      limit: upload.dailyLimit,
      today,
      userKey: site.anonymousUpload ? null : req.user._id
    }
    next()
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
}

// 入库后复核；超额时删除刚写入的 UploadLog 并返回 false，由调用方回滚图片
export const enforceDailyUploadAfterLog = async (log, guard) => {
  if (!guard?.limit) return { ok: true }
  const count = await UploadLog.countDocuments({
    user: guard.userKey,
    createdAt: { $gte: guard.today }
  })
  if (count > guard.limit) {
    await UploadLog.deleteOne({ _id: log._id })
    return { ok: false, error: '已达到每日上传限制' }
  }
  return { ok: true }
}
