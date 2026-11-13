import { ImportTask } from '../models/ImportTask.js'
import { cloudEnabled } from './cloudApi.js'

let timer = null
const inFlight = new Set()

// 推进一轮云端入库任务（等待态增量直存 + 失败项补录复查）：
// - background=false（内置定时器）：串行 await 执行完再返回
// - background=true（HTTP 触发接口）：立即返回，执行转入后台，由 inFlight 去重防重复
export const runCloudImportWaitingOnce = async ({ background = false } = {}) => {
  if (!cloudEnabled()) return { cloudEnabled: false, waiting: 0, triggered: 0 }
  const [waitingTasks, recheckTasks] = await Promise.all([
    ImportTask.find({
      type: 'cloud',
      status: { $in: ['waiting_cloud', 'pending'] },
      $or: [
        { 'meta.cloudBatchId': { $exists: true } },
        { 'meta.cloudDone': true }
      ]
    }).select('_id').limit(15).lean(),
    ImportTask.find({
      type: 'cloud',
      status: 'failed',
      'meta.recheckOnTick': true,
      'meta.recheckUntil': { $gt: new Date() }
    }).select('_id').limit(5).lean()
  ])
  const tasks = [...waitingTasks, ...recheckTasks]
  let triggered = 0
  for (const t of tasks) {
    const key = String(t._id)
    if (inFlight.has(key)) continue
    inFlight.add(key)
    const run = (async () => {
      try {
        const { runCloudImportTask } = await import('../routes/parse.js')
        await runCloudImportTask(t._id)
      } catch ({ message }) {
        console.error('云端导入等待推进失败:', message)
      } finally {
        inFlight.delete(key)
      }
    })()
    triggered += 1
    if (!background) await run
  }
  return { cloudEnabled: true, waiting: waitingTasks.length, rechecking: recheckTasks.length, triggered }
}

// 手动触发单个任务（补录重试入口）：与轮询共享 inFlight，busy 时拒绝
export const runCloudTaskOnce = async (taskId) => {
  const key = String(taskId)
  if (inFlight.has(key)) return { ok: false, reason: 'busy' }
  inFlight.add(key)
  try {
    const { runCloudImportTask } = await import('../routes/parse.js')
    await runCloudImportTask(taskId)
  } finally {
    inFlight.delete(key)
  }
  return { ok: true }
}

export const startCloudImportScheduler = () => {
  if (timer) return
  const tickMs = Number(process.env.CLOUD_IMPORT_TICK_MS) || 60000
  timer = setInterval(() => {
    runCloudImportWaitingOnce().catch(({ message }) => console.error('云端导入等待检查失败:', message))
  }, tickMs)
  if (timer.unref) timer.unref()
}

export const stopCloudImportScheduler = () => {
  if (timer) clearInterval(timer)
  timer = null
}
