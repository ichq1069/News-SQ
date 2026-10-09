import { LinkSchedule } from '../models/LinkSchedule.js'
import { ImportTask } from '../models/ImportTask.js'

let timer = null

// 执行一轮到期的定时收集：到点即建收集任务，上次任务未结束则跳过本轮
export const runLinkSchedulesOnce = async () => {
  const schedules = await LinkSchedule.find({ enabled: true }).lean()
  if (!schedules.length) return 0
  const now = Date.now()
  let started = 0
  for (const s of schedules) {
    const dueAt = s.lastRunAt ? new Date(s.lastRunAt).getTime() + s.intervalMinutes * 60000 : 0
    if (s.lastRunAt && now < dueAt) continue
    if (s.lastTaskId) {
      const t = await ImportTask.findById(s.lastTaskId).select('status').lean()
      if (t && ['pending', 'running'].includes(t.status)) continue
    }
    try {
      const { startCollectTask } = await import('../routes/parse.js')
      const host = new URL(s.url).host
      const { taskId } = await startCollectTask({
        listUrl: s.url,
        pageFrom: s.pageFrom,
        pageTo: s.pageTo,
        pageUrlPattern: s.pageUrlPattern || '',
        selector: s.selector || '',
        earlyStop: s.earlyStop !== false,
        createdBy: s.createdBy,
        name: `定时收集：${host}`,
        meta: { scheduleId: String(s._id) }
      })
      await LinkSchedule.updateOne({ _id: s._id }, { $set: { lastRunAt: new Date(), lastTaskId: taskId } })
      started += 1
    } catch ({ message }) {
      console.error('定时收集启动失败:', message)
    }
  }
  return started
}

export const startLinkScheduler = () => {
  if (timer) return
  const tickMs = Number(process.env.LINK_SCHEDULER_TICK_MS) || 60000
  timer = setInterval(() => {
    runLinkSchedulesOnce().catch(({ message }) => console.error('定时收集检查失败:', message))
  }, tickMs)
  if (timer.unref) timer.unref()
}

export const stopLinkScheduler = () => {
  if (timer) clearInterval(timer)
  timer = null
}
