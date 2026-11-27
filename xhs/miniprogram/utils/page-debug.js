// 开发调试：记录启动与当前页参数，便于扫码/跳转排障
function safeStringify(value) {
  if (value === undefined || value === null) return ''
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value)
  } catch (e) {
    return String(value)
  }
}

function snapshotLaunch(options) {
  const opts = options || {}
  const query = opts.query || {}
  return {
    scene: String(opts.scene || query.scene || ''),
    path: String(opts.path || ''),
    query: safeStringify(query),
    referrerInfo: safeStringify(opts.referrerInfo || ''),
    ts: Date.now()
  }
}

function snapshotCurrentPage() {
  try {
    const pages = getCurrentPages() || []
    const page = pages[pages.length - 1]
    if (!page) return null
    return {
      route: String(page.route || ''),
      options: safeStringify(page.options || {}),
      stack: pages.map((item) => String(item.route || '')).join(' > '),
      ts: Date.now()
    }
  } catch (e) {
    return null
  }
}

function formatDebugLines(app) {
  const g = (app && app.globalData) || {}
  const launch = g.launchDebug || {}
  const current = snapshotCurrentPage()
  const lines = []
  lines.push(`版本 ${g.appVersion || ''}`.trim())
  if (launch.path || launch.scene || launch.query) {
    lines.push(`启动 path=${launch.path || '-'}`)
    if (launch.scene) lines.push(`启动 scene=${launch.scene}`)
    if (launch.query) lines.push(`启动 query=${launch.query}`)
  }
  if (g.entryScene) lines.push(`entryScene=${g.entryScene}`)
  if (current) {
    lines.push(`当前页=${current.route || '-'}`)
    if (current.options) lines.push(`当前参数=${current.options}`)
    if (current.stack) lines.push(`页面栈=${current.stack}`)
  }
  return lines
}

function logDebug(app) {
  const lines = formatDebugLines(app)
  try {
    console.log('[page-debug]', lines.join(' | '))
  } catch (e) {
    // noop
  }
  return lines
}

module.exports = {
  snapshotLaunch,
  snapshotCurrentPage,
  formatDebugLines,
  logDebug,
  safeStringify
}
