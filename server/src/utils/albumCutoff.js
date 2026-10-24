export const buildAlbumCutoff = (session) => {
  if (!session) return {}
  if (session.dateMode === 'same_day_only') {
    if (!session.dayStart || !session.dayEnd) return {}
    return { createdAt: { $gte: new Date(session.dayStart), $lt: new Date(session.dayEnd) } }
  }
  if (session.cutoff) return { createdAt: { $lt: new Date(session.cutoff) } }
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

const shanghaiFormatter = (options) => new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', ...options })
const dayFormatter = shanghaiFormatter({ year: 'numeric', month: '2-digit', day: '2-digit' })
const timeFormatter = shanghaiFormatter({ year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })

export const formatShanghaiDay = (value) => dayFormatter.format(new Date(value))
export const formatShanghaiTime = (value) => timeFormatter.format(new Date(value)).replace(/\//g, '-')
