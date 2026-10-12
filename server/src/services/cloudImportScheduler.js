import { ImportTask } from '../models/ImportTask.js'
import { cloudEnabled } from './cloudApi.js'

let timer = null
const inFlight = new Set()

// 执行一轮等待云端的入库任务：有服务端密钥时自动检查云端批次并推进
export const runCloudImportWaitingOnce = async () => {
  if (!cloudEnabled()) return 0
  const tasks = await ImportTask.find({
    type: 'cloud',
    status: 'waiting_cloud',
    'meta.cloudBatchId': { $exists: true }
  }).select('_id').limit(20).lean()
  let started = 0
  for (const t of tasks) {
    const key = String(t._id)
    if (inFlight.has(key)) continue
    inFlight.add(key)
    try {
      const { runCloudImportTask } = await import('../routes/parse.js')
      await runCloudImportTask(t._id).catch(({ message }) => console.error('云端导入等待推进失败:', message))
      started += 1
    } finally {
      inFlight.delete(key)
    }
  }
  return started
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
