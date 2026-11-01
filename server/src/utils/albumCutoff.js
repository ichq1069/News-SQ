// 可见性以「计划日期 publishAt」优先，未设置时回退到上传时间 createdAt。
// 排期只影响可见日期，不改变图片自身的拍摄/上传信息。
const visibleAtOrUpload = (range) => ([
  { publishAt: null, createdAt: range },
  { publishAt: range }
])

export const buildAlbumCutoff = (session) => {
  if (!session) return {}
  if (session.dateMode === 'same_day_only') {
    if (!session.dayStart || !session.dayEnd) return {}
    const range = { $gte: new Date(session.dayStart), $lt: new Date(session.dayEnd) }
    return { $or: visibleAtOrUpload(range) }
  }
  if (session.cutoff) {
    const range = { $lt: new Date(session.cutoff) }
    return { $or: visibleAtOrUpload(range) }
  }
  return {}
}

export const cutoffLabel = (session) => {
  if (!session) return ''
  if (session.dateMode === 'same_day_only' && session.dayStart) {
    return `仅显示 ${formatShanghaiDay(session.dayStart)} 当天内容`
  }
  if (session.cutoff) return `当前可见：截至 ${formatShanghaiTime(session.cutoff)}`
  return ''
}

const DAY_MS = 24 * 60 * 60 * 1000
const shanghaiFormatter = (options) => new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', ...options })
const dayFormatter = shanghaiFormatter({ year: 'numeric', month: '2-digit', day: '2-digit' })
const keyFormatter = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
const timeFormatter = shanghaiFormatter({ year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })

export const formatShanghaiDay = (value) => dayFormatter.format(new Date(value))
export const formatShanghaiTime = (value) => timeFormatter.format(new Date(value)).replace(/\//g, '-')

// YYYY-MM-DD（北京时间口径）
export const shanghaiDayKey = (value) => keyFormatter.format(new Date(value))

// 北京时间自然日 00:00 对应的 UTC 时间点
export const shanghaiDayStart = (value) => {
  const ms = new Date(value).getTime()
  const offsetMs = 8 * 60 * 60 * 1000
  return new Date(Math.floor((ms + offsetMs) / DAY_MS) * DAY_MS - offsetMs)
}

// 「会出现在相册的日期」比可见时间晚一天：今天之前上传的内容明天才展示。
// same_day_only / before_issue_keep 当天即可见，因此偏移为 0。
export const appearDayOffset = (dateMode) =>
  dateMode === 'before_today_keep' || dateMode === 'before_today_expire' ? 1 : 0

export const appearDayKey = (visibleAt, dateMode) => {
  const offset = appearDayOffset(dateMode)
  return shanghaiDayKey(new Date(shanghaiDayStart(visibleAt).getTime() + offset * DAY_MS))
}
