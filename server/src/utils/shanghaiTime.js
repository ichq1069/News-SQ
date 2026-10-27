// 北京时间（Asia/Shanghai）计算工具。
// 说明：不依赖任何第三方时区库，统一用 Intl 求出当地时间，再反推 UTC 边界。
// 所有函数都不修改传入的 Date 对象。

export const SHANGHAI_TZ = 'Asia/Shanghai'

const DAY_MS = 24 * 60 * 60 * 1000

const pad2 = (value) => String(value).padStart(2, '0')

const partsFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: SHANGHAI_TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23'
})

const toDate = (value) => {
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

// 把任意时刻拆成北京时间的年月日时分秒
const zonedParts = (date) => {
  const parts = partsFormatter.formatToParts(date)
  const map = {}
  for (const part of parts) {
    if (part.type !== 'literal') map[part.type] = part.value
  }
  return {
    year: Number(map.year),
    month: Number(map.month),
    day: Number(map.day),
    hour: Number(map.hour),
    minute: Number(map.minute),
    second: Number(map.second)
  }
}

// 某一 UTC 时刻下，北京时间的时区偏移（毫秒）
const timeZoneOffsetMs = (utcMs) => {
  const parts = zonedParts(new Date(utcMs))
  const wallClockMs = Date.UTC(
    parts.year,
    parts.month - 1,
    parts.day,
    parts.hour,
    parts.minute,
    parts.second
  )
  return wallClockMs - Math.floor(utcMs / 1000) * 1000
}

// 北京时间墙上时间 -> 对应 UTC 时刻
const shanghaiWallToUtc = (year, month, day, hour = 0, minute = 0, second = 0) => {
  const wallClockMs = Date.UTC(year, month - 1, day, hour, minute, second)
  const guess = wallClockMs - timeZoneOffsetMs(wallClockMs)
  // 再校准一次，避免边界处偏移计算误差（上海无夏令时，通常一次即准）
  const refined = wallClockMs - timeZoneOffsetMs(guess)
  return new Date(refined !== guess ? refined : guess)
}

const formatDayKey = ({ year, month, day }) => `${year}-${pad2(month)}-${pad2(day)}`

const parseDayKey = (dayKey) => {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dayKey || '').trim())
  if (!match) throw new TypeError(`无效的日期键：${dayKey}`)
  return { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) }
}

// 北京时间的自然日键 YYYY-MM-DD
export const shanghaiDayKey = (date = new Date()) => {
  const value = toDate(date)
  if (!value) throw new TypeError('无效的时间值')
  return formatDayKey(zonedParts(value))
}

// 北京时间当日 00:00 对应的 UTC Date
export const startOfShanghaiDay = (date = new Date()) => {
  const value = toDate(date)
  if (!value) throw new TypeError('无效的时间值')
  const parts = zonedParts(value)
  return shanghaiWallToUtc(parts.year, parts.month, parts.day, 0, 0, 0)
}

// 北京时间本周（周一）00:00 对应的 UTC Date
export const startOfShanghaiWeek = (date = new Date()) => {
  const value = toDate(date)
  if (!value) throw new TypeError('无效的时间值')
  const parts = zonedParts(value)
  const civilMs = Date.UTC(parts.year, parts.month - 1, parts.day)
  const weekday = new Date(civilMs).getUTCDay() // 0=周日, 1=周一
  const daysSinceMonday = (weekday + 6) % 7
  const monday = new Date(civilMs - daysSinceMonday * DAY_MS)
  return shanghaiWallToUtc(
    monday.getUTCFullYear(),
    monday.getUTCMonth() + 1,
    monday.getUTCDate(),
    0,
    0,
    0
  )
}

// 北京时间当月 1 日 00:00 对应的 UTC Date
export const startOfShanghaiMonth = (date = new Date()) => {
  const value = toDate(date)
  if (!value) throw new TypeError('无效的时间值')
  const parts = zonedParts(value)
  return shanghaiWallToUtc(parts.year, parts.month, 1, 0, 0, 0)
}

// 在日期键上加减自然日
export const addShanghaiDays = (dayKey, amount = 0) => {
  const { year, month, day } = parseDayKey(dayKey)
  const base = new Date(Date.UTC(year, month - 1, day))
  const shifted = new Date(base.getTime() + Number(amount) * DAY_MS)
  return formatDayKey({
    year: shifted.getUTCFullYear(),
    month: shifted.getUTCMonth() + 1,
    day: shifted.getUTCDate()
  })
}

// 生成 [start, end) 区间与完整零填充日轴；end 默认为当前时刻
export const shanghaiDayRange = (days, end = new Date()) => {
  const count = Number(days)
  if (!Number.isInteger(count) || count <= 0) {
    throw new RangeError('days 必须是正整数')
  }
  const endDate = toDate(end)
  if (!endDate) throw new TypeError('无效的时间值')

  const endKey = shanghaiDayKey(endDate)
  const keys = []
  for (let i = count - 1; i >= 0; i -= 1) {
    keys.push(addShanghaiDays(endKey, -i))
  }
  const { year, month, day } = parseDayKey(keys[0])
  const start = shanghaiWallToUtc(year, month, day, 0, 0, 0)
  return { start, end: endDate, days: count, keys }
}

// 展示用格式化，默认按北京时间渲染
const formatterCache = new Map()

const getFormatter = (options) => {
  const key = JSON.stringify(options)
  let formatter = formatterCache.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('zh-CN', {
      timeZone: SHANGHAI_TZ,
      hour12: false,
      ...options
    })
    formatterCache.set(key, formatter)
  }
  return formatter
}

export const formatShanghai = (date, options = {}) => {
  const value = toDate(date)
  if (!value) return ''
  return getFormatter(options).format(value)
}
