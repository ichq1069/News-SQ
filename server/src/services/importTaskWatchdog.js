import { ImportTask } from '../models/ImportTask.js'

// 任务超过该时长没有写入任何进度，视为卡死；正常单条媒体下载最长为 3 次 x 10 分钟。
const STALE_MS = Number(process.env.IMPORT_TASK_STALE_MS) || 20 * 60 * 1000
const MAX_AUTO_RETRIES = Number(process.env.IMPORT_TASK_MAX_AUTO_RETRIES) || 2
let timer = null
const recovering = new Set()

const resetPendingEntries = (task) => {
  for (const entry of task.results) {
    if (['pending', 'parsing', 'parsed', 'storing'].includes(entry.status)) {
      entry.status = 'pending'
      entry.error = ''
      entry.imageId = null
    }
  }
  const succeeded = task.results.filter((r) => r.status === 'success').length
  const skipped = task.results.filter((r) => r.status === 'skipped').length
  const failed = task.results.filter((r) => r.status === 'failed').length
  task.progress = {
    total: task.results.length,
    processed: succeeded + skipped + failed,
    succeeded,
    failed
  }
}

const recoverOne = async (task) => {
  const key = String(task._id)
  if (recovering.has(key)) return false
  recovering.add(key)
  try {
    const meta = task.meta || {}
    const retries = Number(meta.watchdogRetries) || 0
    if (retries >= MAX_AUTO_RETRIES) {
      task.status = 'failed'
      task.meta = {
        ...meta,
        error: `任务长时间无进展，自动重试 ${retries} 次后仍未恢复，可手动重试失败项`
      }
      await task.save()
      console.warn(`导入任务 ${key} 自动重试次数用尽，已标记失败`)
      return true
    }

    resetPendingEntries(task)
    task.meta = {
      ...meta,
      watchdogRetries: retries + 1,
      watchdogLastAt: new Date()
    }

    if (task.type === 'cloud' && meta.cloudBatchId && !meta.cloudDone) {
      // 云端仍在下载：交回定时轮询继续推进，不重复提交云端任务
      task.status = 'waiting_cloud'
      await task.save()
      console.warn(`云端导入任务 ${key} 无进展，已重新进入等待队列`)
      return true
    }

    task.status = 'pending'
    await task.save()

    if (task.type === 'web') {
      const { runWebImportTask } = await import('../routes/parse.js')
      runWebImportTask(task._id).catch(({ message }) => console.error('看门狗续跑网页导入失败:', message))
    } else if (task.type === 'cloud') {
      const { runCloudImportTask } = await import('../routes/parse.js')
      runCloudImportTask(task._id).catch(({ message }) => console.error('看门狗续跑云端导入失败:', message))
    } else if (task.type === 'link') {
      const { runImportTask } = await import('../routes/admin.js')
      runImportTask(task._id).catch(({ message }) => console.error('看门狗续跑链接导入失败:', message))
    }
    console.warn(`导入任务 ${key} 无进展，已自动重新执行（${retries + 1}/${MAX_AUTO_RETRIES}）`)
    return true
  } finally {
    recovering.delete(key)
  }
}

export const recoverStaleImportTasksOnce = async ({ staleMs = STALE_MS } = {}) => {
  const cutoff = new Date(Date.now() - staleMs)
  const tasks = await ImportTask.find({
    type: { $in: ['web', 'cloud', 'link'] },
    status: { $in: ['pending', 'running'] },
    deletedAt: null,
    updatedAt: { $lt: cutoff }
  }).limit(10)

  let recovered = 0
  for (const task of tasks) {
    try {
      if (await recoverOne(task)) recovered += 1
    } catch ({ message }) {
      console.error('导入任务看门狗处理失败:', message)
    }
  }
  return recovered
}

export const startImportTaskWatchdog = () => {
  if (timer) return
  const tickMs = Number(process.env.IMPORT_TASK_WATCHDOG_TICK_MS) || 60000
  // 启动时先恢复上一个进程遗留的 running/pending 任务，避免重启后永久停在待执行
  recoverStaleImportTasksOnce({ staleMs: 60000 }).catch(({ message }) => console.error('导入任务启动恢复失败:', message))
  timer = setInterval(() => {
    recoverStaleImportTasksOnce().catch(({ message }) => console.error('导入任务看门狗检查失败:', message))
  }, tickMs)
  if (timer.unref) timer.unref()
}

export const stopImportTaskWatchdog = () => {
  if (timer) clearInterval(timer)
  timer = null
}
