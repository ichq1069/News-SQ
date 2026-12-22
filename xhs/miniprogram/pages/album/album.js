const { request, reportTask, fetchAlbumNotices, mediaSize } = require('../../utils/api')
const { apiBase } = require('../../config')
const secureCapture = require('../../utils/secure-capture')
const prefetch = require('../../utils/prefetch')
const theme = require('../../utils/theme')
const { recordHistory, isFavorite, toggleFavorite } = require('../../utils/library')
const { parseScene } = require('../../utils/scene')
const feedback = require('../../utils/feedback')
const pageDebug = require('../../utils/page-debug')
const { applyShareMenu } = require('../../utils/share')

const PAGE_SIZE = 30
const NOTE_PAGE_SIZE = 20

// 列表缩略图默认按 listWidth(480) 生成，铺满全屏会发虚；预览单独要一张更宽的同源小图
const PREVIEW_THUMB_WIDTH = 1080

// 把 /api/notes/assets/thumb 的 w 参数提升到预览宽度；非该接口则原样返回
const upgradeThumbWidth = (url, width) => {
  const raw = String(url || '').trim()
  if (!raw || raw.indexOf('/api/notes/assets/thumb') < 0) return raw
  const cleaned = raw.replace(/([?&])w=\d+(&|$)/g, (match, p1, p2) => (p2 ? p1 : ''))
  const sep = cleaned.indexOf('?') >= 0 ? '&' : '?'
  return `${cleaned}${sep}w=${width}`
}

// 预览优先用缩略图，避免一进来就拉几 MB 的大图导致长时间转圈；
// 但用更高宽度的缩略图，避免小图铺满全屏发糊
const previewSrc = (item) => {
  if (!item) return ''
  const preview = String(item.preview_thumb || '').trim()
  if (preview) return preview
  const thumb = String(item.thumb || '').trim()
  if (thumb) return upgradeThumbWidth(thumb, PREVIEW_THUMB_WIDTH)
  return String(item.url || '').trim()
}

// B2 直链不在小程序 downloadFile 合法域名内，统一改走 API 媒体代理域名
const B2_MEDIA_HOSTS = ['b2.gcore.dhso.top', 'b2img.dhso.top', 'xhs-b2.wo58.cn', 'b2.wo58.cn']
const apiMediaUrl = (url) => {
  const raw = String(url || '').trim()
  if (!raw || !/^https?:\/\//i.test(raw)) return raw
  const host = String((raw.match(/^https?:\/\/([^/?#:]+)/i) || [])[1] || '').toLowerCase()
  if (!host || B2_MEDIA_HOSTS.indexOf(host) < 0) return raw
  if (!apiBase) return raw
  return `${apiBase}/api/media/proxy?url=${encodeURIComponent(raw)}`
}

// 预览本地缓存：远程预览地址 -> 本地临时文件路径，滑动时直接读本地秒开
const PREVIEW_LOCAL_MAX = 40
const previewLocalCache = {}
const previewLocalKeys = []
const previewLocalPending = {}

function previewLocalGet(src) {
  return src ? previewLocalCache[src] || '' : ''
}

function previewLocalPut(src, path) {
  if (!src || !path) return
  if (!previewLocalCache[src]) {
    previewLocalKeys.push(src)
    if (previewLocalKeys.length > PREVIEW_LOCAL_MAX) {
      const evict = previewLocalKeys.shift()
      delete previewLocalCache[evict]
    }
  }
  previewLocalCache[src] = path
}

// 把远程预览图下载成微信本地临时文件并缓存；已缓存/下载中则复用
function prefetchPreviewLocal(src) {
  const url = String(src || '')
  if (!url) return Promise.resolve('')
  if (previewLocalCache[url]) return Promise.resolve(previewLocalCache[url])
  if (previewLocalPending[url]) return previewLocalPending[url]
  if (!/^https?:\/\//i.test(url) || !wx.getImageInfo) return Promise.resolve('')
  previewLocalPending[url] = new Promise((resolve) => {
    wx.getImageInfo({
      src: url,
      success: (info) => {
        const path = (info && info.path) || ''
        if (path) previewLocalPut(url, path)
        resolve(path)
      },
      fail: () => resolve('')
    })
  }).then((path) => {
    delete previewLocalPending[url]
    return path
  })
  return previewLocalPending[url]
}

// 预览链路排障日志，微信开发者工具/vConsole 里按 [album-preview] 过滤
const pvLog = (...args) => {
  try {
    console.log('[album-preview]', ...args)
  } catch (e) {
    // noop
  }
}


const LIST_KEY = { photos: 'images', videos: 'videos', notes: 'notes' }

const pad2 = (value) => (value < 10 ? `0${value}` : String(value))

// 手记按自然日分组，日期以后台上传时间戳为基准，统一换算到北京时间（UTC+8）展示
const BASE_OFFSET = 8 * 3600 * 1000
// 带时区的时间戳按绝对时刻解析；不带时区的按北京时间理解，避免夏令时/设备时区造成偏移
const parseStamp = (stamp) => {
  if (stamp === null || stamp === undefined || stamp === '') return null
  if (typeof stamp === 'number') {
    const fromNumber = new Date(stamp)
    return Number.isNaN(fromNumber.getTime()) ? null : fromNumber
  }
  const text = String(stamp).trim()
  if (!text) return null
  if (/(?:z|[+-]\d{2}:?\d{2})$/i.test(text)) {
    const direct = new Date(text)
    return Number.isNaN(direct.getTime()) ? null : direct
  }
  const naive = new Date(`${text.replace(' ', 'T')}+08:00`)
  return Number.isNaN(naive.getTime()) ? null : naive
}

// 统一用 UTC 取值读取「北京时间」分量，不受设备时区影响
const beijingParts = (stamp) => {
  const date = parseStamp(stamp)
  if (!date) return null
  const beijing = new Date(date.getTime() + BASE_OFFSET)
  return {
    year: beijing.getUTCFullYear(),
    month: beijing.getUTCMonth() + 1,
    day: beijing.getUTCDate(),
    hours: beijing.getUTCHours(),
    minutes: beijing.getUTCMinutes()
  }
}

const dayKey = (stamp) => {
  const parts = beijingParts(stamp)
  if (!parts) {
    return stamp ? (String(stamp).slice(0, 10) || '未知日期') : '未知日期'
  }
  return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)}`
}

const todayKey = () => {
  const parts = beijingParts(Date.now())
  return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)}`
}

// 日期分组标题：今天 / 昨天 / M月D日（跨年补年份），同一天只用一个标签
const groupLabelOf = (key) => {
  if (!key || key === '未知日期') return '未知日期'
  const parts = String(key).split('-')
  if (parts.length !== 3) return key
  const monthDay = `${Number(parts[1])}月${Number(parts[2])}日`
  const today = todayKey()
  if (key === today) return `今天 ${monthDay}`
  const yesterday = (() => {
    const now = new Date(parseStamp(Date.now()).getTime() + BASE_OFFSET - 24 * 3600 * 1000)
    return `${now.getUTCFullYear()}-${pad2(now.getUTCMonth() + 1)}-${pad2(now.getUTCDate())}`
  })()
  if (key === yesterday) return `昨天 ${monthDay}`
  const sameYear = String(beijingParts(Date.now()).year) === parts[0]
  return sameYear ? monthDay : `${parts[0]}年${monthDay}`
}

const dayLabel = (stamp) => {
  const key = dayKey(stamp)
  if (key === '未知日期') return key
  const today = todayKey()
  const parts = key.split('-')
  if (key === today) return `今天 ${Number(parts[1])}月${Number(parts[2])}日`
  return groupLabelOf(key)
}

// 共享事件时间：当天只显示 HH:mm，跨天显示 M月D日 HH:mm（北京时间）
const eventTime = (stamp) => {
  const parts = beijingParts(stamp)
  if (!parts) return ''
  const now = beijingParts(Date.now())
  const hhmm = `${pad2(parts.hours)}:${pad2(parts.minutes)}`
  const sameDay = parts.year === now.year && parts.month === now.month && parts.day === now.day
  return sameDay ? hhmm : `${parts.month}月${parts.day}日 ${hhmm}`
}

// 详情面板时间：按北京时间展示到分钟
const stampText = (stamp) => {
  const parts = beijingParts(stamp)
  if (!parts) return ''
  return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)} ${pad2(parts.hours)}:${pad2(parts.minutes)}`
}

const WEEK_TITLES = ['日', '一', '二', '三', '四', '五', '六']

// 日历单元格数量文案：超过千张时缩写，避免单元格溢出
const countText = (count) => {
  const value = Number(count) || 0
  if (!value) return ''
  return value >= 1000 ? `${(value / 1000).toFixed(1)}k` : String(value)
}

// 生成某个月的日历网格（周日起始），空格用于对齐当月 1 号
const buildCalendarCells = (monthKey, countMap, selectedDay) => {
  const parts = String(monthKey || '').split('-')
  const year = Number(parts[0])
  const month = Number(parts[1])
  if (!year || !month) return []
  const lead = new Date(Date.UTC(year, month - 1, 1)).getUTCDay()
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const counts = countMap || {}
  const cells = []
  for (let i = 0; i < lead; i += 1) {
    cells.push({ key: `lead-${i}`, day: '', label: '', count: 0, countText: '' })
  }
  for (let d = 1; d <= daysInMonth; d += 1) {
    const key = `${year}-${pad2(month)}-${pad2(d)}`
    const count = Number(counts[key] || 0)
    cells.push({
      key,
      day: key,
      label: String(d),
      count,
      countText: countText(count),
      on: key === selectedDay
    })
  }
  return cells
}

const monthLabelOf = (monthKey) => {
  const parts = String(monthKey || '').split('-')
  return `${parts[0]}年${Number(parts[1])}月`
}

const shiftMonthKey = (monthKey, delta) => {
  const parts = String(monthKey || '').split('-')
  const date = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1 + delta, 1))
  return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}`
}

// 当前北京时间的月份键，用于限制日历不能翻到未来
const currentMonthKey = () => {
  const now = new Date(Date.now() + 8 * 3600 * 1000)
  return `${now.getUTCFullYear()}-${pad2(now.getUTCMonth() + 1)}`
}

const dayKeyOfToday = () => {
  const now = new Date(Date.now() + 8 * 3600 * 1000)
  return `${now.getUTCFullYear()}-${pad2(now.getUTCMonth() + 1)}-${pad2(now.getUTCDate())}`
}

const WEEK_LABELS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

const lockClock = () => {
  const now = beijingParts(Date.now())
  const weekday = new Date(Date.UTC(now.year, now.month - 1, now.day)).getUTCDay()
  return {
    time: `${pad2(now.hours)}:${pad2(now.minutes)}`,
    date: `${now.month}月${now.day}日 ${WEEK_LABELS[weekday]}`
  }
}

const MODE_OPTIONS = [
  { value: 'waterfall', label: '瀑布流' },
  { value: 'grid', label: '宫格' },
  { value: 'large', label: '大图' },
  { value: 'date', label: '日期' }
]

const SORT_OPTIONS = [
  { key: 'created-desc', field: 'createdAt', dir: 'desc', label: '按上传时间倒序' },
  { key: 'created-asc', field: 'createdAt', dir: 'asc', label: '按上传时间正序' }
]

// 相册内可删除的图片 ID：STB Mongo ObjectId 或小程序直传 R2 记录
const isDeletableImageId = (id) => /^[0-9a-fA-F]{24}$/.test(id) || /^r2-[0-9a-fA-F]+$/i.test(id)

const formatBytes = (value) => {
  const n = Number(value) || 0
  if (n <= 0) return ''
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

// 用 getImageInfo 拉取到本地临时文件后读文件大小，作为原始/缩略图体积对比
const probeImageBytes = (url, retries = 1) =>
  new Promise((resolve) => {
    if (!url || !wx.getImageInfo) {
      resolve(0)
      return
    }
    const startedAt = Date.now()
    wx.getImageInfo({
      src: url,
      success: (info) => {
        const path = info && info.path
        if (!path || !wx.getFileSystemManager) {
          pvLog('probe no-path', url.slice(0, 120))
          resolve(0)
          return
        }
        wx.getFileSystemManager().getFileInfo({
          filePath: path,
          success: (res) => {
            const size = Number(res && res.size) || 0
            pvLog('probe ok', size, `${Date.now() - startedAt}ms`, url.slice(0, 120))
            resolve(size)
          },
          fail: (err) => {
            if (retries > 0) {
              pvLog('probe fileinfo fail, retry', (err && err.errMsg) || '', url.slice(0, 120))
              setTimeout(() => resolve(probeImageBytes(url, retries - 1)), 800)
              return
            }
            pvLog('probe fileinfo fail', (err && err.errMsg) || '', url.slice(0, 120))
            resolve(0)
          }
        })
      },
      fail: (err) => {
        if (retries > 0) {
          pvLog('probe getImageInfo fail, retry', (err && err.errMsg) || '', url.slice(0, 120))
          setTimeout(() => resolve(probeImageBytes(url, retries - 1)), 800)
          return
        }
        pvLog('probe getImageInfo fail', (err && err.errMsg) || '', `${Date.now() - startedAt}ms`, url.slice(0, 120))
        resolve(0)
      }
    })
  })

// 先问服务端要体积（HEAD，秒级），失败再退回整包下载探测，避免大图卡几十秒
const probeBytes = (url) => {
  const target = apiMediaUrl(url)
  return mediaSize(target).then((size) => {
    if (size > 0) {
      pvLog('probe api ok', size, String(target || '').slice(0, 120))
      return size
    }
    return probeImageBytes(target, 0)
  })
}

const durationLabel = (value) => {
  const total = Math.round(Number(value) || 0)
  if (!total) return ''
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const ss = pad2(seconds)
  return hours > 0 ? `${hours}:${pad2(minutes)}:${ss}` : `${minutes}:${ss}`
}

const ratioOf = (item) => {
  const width = Number(item.width) || 0
  const height = Number(item.height) || 0
  if (width > 0 && height > 0) return `${width} / ${height}`
  return '4 / 3'
}

// 瀑布流单列宽度（rpx）：750 - 左右内边距 24*2 - 列间距 8*2，再除以 3 列
const WATERFALL_COLUMN_WIDTH = 220

// 按原图宽高比算高度：保证长边完整显示（不裁切），只保留宽松的上下限防止极端图
const waterfallHeight = (item) => {
  const width = Number(item.width) || 0
  const height = Number(item.height) || 0
  if (!width || !height) return 0
  return Math.min(900, Math.max(120, Math.round((WATERFALL_COLUMN_WIDTH * height) / width)))
}

// 图片真实尺寸缓存：STB 记录缺 width/height 时用 wx.getImageInfo 补齐（LRU，上限 500）
const SIZE_CACHE_MAX = 500
const sizeCache = {}
const sizeCacheKeys = []

function sizeCacheGet(src) {
  const entry = sizeCache[src]
  if (!entry) return null
  const idx = sizeCacheKeys.indexOf(src)
  if (idx >= 0) {
    sizeCacheKeys.splice(idx, 1)
    sizeCacheKeys.push(src)
  }
  return entry
}

function sizeCachePut(src, entry) {
  if (!sizeCache[src]) {
    sizeCacheKeys.push(src)
    if (sizeCacheKeys.length > SIZE_CACHE_MAX) {
      const evict = sizeCacheKeys.shift()
      delete sizeCache[evict]
    }
  }
  sizeCache[src] = entry
}

const measureImage = (item) => {
  const src = item.thumb || item.url
  if (!src) return Promise.resolve(false)
  const cached = sizeCacheGet(src)
  if (cached) {
    item.width = cached.width
    item.height = cached.height
    item.ratio = ratioOf(item)
    item.wf_height = waterfallHeight(item)
    return Promise.resolve(true)
  }
  return new Promise((resolve) => {
    wx.getImageInfo({
      src,
      success: (info) => {
        const width = Number(info.width) || 0
        const height = Number(info.height) || 0
        if (!width || !height) {
          resolve(false)
          return
        }
        sizeCachePut(src, { width, height })
        item.width = width
        item.height = height
        item.ratio = ratioOf(item)
        item.wf_height = waterfallHeight(item)
        resolve(true)
      },
      fail: () => resolve(false)
    })
  })
}

// 并发 6 路补齐缺失尺寸，完成后回调一次，避免 resize 抖动
const measureMissing = (list, onDone) => {
  const missing = list.filter((item) => !item.wf_height)
  if (!missing.length) return
  let cursor = 0
  let changed = false
  const worker = () => {
    if (cursor >= missing.length) return Promise.resolve()
    const item = missing[cursor]
    cursor += 1
    return measureImage(item).then((ok) => {
      if (ok) changed = true
      return worker()
    })
  }
  const workers = []
  for (let i = 0; i < 6; i += 1) workers.push(worker())
  Promise.all(workers).then(() => {
    if (changed && onDone) onDone()
  })
}

// 只保留视图真正用到的字段：setData 要把数据序列化给渲染层，字段越少翻页越轻
const decorate = (item) => ({
  id: item.id || '',
  url: item.url || '',
  thumb: item.thumb || '',
  preview_thumb: item.preview_thumb || '',
  preview_hd: item.preview_hd || '',
  fallback_thumb: item.fallback_thumb || '',
  media_type: item.media_type || 'image',
  duration: Number(item.duration) || 0,
  width: Number(item.width) || 0,
  height: Number(item.height) || 0,
  original_url: item.original_url || '',
  captured_at: item.captured_at || '',
  created_at: item.created_at || '',
  filename: item.filename || '',
  duration_text: durationLabel(item.duration),
  ratio: ratioOf(item),
  wf_height: waterfallHeight(item),
  detail_fields: Array.isArray(item.detail_fields) ? item.detail_fields : []
})

// 依次放入当前最矮的一列，保持三列视觉平衡
const buildColumnState = (list) => {
  const columns = [[], [], []]
  const heights = [0, 0, 0]
  const lens = [0, 0, 0]
  list.forEach((item, filmIndex) => {
    let index = 0
    if (heights[1] < heights[index]) index = 1
    if (heights[2] < heights[index]) index = 2
    columns[index].push(Object.assign({}, item, { film_index: filmIndex }))
    lens[index] += 1
    heights[index] += (item.wf_height || 260) + 10
  })
  return { columns, heights, lens }
}

const buildColumns = (list) => buildColumnState(list).columns

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    bindingId: 0,
    albumName: '',
    albumNotices: [],
    tab: 'photos',
    mode: 'grid',
    sortField: 'createdAt',
    sortDir: 'desc',
    listRefreshing: false,
    filterOpen: false,
    modeOptions: MODE_OPTIONS,
    sortOptions: SORT_OPTIONS,
    filterDay: '',
    filterDayLabel: '',
    calendarOpen: false,
    calendarMonth: '',
    calendarLabel: '',
    calendarCells: [],
    calendarWeekTitles: WEEK_TITLES,
    calendarNextDisabled: true,
    calendarLoading: false,
    dayOptions: [],
    brokenOpen: false,
    brokenLoading: false,
    brokenItems: [],
    brokenTotal: 0,
    brokenBusy: false,
    brokenJobState: 'idle',
    brokenStatusText: '',
    cover: '',
    coverFallback: '',
    images: [],
    videos: [],
    activeList: [],
    viewGroups: [],
    columns: [[], [], []],
    notes: [],
    noteGroups: [],
    noteEvents: [],
    skeletonCells: [1, 2, 3, 4, 5, 6, 7, 8, 9],
    skeletonMore: [1, 2, 3],
    stats: { photos: 0, videos: 0, view_count: 0, mini_view_count: 0 },
    totals: { photos: 0, videos: 0, notes: 0 },
    loading: true,
    loadingMore: false,
    hasMore: false,
    error: '',
    locked: false,
    favorite: false,
    statusBarHeight: 20,
    filmOpen: false,
    themeClass: theme.initialClass(),
    filmIndex: 0,
    filmTotal: 0,
    validUntil: '',
    cutoffLabel: '',
    canManage: false,
    shareEnabled: false,
    manageMode: false,
    manageItems: [],
    selectedCount: 0,
    allSelected: false,
    previewOpen: false,
    previewUrl: '',
    previewList: [],
    previewIndex: 0,
    previewFailed: false,
    previewCellId: '',
    previewMockup: false,
    previewInfoOpen: false,
    previewInfo: [],
    previewDetail: [],
    previewSizes: { orig: 0, thumb: 0, origText: '', thumbText: '', loading: false },
    previewSizeText: '',
    detailEnabled: true,
    previewSaving: false,
    previewIsThumb: false,
    previewThumbFailed: false,
    candidateOpen: false,
    candidateList: [],
    candidateTitle: '',
    downloadBusy: false,
    downloadPercent: 0,
    downloadText: '',
    downloadImageId: '',
    previewClockTime: '',
    previewClockDate: '',
    noteEdit: { open: false, title: '', text: '', imageIds: [], saving: false }
  },

  onLoad(query) {
    const rawScene = String(query.scene || getApp().globalData.entryScene || '')
    const parsed = parseScene(rawScene)
    let bindingId = Number(query.bindingId || 0)
    if (!bindingId && parsed.bindingId) bindingId = parsed.bindingId
    const albumName = decodeURIComponent(query.name || '')
    const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
    this._page = { images: 0, videos: 0, notes: 0 }
    this._more = { images: true, videos: true, notes: true }
    this._collapsed = {}
    this._scene = parsed.scene || rawScene
    this._lt = String(query.lt || '')
    this._qid = Number(query.qid || 0) || 0
    this._browseReported = false
    this._brokenReported = {}
    this._triedThumbFallback = false
    this._bindingFallbackTried = false
    this._staleNoticeShown = false
    this._sizeCache = {}
    let previewHeadTop = (info.statusBarHeight || 20) + 44
    try {
      const rect = wx.getMenuButtonBoundingClientRect && wx.getMenuButtonBoundingClientRect()
      if (rect && rect.bottom) previewHeadTop = rect.bottom + 8
    } catch (err) {}
    const sceneDay = parsed.day || ''
    // scene 里的日期是渠道码的业务日，用于码的唯一性与归因；可见范围由相册 date_mode 决定。
    // 不能把它当成「只看当天」的初始筛选，否则公共分享按今天过滤会为空。
    this.setData({
      bindingId,
      albumName,
      statusBarHeight: info.statusBarHeight || 20,
      previewHeadTop,
      validUntil: decodeURIComponent(query.validUntil || ''),
      filterDay: '',
      filterDayLabel: ''
    })
    recordHistory({ bindingId, albumName })
    this.loadAlbumNotices(bindingId)
    this.setData({ favorite: isFavorite(bindingId) })
    if (sceneDay) {
      this.loadCalendar(sceneDay.slice(0, 7))
    }
    getApp()
      .whenReady()
      .then((result) => {
        this.setData({ canManage: !!(result && result.is_reviewer) })
      })
      .catch(() => {})
    if (String(query.broken || '') === '1') {
      this._openBrokenOnReady = true
    }
    const browserUrl = decodeURIComponent(query.browserUrl || '')
    this._onLoadQuery = query || {}
    pageDebug.logDebug(getApp())
    const ready = this.load('photos', true)
    if (browserUrl) {
      this._browserUrl = browserUrl
      ready.then(
        () => this.promptBrowser(),
        () => { this._browserUrl = '' }
      )
    }
  },

  // bindingId 为 0 或绑定失效时回落公共分享（或首个可见相册）
  resolveFallbackBinding() {
    return getApp()
      .whenReady()
      .then(() => request('/albums'))
      .then((data) => {
        const albums = (data && data.albums) || []
        if (!albums.length) return null
        return (
          albums.find((item) => item.album_name === '公共分享') ||
          albums.find((item) => item.direct) ||
          albums[0] ||
          null
        )
      })
      .catch(() => null)
  },

  applyFallbackBinding(album) {
    if (!album || !Number(album.id)) return false
    const bindingId = Number(album.id)
    const albumName = this.data.albumName || album.album_name || '公共分享'
    this.setData({ bindingId, albumName, error: '' })
    recordHistory({ bindingId, albumName })
    this.loadAlbumNotices(bindingId)
    this.setData({ favorite: isFavorite(bindingId) })
    return true
  },

  promptBrowser() {
    const url = this._browserUrl
    if (!url) return
    this._browserUrl = ''
    wx.showModal({
      title: '网页版已解锁',
      content: '本页可直接浏览相册；如需在手机浏览器打开，可复制网页链接。',
      confirmText: '复制链接',
      cancelText: '取消',
      success: (res) => {
        if (!res.confirm) return
        wx.setClipboardData({
          data: url,
          success: () => {
            wx.showToast({ title: '链接已复制', icon: 'success' })
          },
          fail: () => {
            wx.showToast({ title: '复制失败，请重试', icon: 'none' })
          }
        })
      }
    })
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    applyShareMenu(this.data.shareEnabled !== false)
    if (this.data.bindingId) {
      this.setData({ favorite: isFavorite(this.data.bindingId) })
    }
    this._albumStartedAt = Date.now()
    this.startAlbumSecondsTick()
    this.reportAlbumParticipate()
    secureCapture.enable()
    if (this.data.brokenOpen) this.syncBrokenJob()
  },

  onHide() {
    this.stopAlbumSecondsTick()
    this.flushAlbumSeconds()
    this._stopBrokenPolling()
    /* 截屏可能先触发 onHide，监听保持 App 级常驻，不在此卸载 */
  },

  onUnload() {
    /* secureCapture 由 App 级常驻，页面卸载不 disable */
  },

  // 当天首次进入相册即记参与进度，任务中心/相册列表页可立即看到进度
  reportAlbumParticipate() {
    if (this._participateReported || !this.data.bindingId) return
    const now = new Date()
    const utc = now.getTime() + now.getTimezoneOffset() * 60000
    const sh = new Date(utc + 8 * 3600000)
    const pad = (value) => (value < 10 ? `0${value}` : String(value))
    const today = `${sh.getFullYear()}-${pad(sh.getMonth() + 1)}-${pad(sh.getDate())}`
    let stored = ''
    try {
      stored = wx.getStorageSync('album_participate_date') || ''
    } catch (error) {
      stored = ''
    }
    if (stored === today) return
    this._participateReported = true
    reportTask('album_seconds', { participate: true })
      .then(() => {
        try {
          wx.setStorageSync('album_participate_date', today)
        } catch (error) { /* noop */ }
      })
      .catch(() => {
        this._participateReported = false
      })
  },

  // 停留中心跳上报：每满 15 秒上报一次增量，进度实时推进
  startAlbumSecondsTick() {
    this.stopAlbumSecondsTick()
    this._albumTick = setInterval(() => {
      if (!this._albumStartedAt || !this.data.bindingId) return
      const seconds = Math.floor((Date.now() - this._albumStartedAt) / 1000)
      if (seconds < 15) return
      this._albumStartedAt = Date.now()
      const value = Math.min(seconds, 3600)
      reportTask('album_seconds', { value }).catch(() => null)
      request('/album-stay', {
        method: 'POST',
        data: { binding_id: this.data.bindingId, seconds: value, channel: 'miniapp' }
      }).catch(() => null)
    }, 5000)
  },

  stopAlbumSecondsTick() {
    if (this._albumTick) {
      clearInterval(this._albumTick)
      this._albumTick = null
    }
  },

  flushAlbumSeconds() {
    if (!this._albumStartedAt || !this.data.bindingId) return
    const seconds = Math.floor((Date.now() - this._albumStartedAt) / 1000)
    this._albumStartedAt = Date.now()
    if (seconds < 5) return
    const value = Math.min(seconds, 3600)
    reportTask('album_seconds', { value }).catch(() => null)
    request('/album-stay', {
      method: 'POST',
      data: { binding_id: this.data.bindingId, seconds: value, channel: 'miniapp' }
    }).catch(() => null)
  },

  onPullDownRefresh() {
    this.load(this.data.tab, true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  onReady() {
    this.setupAutoLoad()
    if (this._openBrokenOnReady) {
      this._openBrokenOnReady = false
      setTimeout(() => this.openBroken(), 300)
    }
  },

  onUnload() {
    this.stopAlbumSecondsTick()
    this.flushAlbumSeconds()
    this._stopBrokenPolling()
    if (this._autoLoad) {
      try {
        this._autoLoad.disconnect()
      } catch (e) { /* noop */ }
      this._autoLoad = null
    }
  },

  onReachBottom() {
    this.loadMore()
  },

  // 列表底部哨兵进入视口即自动翻页，避免个别机型 onReachBottom 不触发时卡在首屏
  setupAutoLoad() {
    if (this._autoLoad || !wx.createIntersectionObserver) return
    this._autoLoad = wx.createIntersectionObserver(this, { thresholds: [0] })
    this._autoLoad
      .relativeToViewport({ bottom: 300 })
      .observe('.load-sentinel', (res) => {
        if (res && res.intersectionRatio > 0) this.loadMore()
      })
  },

  loadMore() {
    if (!this.data.hasMore || this.data.loadingMore || this.data.loading) return
    this.load(this.data.tab, false)
  },

  // 内容不足一屏时哨兵始终可见，主动补拉，直到铺满或没有更多
  checkSentinel() {
    if (!this.data.hasMore || this.data.loadingMore || this.data.loading) return
    const query = wx.createSelectorQuery()
    query.select('.load-sentinel').boundingClientRect()
    query.exec((res) => {
      const rect = res && res[0]
      if (!rect) return
      const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
      const height = (info && info.windowHeight) || 0
      if (rect.top <= height + 300) this.loadMore()
    })
  },

  // 按日分组：同一天只保留一个分组，避免混合来源（STB / 本地直传）产生重复的日期块
  buildGroups(list) {
    const field = this.data.sortField
    const groups = []
    const index = {}
    list.forEach((item, i) => {
      const raw = field === 'createdAt' ? item.created_at : (item.captured_at || item.created_at)
      const key = dayKey(raw)
      let group = index[key]
      if (!group) {
        group = { key, label: groupLabelOf(key), collapsed: !!(this._collapsed && this._collapsed[key]), items: [] }
        index[key] = group
        groups.push(group)
      }
      group.items.push(Object.assign({}, item, { index: i }))
    })
    return groups
  },

  // 折叠/展开某个日期分组
  toggleGroup(event) {
    const key = String(event.currentTarget.dataset.key || '')
    if (!key) return
    this._collapsed = this._collapsed || {}
    this._collapsed[key] = !this._collapsed[key]
    const groups = (this.data.viewGroups || []).map((group) => (
      group.key === key ? Object.assign({}, group, { collapsed: !!this._collapsed[key] }) : group
    ))
    this.setData({ viewGroups: groups })
  },

  refreshLayout() {
    const tab = this.data.tab
    const base = tab === 'notes' ? [] : (this.data[LIST_KEY[tab] || 'images'] || [])
    const patch = { activeList: base, viewGroups: this.buildGroups(base) }
    this._colState = null
    if (this.data.mode === 'waterfall') {
      const state = buildColumnState(base)
      this._colState = { heights: state.heights, lens: state.lens }
      patch.columns = state.columns
    }
    this.setData(patch)
  },

  setMode(event) {
    const mode = String(event.currentTarget.dataset.mode || '')
    if (!mode || mode === this.data.mode) return
    this.setData({ mode }, () => this.refreshLayout())
  },

  chooseMode(event) {
    const mode = String(event.currentTarget.dataset.mode || '')
    if (!mode) return
    this.setData({ mode, filterOpen: false }, () => this.refreshLayout())
  },

  openFilter() {
    this.setData({ filterOpen: true })
  },

  openCalendar() {
    this.setData({ calendarOpen: true })
    const month = this.data.filterDay
      ? this.data.filterDay.slice(0, 7)
      : (this.data.calendarMonth || currentMonthKey())
    this.loadCalendar(month)
  },

  closeCalendar() {
    this.setData({ calendarOpen: false })
  },

  backToTop() {
    wx.pageScrollTo({ scrollTop: 0, duration: 200 })
  },

  // 日历口径切换：显示日期（拍摄）/上传日期，仅切换列表与统计
  chooseCalendarField(event) {
    const field = String(event.currentTarget.dataset.field || '')
    if (!field || field === this.data.sortField) return
    this.setData({ sortField: field })
    this.loadCalendar(this.data.calendarMonth || currentMonthKey())
    this.reloadList(true)
  },

  chooseCalendarDir(event) {
    const dir = String(event.currentTarget.dataset.dir || '')
    if (!dir || dir === this.data.sortDir) return
    this.setData({ sortDir: dir })
    this.reloadList(true)
  },

  // areaOnly：仅图片区域刷新（保留页面头部与旧列表），用于切换排序等原地重载
  reloadList(areaOnly) {
    const tab = this.data.tab
    if (tab !== 'photos' && tab !== 'videos') return
    const key = LIST_KEY[tab]
    this._page[key] = 0
    this._more[key] = true
    this.load(tab, true, areaOnly ? { areaOnly: true } : undefined)
  },

  closeFilter() {
    this.setData({ filterOpen: false })
  },

  // 读取某个月的每日数量并生成日历网格
  loadCalendar(month) {
    const monthKey = month || currentMonthKey()
    const today = currentMonthKey()
    this.setData({
      calendarMonth: monthKey,
      calendarLabel: monthLabelOf(monthKey),
      calendarNextDisabled: monthKey >= today,
      calendarLoading: true
    })
    const calendarParams = { month: monthKey, sort_field: this.data.sortField }
    if (this._scene) calendarParams.scene = this._scene
    if (this._lt) calendarParams.lt = this._lt
    if (this._qid) calendarParams.qid = this._qid
    request(`/albums/${this.data.bindingId}/daily-counts`, {
      data: calendarParams
    })
      .then((data) => {
        if (this.data.calendarMonth !== monthKey) return
        const countMap = {}
        const days = (data && data.days) || []
        days.forEach((row) => {
          if (row && row.day) countMap[row.day] = Number(row.count) || 0
        })
        const options = days
          .filter((row) => row && row.day && row.count)
          .slice(0, 8)
          .map((row) => ({ day: row.day, label: dayLabel(`${row.day}T12:00:00+08:00`), count: row.count }))
        if (this.data.sortDir === 'asc') options.reverse()
        this.setData({
          calendarCells: buildCalendarCells(monthKey, countMap, this.data.filterDay),
          dayOptions: options,
          calendarLoading: false
        })
      })
      .catch(() => {
        if (this.data.calendarMonth === monthKey) {
          this.setData({
            calendarCells: buildCalendarCells(monthKey, {}, this.data.filterDay),
            dayOptions: [],
            calendarLoading: false
          })
        }
      })
  },

  shiftCalendarMonth(event) {
    const delta = Number(event.currentTarget.dataset.delta || 0)
    if (!delta) return
    const next = shiftMonthKey(this.data.calendarMonth || currentMonthKey(), delta)
    if (next > currentMonthKey()) return
    this.loadCalendar(next)
  },

  chooseDay(event) {
    const day = String(event.currentTarget.dataset.day || '')
    if (!day) return
    this.pickDay(day)
  },

  clearDayFilter() {
    this.pickDay('')
  },

  pickDay(day) {
    const label = day ? dayLabel(`${day}T12:00:00+08:00`) : ''
    if (day === this.data.filterDay) {
      this.setData({ calendarOpen: false })
      return
    }
    const cells = this.data.calendarCells.map((cell) => Object.assign({}, cell, { on: cell.day === day }))
    this.setData({
      filterDay: day,
      filterDayLabel: label,
      calendarCells: cells,
      calendarOpen: false,
      hasMore: true
    })
    this.reloadList()
  },

  chooseSort(event) {
    const key = String(event.currentTarget.dataset.key || '')
    const opt = SORT_OPTIONS.find((item) => item.key === key)
    if (!opt) return
    if (opt.field === this.data.sortField && opt.dir === this.data.sortDir) {
      this.setData({ filterOpen: false })
      return
    }
    this.setData({ sortField: opt.field, sortDir: opt.dir, filterOpen: false })
    const tab = this.data.tab
    if (tab === 'photos' || tab === 'videos') {
      this._more[LIST_KEY[tab]] = true
      this.load(tab, true, { areaOnly: true })
    }
  },

  switchTab(event) {
    const tab = String(event.currentTarget.dataset.tab || '')
    if (!LIST_KEY[tab] || tab === this.data.tab) return
    const key = LIST_KEY[tab] || 'images'
    const hasContent = (this.data[key] || []).length > 0
    const list = tab === 'notes' ? [] : (this.data[key] || [])
    const manageItems = this.data.manageMode
      ? list.map((item) => Object.assign({}, item, { selected: false }))
      : []
    const patch = {
      tab,
      error: '',
      listRefreshing: false,
      hasMore: !!this._more[key],
      filmOpen: false,
      activeList: list,
      viewGroups: this.buildGroups(list),
      manageItems,
      selectedCount: 0,
      allSelected: false
    }
    this._colState = null
    if (this.data.mode === 'waterfall') {
      const state = buildColumnState(list)
      this._colState = { heights: state.heights, lens: state.lens }
      patch.columns = state.columns
    }
    this.setData(patch)
    if (!hasContent) {
      this.load(tab, true)
    }
  },

  buildNoteEvents(list) {
    const EVENT_GAP = 60 * 1000
    const buckets = []
    let current = null
    list.forEach((item, index) => {
      const raw = item.created_at || item.captured_at
      const time = new Date(raw).getTime()
      const stamp = Number.isNaN(time) ? 0 : time
      if (!current || (current.lastTime && stamp && current.lastTime - stamp > EVENT_GAP)) {
        current = { headTime: stamp, lastTime: stamp, items: [] }
        buckets.push(current)
      } else if (stamp) {
        if (!current.headTime) current.headTime = stamp
        current.lastTime = stamp
      }
      current.items.push(Object.assign({}, item, { index }))
    })
    return buckets.map((bucket, i) => {
      const head = bucket.items[0]
      const videoCount = bucket.items.filter((x) => x.media_type === 'video').length
      const imageCount = bucket.items.length - videoCount
      const noteParts = bucket.items.map((x) => String(x.remarks || '').trim()).filter(Boolean)
      const moreIndex = bucket.items[6]
        ? bucket.items[6].index
        : bucket.items[bucket.items.length - 1].index
      return {
        key: `${i}-${head.id || head.url}`,
        timeText: eventTime(head.created_at || head.captured_at),
        imageCount,
        videoCount,
        items: bucket.items,
        thumbs: bucket.items.slice(0, 6),
        overflow: Math.max(0, bucket.items.length - 6),
        moreIndex,
        hasNote: noteParts.length > 0,
        noteText: noteParts.join('\n')
      }
    })
  },

  loadParams(tab, page) {
    const pageSize = tab === 'notes' ? NOTE_PAGE_SIZE : PAGE_SIZE
    const params = { page, page_size: pageSize }
    if (this._scene) params.scene = this._scene
    if (this._lt) params.lt = this._lt
    if (this._qid) params.qid = this._qid
    if (tab === 'videos') params.type = 'video'
    if (tab === 'photos') params.type = 'image'
    if (tab === 'notes') {
      params.type = 'all'
      params.sort = 'desc'
      params.sort_field = 'createdAt'
    } else {
      params.sort = this.data.sortDir
      params.sort_field = this.data.sortField
      if (this.data.filterDay) params.day = this.data.filterDay
    }
    return params
  },

  // 后台预取下一页，滚到底时直接命中缓存
  prefetchNextPage(tab) {
    const key = LIST_KEY[tab] || 'images'
    if (!this._more[key]) return
    const next = (this._page[key] || 0) + 1
    if (next < 2) return
    prefetch
      .prefetchAlbumPage(
        this.data.bindingId,
        this._scene,
        { lt: this._lt, qid: this._qid },
        this.loadParams(tab, next)
      )
      .catch(() => null)
  },

  load(tab, reset, options) {
    const areaOnly = !!(options && options.areaOnly) && !!reset
    const key = LIST_KEY[tab] || 'images'
    const page = reset ? 1 : (this._page[key] || 0) + 1
    const params = this.loadParams(tab, page)
    if (areaOnly) {
      this.setData({ listRefreshing: true, error: '' })
    } else {
      this.setData(reset ? { loading: true, error: '', locked: false } : { loadingMore: true, error: '', locked: false })
    }
    const path = `/albums/${this.data.bindingId}/images`
    const defaultSort = this.data.sortField === 'createdAt' && this.data.sortDir === 'desc'
    const extra = { lt: this._lt, qid: this._qid }
    // 刷新/切排序后已有分页缓存可能过期，先丢掉再按需重新预取
    if (reset) prefetch.clearAlbumPages()
    let prefetched = null
    if (tab === 'photos' && reset && defaultSort && !this.data.filterDay) {
      prefetched = prefetch.takeAlbumFirstPage(this.data.bindingId, this._scene, extra)
    } else if (!reset) {
      prefetched = prefetch.takeAlbumPage(this.data.bindingId, this._scene, extra, params)
    }
    const pending = prefetched || getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request(path, { data: params })
      })
    return pending
      .then((data) => {
        this.applyList(tab, reset, data)
        this.maybeReportBrowse()
        this.prefetchNextPage(tab)
      })
      .catch((error) => {
        const message = error.message || '相册加载失败'
        if (areaOnly) {
          // 区域刷新失败：保留旧列表，仅提示错误
          this.setData({ listRefreshing: false })
          wx.showToast({ title: message, icon: 'none' })
          return
        }
        const openMode = error.detail && error.detail.open_mode
        if (message.indexOf('解锁') >= 0 && openMode === 'browser') {
          // browser 模式未解锁：直接进解锁页（广告），避免先出锁态相册页
          this.redirectToUnlock()
          return
        }
        const bindingMissing =
          !this.data.bindingId ||
          message.indexOf('相册绑定不存在') >= 0 ||
          message.indexOf('已停用') >= 0
        if (bindingMissing && !this._bindingFallbackTried) {
          this._bindingFallbackTried = true
          return this.resolveFallbackBinding().then((album) => {
            if (this.applyFallbackBinding(album)) {
              return this.load(tab, reset, options)
            }
            this.setData({
              loading: false,
              loadingMore: false,
              error: message,
              locked: false
            })
            pageDebug.logDebug(getApp())
          })
        }
        this.setData({
          loading: false,
          loadingMore: false,
          error: message,
          locked: message.indexOf('解锁') >= 0
        })
        pageDebug.logDebug(getApp())
      })
  },

  retryLoad() {
    this.load(this.data.tab, true)
  },

  submitErrorFeedback() {
    const message = String(this.data.error || '相册加载失败')
    feedback.report('page_error', message, {
      action: 'album_error_state',
      bindingId: this.data.bindingId,
      albumName: this.data.albumName,
      locked: !!this.data.locked,
      scene: this._scene,
      lt: this._lt,
      qid: this._qid
    }).then(() => {
      wx.showToast({ title: '已提交反馈', icon: 'none' })
    })
  },

  maybeShowStaleNotice(data) {
    if (!data || !data.stale_article) return
    if (this._staleNoticeShown) return
    this._staleNoticeShown = true
    const content = data.stale_notice || '如需查看最新图片，请前往微信公众号获取最新一期文章的小程序码扫码查看。'
    wx.showModal({ title: '提示', content, showCancel: false, confirmText: '知道了' })
  },

  applyList(tab, reset, data) {
    this.maybeShowStaleNotice(data)
    const key = LIST_KEY[tab] || 'images'
    const page = reset ? 1 : (this._page[key] || 0) + 1
    const items = (data.items || []).map(decorate)
    const prev = reset ? [] : (this.data[key] || [])
    const start = prev.length
    const len = start + items.length
    const total = Number(data.total || len)
    this._page[key] = page
    this._more[key] = len < total && items.length > 0
    const patch = { loading: false, loadingMore: false, listRefreshing: false, hasMore: !!this._more[key] }
    // 翻页只下发新增的那几条（数组下标路径），避免把整份列表重新序列化给渲染层
    if (reset) {
      patch[key] = items
    } else {
      items.forEach((item, index) => {
        patch[`${key}[${start + index}]`] = item
      })
    }
    if (tab === 'videos') patch.filmTotal = len
    patch.totals = { ...this.data.totals, [tab]: total }
    if (tab === 'photos' && data.stats && !this.data.filterDay) {
      const miniViews = Number(data.stats.mini_view_count || 0)
      patch.stats = {
        photos: Number(data.stats.photos || 0),
        videos: Number(data.stats.videos || 0),
        view_count: miniViews || Number(data.stats.view_count || 0),
        mini_view_count: miniViews
      }
    }
    if (tab === 'photos' && !this.data.cover && len && !this.data.filterDay) {
      const first = reset ? items[0] : prev[0]
      patch.cover = (first && (first.thumb || first.preview_thumb || first.url)) || ''
      patch.coverFallback = (first && (first.fallback_thumb || first.url)) || ''
      patch.albumName = this.data.albumName || '相册'
    }
    if (typeof data.detail_enabled === 'boolean') patch.detailEnabled = data.detail_enabled
    if (data.valid_until) patch.validUntil = String(data.valid_until)
    if (data.cutoff_label) patch.cutoffLabel = String(data.cutoff_label)
    if (typeof data.share_enabled === 'boolean' && data.share_enabled !== this.data.shareEnabled) {
      patch.shareEnabled = data.share_enabled
      applyShareMenu(data.share_enabled)
    }
    if (tab === 'notes') {
      const full = prev.concat(items)
      patch.noteEvents = this.buildNoteEvents(full)
    }
    if ((tab === 'photos' || tab === 'videos') && this.data.tab === tab) {
      if (reset) {
        patch.activeList = items
      } else {
        items.forEach((item, index) => {
          patch[`activeList[${start + index}]`] = item
        })
      }
      if (this.data.mode === 'date') {
        this.appendGroupsPatch(patch, items, start, reset)
      } else if (this.data.mode === 'waterfall') {
        this.appendColumnsPatch(patch, items, start, reset)
      }
      if (this.data.manageMode) {
        if (reset) {
          patch.manageItems = items.map((item) => Object.assign({}, item, { selected: false }))
          patch.selectedCount = 0
          patch.allSelected = false
        } else {
          items.forEach((item, index) => {
            patch[`manageItems[${start + index}]`] = Object.assign({}, item, { selected: false })
          })
          if (this.data.allSelected) patch.allSelected = false
        }
      }
    }
    this.setData(patch)
    // 首屏没铺满时继续补拉，交由哨兵判断是否需要下一页
    if (this.data.hasMore && reset) setTimeout(() => this.checkSentinel(), 80)
    // 瀑布流缺宽高的图异步量一次真实尺寸，再重建列（其他视图不需要）
    if ((tab === 'photos' || tab === 'videos') && this.data.tab === tab && this.data.mode === 'waterfall') {
      measureMissing(this.data[key] || [], () => {
        if (this.data.tab !== tab || this.data.mode !== 'waterfall') return
        const state = buildColumnState(this.data[key] || [])
        this._colState = { heights: state.heights, lens: state.lens }
        this.setData({ columns: state.columns })
      })
    }
    if (data.album_name && data.album_name !== this.data.albumName) {
      this.setData({ albumName: data.album_name })
      recordHistory({ bindingId: this.data.bindingId, albumName: data.album_name })
    }
  },

  // 按日分组增量追加：只追加到最后一个分组，跨天才新建分组
  appendGroupsPatch(patch, items, startIndex, reset) {
    const field = this.data.sortField
    // 重新加载时整份重建，避免把新一页追加到上一次的旧分组里
    if (reset) {
      const groups = []
      const index = {}
      items.forEach((item, i) => {
        const raw = field === 'createdAt' ? item.created_at : (item.captured_at || item.created_at)
        const key = dayKey(raw)
        let group = index[key]
        if (!group) {
          group = { key, label: groupLabelOf(key), collapsed: !!(this._collapsed && this._collapsed[key]), items: [] }
          index[key] = group
          groups.push(group)
        }
        group.items.push(Object.assign({}, item, { index: i }))
      })
      patch.viewGroups = groups
      return
    }
    const base = (this.data.viewGroups || []).map((group) => ({
      key: group.key,
      label: group.label,
      items: group.items.slice()
    }))
    const index = {}
    base.forEach((group, i) => {
      index[group.key] = i
    })
    items.forEach((item, i) => {
      const raw = field === 'createdAt' ? item.created_at : (item.captured_at || item.created_at)
      const key = dayKey(raw)
      const entry = Object.assign({}, item, { index: startIndex + i })
      let pos = index[key]
      if (pos === undefined) {
        pos = base.length
        base.push({ key, label: groupLabelOf(key), collapsed: !!(this._collapsed && this._collapsed[key]), items: [] })
        index[key] = pos
        patch[`viewGroups[${pos}]`] = base[pos]
        return
      }
      base[pos].items.push(entry)
      patch[`viewGroups[${pos}].items[${base[pos].items.length - 1}]`] = entry
    })
  },
  appendColumnsPatch(patch, items, startIndex, reset) {
    if (reset || !this._colState) {
      const base = reset
        ? items
        : (this.data[LIST_KEY[this.data.tab] || 'images'] || []).concat(items)
      const state = buildColumnState(base)
      this._colState = { heights: state.heights, lens: state.lens }
      patch.columns = state.columns
      return
    }
    const state = this._colState
    items.forEach((item, index) => {
      let col = 0
      if (state.heights[1] < state.heights[col]) col = 1
      if (state.heights[2] < state.heights[col]) col = 2
      patch[`columns[${col}][${state.lens[col]}]`] = Object.assign({}, item, { film_index: startIndex + index })
      state.lens[col] += 1
      state.heights[col] += (item.wf_height || 260) + 10
    })
  },

  preview(event) {
    const url = event.currentTarget.dataset.url
    const items = this.data.images.filter((item) => item && item.url && item.media_type !== 'video')
    if (!url || !items.length) return
    this.openPreview(url, items)
  },

  normalizePreviewItems(items) {
    const list = []
    ;(items || []).forEach((item) => {
      if (!item) return
      if (typeof item === 'string') {
        list.push({ id: '', url: item })
        return
      }
      if (item.media_type === 'video' || !item.url) return
      list.push({
        id: item.id || '',
        url: item.url,
        thumb: item.thumb || '',
        original_url: item.original_url || '',
        source_page_url: item.source_page_url || '',
        album_id: item.album_id || '',
        album_name: item.album_name || '',
        source_index: Number.isInteger(item.source_index) ? item.source_index : null,
        source_image_id: item.source_image_id || '',
        source_image_count: Number(item.source_image_count) || 0,
        media_type: item.media_type || 'image',
        created_at: item.created_at || '',
        captured_at: item.captured_at || '',
        filename: item.filename || item.name || '',
        name: item.name || '',
        width: Number(item.width) || 0,
        height: Number(item.height) || 0,
        detail_fields: Array.isArray(item.detail_fields) ? item.detail_fields : []
      })
    })
    return list
  },

  // 大图详情行由后台字段配置下发，逐行渲染并可复制
  buildPreviewInfo(item) {
    if (!item) return []
    const rows = Array.isArray(item.detail_fields) ? item.detail_fields.slice() : []
    const source = String(item.source_page_url || '').trim()
    const hasSource = rows.some(
      (row) => row && row.key === 'source_url' && row.copyable
    )
    if (source && !hasSource) {
      rows.push({ key: 'source_url', label: '原贴地址', value: source, copyable: true })
    }
    return rows.filter((row) => row && row.label && row.value)
  },

  // 缺宽高时向微信图片组件要一次真实尺寸，只补详情里的尺寸行
  fillPreviewDims(item) {
    // 用预览地址（优先缩略图）取尺寸，避免为补宽高再拉一遍几 MB 的大图
    const url = apiMediaUrl(previewSrc(item))
    if (!url || (Number(item.width) > 0 && Number(item.height) > 0)) return
    wx.getImageInfo({
      src: url,
      success: (info) => {
        pvLog('dims ok', { src: url.slice(0, 120), width: info && info.width, height: info && info.height })
        if (this.data.previewUrl !== url) return
        const width = Number(info.width) || 0
        const height = Number(info.height) || 0
        if (!width || !height) return
        item.width = width
        item.height = height
        return
      },
      fail: () => {}
    })
  },

  // 原图/缩略图体积对比，避免用户保存到不清晰的小图
  loadPreviewSizes(item) {
    const url = String((item && item.url) || '')
    const thumb = String((item && item.thumb) || '')
    const key = url || thumb
    this._sizeKey = key
    if (!key) {
      const empty = { orig: 0, thumb: 0, origText: '', thumbText: '', loading: false }
      this.setData({ previewSizes: empty, previewSizeText: '' })
      return Promise.resolve(empty)
    }
    if (!this._sizeCache) this._sizeCache = {}
    const original = String((item && item.original_url) || '')
    // 实际展示的预览图是压缩后的缩略图（thumb），不是 item.url（R2/B2 存储原图）
    const previewUrl = previewSrc(item) || url
    const originalTarget = original || url
    const originalProbe = originalTarget && originalTarget !== previewUrl ? originalTarget : ''
    const cached = this._sizeCache[key]
    pvLog('sizes start', key.slice(0, 120), { previewUrl: previewUrl.slice(0, 120), thumb: thumb.slice(0, 120), original: original.slice(0, 160), originalProbe: originalProbe.slice(0, 160), cached: !!cached })
    if (cached && (!originalProbe || Number(cached.original) > 0)) {
      pvLog('sizes cache hit', cached)
      this.setData({ previewSizes: cached, previewSizeText: cached.previewSizeText })
      this.applyDetailSize(cached)
      return Promise.resolve(cached)
    }
    this.setData({ previewSizes: { orig: 0, thumb: 0, origText: '', thumbText: '', loading: true }, previewSizeText: '' })
    // 预览与存储原图不同地址时分别探测体积；旧逻辑在 original_url === url 时直接放弃探测，导致原图体积按预览图显示
    const probeOriginal = originalProbe ? probeBytes(originalProbe) : Promise.resolve(0)
    const probePreview = probeBytes(previewUrl || url)
    return Promise.all([probePreview, probeOriginal]).then(
      ([previewBytes, originalBytes]) => {
        const origText = formatBytes(previewBytes)
        const originalText = formatBytes(originalBytes)
        const parts = []
        if (originalText) parts.push(`原图 ${originalText}`)
        if (origText) parts.push(`预览图 ${origText}`)
        const payload = {
          orig: previewBytes,
          thumb: previewBytes,
          original: originalBytes,
          previewIsOriginal: !originalProbe,
          origText,
          thumbText: origText,
          originalText,
          loading: false,
          previewSizeText: parts.join(' · ')
        }
        if (!originalProbe || originalBytes > 0) this._sizeCache[key] = payload
        pvLog('sizes done', payload)
        if (this._sizeKey === key) {
          this.setData({ previewSizes: payload, previewSizeText: payload.previewSizeText })
          this.applyDetailSize(payload)
        }
        return payload
      }
    )
  },

  // 把「图片大小」行替换为原图+预览图体积
  applyDetailSize(payload) {
    const rows = (this.data.previewDetail || []).map((row) => {
      if (!row || row.key !== 'size') return row
      const parts = []
      if (payload.originalText) parts.push(`原图 ${payload.originalText}`)
      if (payload.origText) parts.push(`预览图 ${payload.origText}`)
      if (!parts.length) return row
      return Object.assign({}, row, { value: parts.join(' · ') })
    })
    this.setData({ previewDetail: rows })
  },

  // 保存原图（优先 item.original_url，避免保存到压缩后的 webp）
  savePreviewOriginal() {
    const index = Number(this.data.previewIndex) || 0
    const item = (this.data.previewList || [])[index] || {}
    if (!item.url && !item.original_url) {
      wx.showToast({ title: '原图地址不可用', icon: 'none' })
      return
    }
    if (this.data.previewSaving || this.data.downloadBusy) {
      wx.showToast({ title: '原图下载中，请稍候', icon: 'none' })
      return
    }
    const originalUrl = String(item.original_url || '')
    const storedUrl = String(item.url || '')
    const targetUrl = apiMediaUrl(String(originalUrl || storedUrl || ''))
    const sizeKey = String(item.url || item.thumb || '')
    const sizesFresh =
      Boolean(this.data.previewSizes) &&
      !this.data.previewSizes.loading &&
      this._sizeKey === sizeKey
    pvLog('save click', {
      index,
      id: item.id,
      previewUrl: String(this.data.previewUrl || '').slice(0, 160),
      isThumb: !!this.data.previewIsThumb,
      thumb: String(item.thumb || '').slice(0, 160),
      url: String(item.url || '').slice(0, 160),
      original: originalUrl.slice(0, 160),
      sizeKey: sizeKey.slice(0, 120),
      sizesFresh,
      sizes: this.data.previewSizes
    })
    const proceed = (sizes) => {
      const payload = sizes || {}
      const originalSize = Number(payload.original) || 0
      const previewSize = Number(payload.orig) || Number(payload.thumb) || 0
      const previewIsOriginal = Boolean(payload.previewIsOriginal)
      const effectiveOriginalSize = originalSize || (previewIsOriginal ? previewSize : 0)
      const thumbSize = previewSize
      const originalExpected =
        Boolean(originalUrl) || Boolean(item.source_page_url || item.source_image_id)
      const hasOriginal =
        Boolean(targetUrl) &&
        (originalSize > 0 || Boolean(originalUrl) && originalUrl === storedUrl || previewIsOriginal)
      const tooSmall =
        thumbSize > 0 && effectiveOriginalSize > 0 && effectiveOriginalSize <= thumbSize * 1.05
      pvLog('save proceed', {
        originalExpected,
        hasOriginal,
        tooSmall,
        originalSize,
        previewSize,
        previewIsOriginal,
        targetUrl: targetUrl.slice(0, 160)
      })
      if (this.data.canManage && item.source_page_url && (!hasOriginal || tooSmall)) {
        wx.showModal({
          title: '仅有缩略图',
          content: '这张图只存了缩略图，是否按帖子链接重新解析原图？',
          confirmText: '解析原图',
          cancelText: '存缩略图',
          success: (res) => {
            if (!res.confirm) {
              this.confirmSaveOriginal(index, item, apiMediaUrl(String(item.url || targetUrl)), effectiveOriginalSize, payload)
              return
            }
            this.resolveSourceOriginal(item).then((result) => {
              if (!result) return
              if (result.needs_choice || !result.original_url) {
                this.openCandidatePicker(index, item, result.candidates || [])
                return
              }
              this.applyResolvedOriginal(index, item, result.original_url)
              this.confirmSaveOriginal(index, item, result.original_url, -1, payload)
            })
          }
        })
        return
      }
      if (!hasOriginal && originalExpected) {
        this.promptOriginalUnavailable(index, item)
        return
      }
      this.confirmSaveOriginal(index, item, targetUrl, effectiveOriginalSize, payload)
    }
    if (!sizesFresh) {
      wx.showLoading({ title: '读取原图信息', mask: true })
      this.loadPreviewSizes(item)
        .then((sizes) => {
          wx.hideLoading()
          proceed(sizes)
        })
        .catch(() => {
          wx.hideLoading()
          proceed(this.data.previewSizes || {})
        })
      return
    }
    proceed(this.data.previewSizes)
  },

  // 原图拿不到时，让用户选择保存缩略图，或去详情复制原贴地址
  promptOriginalUnavailable(index, item) {
    const source = String((item && item.source_page_url) || '').trim()
    wx.showModal({
      title: '原图暂时不可用',
      content: source
        ? '暂时获取不到原图。可以继续下载缩略图，或打开详情复制原贴地址后在浏览器查看。'
        : '暂时获取不到原图。可以继续下载缩略图。',
      confirmText: '存缩略图',
      cancelText: source ? '查看原贴' : '取消',
      success: (res) => {
        if (res.confirm) {
          this.startOriginalDownload(index, item, String((item && item.url) || ''), {
            label: '正在下载缩略图'
          })
          return
        }
        if (res.cancel && source) {
          this.setData({ previewInfoOpen: true })
          wx.showToast({ title: '在详情中复制原贴地址', icon: 'none' })
        }
      }
    })
  },

  buildAdminSaveContent(base, info) {
    if (!info || info.found === false) return base
    const bits = []
    if (info.storage) bits.push(`源：${info.storage}`)
    if (info.media_kind) bits.push(info.media_kind)
    if (info.cache_label) bits.push(info.cache_label)
    if (!bits.length) return base
    return `${base}\n【管理员】${bits.join(' · ')}`
  },

  showSaveOriginalModal(index, item, url, content) {
    wx.showModal({
      title: '保存原图',
      content,
      confirmText: '保存',
      cancelText: '取消',
      success: (res) => {
        if (!res.confirm) return
        this.startOriginalDownload(index, item, url)
      }
    })
  },

  confirmSaveOriginal(index, item, url, size, sizes) {
    const fallback = sizes || this.data.previewSizes || {}
    const originalText = (size > 0 && formatBytes(size)) || fallback.originalText || ''
    const previewText = fallback.origText || ''
    const lines = []
    if (size === -1) {
      lines.push('已解析到新原图')
    } else if (originalText) {
      lines.push(`原图：${originalText}`)
    }
    if (previewText) lines.push(`预览图：${previewText}`)
    if (!lines.length) lines.push('原图大小：未知')
    const base = `${lines.join('\n')}\n图片经社交平台多次传播可能被压缩，清晰度可能下降，敬请理解。`
    const imageId = String((item && item.id) || '').trim()
    if (this.data.canManage && imageId) {
      wx.showLoading({ title: '读取下载源', mask: true })
      request('/admin/download-lookup', {
        data: { image_id: imageId, album_id: String((item && item.album_id) || '') },
        timeout: 6000
      })
        .then((info) => {
          wx.hideLoading()
          this.showSaveOriginalModal(index, item, url, this.buildAdminSaveContent(base, info))
        })
        .catch(() => {
          wx.hideLoading()
          this.showSaveOriginalModal(index, item, url, base)
        })
      return
    }
    this.showSaveOriginalModal(index, item, url, base)
  },

  // 下载原图：显示进度、允许离开大图后继续下载，完成后自动保存
  startOriginalDownload(index, item, rawUrl, options) {
    let url = apiMediaUrl(String(rawUrl || ''))
    if (url.indexOf('/api/media/xhs-original?token=') >= 0 && url.indexOf('fmt=jpg') < 0) {
      url += (url.indexOf('?') >= 0 ? '&' : '?') + 'fmt=jpg&v=2'
    }
    const label = String((options && options.label) || '正在下载原图')
    if (!url) {
      wx.showToast({ title: '原图地址不可用', icon: 'none' })
      return
    }
    if (this.data.previewSaving || this.data.downloadBusy) {
      wx.showToast({ title: '原图下载中，请稍候', icon: 'none' })
      return
    }
    if (!this._origFileCache) this._origFileCache = {}
    const cached = this._origFileCache[url]
    if (cached && cached.path) {
      this.saveDownloadedFile(cached.path, url, item)
      return
    }
    if (!wx.downloadFile) {
      wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
      return
    }
    this._downloadCancelled = false
    this.setData({
      previewSaving: true,
      downloadBusy: true,
      downloadPercent: 0,
      downloadText: label,
      downloadImageId: String(item.id || '')
    })
    const task = wx.downloadFile({
      url,
      success: (res) => {
        if (res.statusCode !== 200 || !res.tempFilePath) {
          this.finishDownloadError('下载失败', { index, item, originalUrl: url })
          return
        }
        const done = (size) => {
          const file = { path: res.tempFilePath, size: size || 0 }
          this._origFileCache[url] = file
          this.setData({ downloadPercent: 100, downloadText: '下载完成，正在保存' })
          this.saveDownloadedFile(file.path, url, item)
        }
        if (wx.getFileSystemManager) {
          wx.getFileSystemManager().getFileInfo({
            filePath: res.tempFilePath,
            success: (file) => done(file && file.size),
            fail: () => done(0)
          })
        } else {
          done(0)
        }
      },
      fail: () => {
        if (this._downloadCancelled) {
          this._downloadCancelled = false
          return
        }
        this.finishDownloadError('下载失败，请检查网络', { index, item, originalUrl: url })
      }
    })
    this._downloadTask = task
    this._downloadUrl = url
    this._downloadItem = item
    if (task && task.onProgressUpdate) {
      task.onProgressUpdate((progress) => {
        if (!this.data.downloadBusy) return
        const percent = Math.max(0, Math.min(100, Number(progress.progress) || 0))
        const written = Number(progress.totalBytesWritten) || 0
        const text = percent > 0 ? `${label} ${percent}%` : `${label} ${formatBytes(written)}`
        this.setData({ downloadPercent: percent, downloadText: text })
      })
    }
  },

  saveDownloadedFile(path, url, item) {
    wx.saveImageToPhotosAlbum({
      filePath: path,
      success: () => {
        this.finishDownloadSuccess(item)
      },
      fail: (err) => {
        if (this._origFileCache && url) delete this._origFileCache[url]
        this.setData({ previewSaving: false, downloadBusy: false })
        const msg = String((err && err.errMsg) || '')
        if (msg.indexOf('auth') >= 0 || msg.indexOf('denied') >= 0) {
          wx.showModal({
            title: '需要相册权限',
            content: '请在设置中允许保存图片到相册',
            confirmText: '去设置',
            success: (res) => {
              if (res.confirm && wx.openSetting) wx.openSetting({})
            }
          })
          return
        }
        wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
      }
    })
  },

  finishDownloadSuccess(item) {
    this._downloadTask = null
    this._downloadUrl = ''
    this._downloadItem = null
    this.setData({
      previewSaving: false,
      downloadBusy: false,
      downloadPercent: 100,
      downloadText: '原图已保存'
    })
    this.reportDownload(item)
    wx.showToast({ title: '原图已保存', icon: 'success' })
  },

  finishDownloadError(message, context) {
    this._downloadTask = null
    this._downloadUrl = ''
    this._downloadItem = null
    this.setData({ previewSaving: false, downloadBusy: false })
    const item = context && context.item
    const originalUrl = String((context && context.originalUrl) || '')
    if (item && originalUrl && item.url && originalUrl !== item.url) {
      this.promptOriginalUnavailable(Number(context.index) || 0, item)
      return
    }
    wx.showToast({ title: message || '下载失败，请稍后重试', icon: 'none' })
  },

  cancelDownload() {
    this._downloadCancelled = true
    const task = this._downloadTask
    if (task && task.abort) {
      try {
        task.abort()
      } catch (e) {
        // ignore
      }
    }
    this._downloadTask = null
    this._downloadUrl = ''
    this._downloadItem = null
    this.setData({ previewSaving: false, downloadBusy: false })
    wx.showToast({ title: '已取消下载', icon: 'none' })
  },

  // 用缩略图所在帖子的链接重新解析；优先按入库时记录的图片 id 精确匹配
  resolveSourceOriginal(item, options) {
    const opts = options || {}
    const page = String((item && item.source_page_url) || '')
    if (!this.data.bindingId || !item || !item.id || !page) return Promise.resolve(null)
    if (!opts.silent) wx.showLoading({ title: '解析原图', mask: true })
    const index =
      Number.isInteger(item.source_index) && item.source_index >= 0
        ? item.source_index
        : this.sourceSiblingIndex(item)
    return request(`/admin/bindings/${this.data.bindingId}/images/${item.id}/original-from-source`, {
      method: 'POST',
      timeout: 60000,
      data: {
        source_page_url: page,
        index,
        source_image_id: String(item.source_image_id || ''),
        expected_count: Number(item.source_image_count) || 0,
        ...(opts.data || {})
      }
    })
      .then((res) => {
        if (!opts.silent) wx.hideLoading()
        return res || null
      })
      .catch((error) => {
        if (!opts.silent) {
          wx.hideLoading()
          wx.showToast({ title: (error && error.message) || '解析原图失败', icon: 'none' })
        }
        return null
      })
  },

  applyResolvedOriginal(index, item, nextUrl) {
    if (!nextUrl) return
    item.original_url = nextUrl
    const patch = {}
    patch[`previewList[${index}].original_url`] = nextUrl
    patch.previewUrl = nextUrl
    patch.previewLoaded = false
    patch.previewFailed = false
    patch.previewIsThumb = false
    this.setData(patch)
  },

  openCandidatePicker(index, item, candidates) {
    const list = (candidates || []).map((row, position) =>
      typeof row === 'string'
        ? { url: row, index: position, image_id: '' }
        : { url: row.url || '', index: Number(row.index) || 0, image_id: row.image_id || '' }
    ).filter((row) => row.url)
    if (!list.length) {
      wx.showToast({ title: '帖子未解析到原图', icon: 'none' })
      return
    }
    this._candidateContext = { index, item }
    this.setData({ candidateOpen: true, candidateList: list, candidateTitle: '选择原图' })
  },

  closeCandidate() {
    this._candidateContext = null
    this.setData({ candidateOpen: false, candidateList: [] })
  },

  chooseCandidate(event) {
    const dataset = event.currentTarget.dataset || {}
    const url = String(dataset.url || '')
    const candidateIndex = Number(dataset.index) || 0
    const imageId = String(dataset.imageId || '')
    const context = this._candidateContext
    if (!context || !url) return
    this.setData({ candidateOpen: false, candidateList: [] })
    this.applyResolvedOriginal(context.index, context.item, url)
    this.backfillSourceMeta(context.item, candidateIndex, imageId)
    this.confirmSaveOriginal(context.index, context.item, url, -1)
    this._candidateContext = null
  },

  // 用户选定候选图后回填位置与图片 id，下次可直接精确匹配
  backfillSourceMeta(item, sourceIndex, sourceImageId) {
    if (!this.data.bindingId || !item || !item.id || !item.source_page_url) return
    request(`/admin/bindings/${this.data.bindingId}/images/${item.id}/source-meta`, {
      method: 'POST',
      timeout: 20000,
      data: {
        source_page_url: item.source_page_url,
        source_index: sourceIndex,
        source_image_id: sourceImageId || ''
      }
    }).catch(() => null)
  },

  // 同一帖子在相册中的顺序与帖子图片顺序一致，按创建时间升序取序号
  sourceSiblingIndex(item) {
    if (Number.isInteger(item && item.source_index) && item.source_index >= 0) return item.source_index
    const page = String((item && item.source_page_url) || '')
    if (!page) return 0
    const siblings = (this.data.activeList || []).filter(
      (row) => String(row.source_page_url || '') === page && String(row.media_type || 'image') !== 'video'
    )
    if (siblings.length <= 1) return 0
    const sorted = siblings.slice().sort((a, b) => {
      const ta = String(a.created_at || '')
      const tb = String(b.created_at || '')
      if (ta !== tb) return ta < tb ? -1 : 1
      return String(a.id || '').localeCompare(String(b.id || ''))
    })
    const index = sorted.findIndex((row) => String(row.id || '') === String(item.id || ''))
    return index >= 0 ? index : 0
  },

  // 取远程图片的本地临时路径与体积，供保存前展示大小并复用文件
  probeImageFile(url) {
    return new Promise((resolve) => {
      if (!url || !wx.getImageInfo) {
        resolve(null)
        return
      }
      wx.getImageInfo({
        src: url,
        success: (info) => {
          const path = info && info.path
          if (!path) {
            resolve(null)
            return
          }
          const done = (size) => resolve({ path, size: size || 0, width: info.width || 0, height: info.height || 0 })
          if (!wx.getFileSystemManager) {
            done(0)
            return
          }
          wx.getFileSystemManager().getFileInfo({
            filePath: path,
            success: (file) => done(file && file.size),
            fail: () => done(0)
          })
        },
        fail: () => resolve(null)
      })
    })
  },

  doPreviewOriginalSave(url, localPath) {
    const save = (path) => {
      wx.saveImageToPhotosAlbum({
        filePath: path,
        success: () => {
          this.setData({ previewSaving: false })
          this.reportDownload()
          wx.showToast({ title: '原图已保存', icon: 'success' })
        },
        fail: (err) => {
          this.setData({ previewSaving: false })
          const msg = String((err && err.errMsg) || '')
          if (msg.indexOf('auth') >= 0 || msg.indexOf('denied') >= 0) {
            wx.showModal({
              title: '需要相册权限',
              content: '请在设置中允许保存图片到相册',
              confirmText: '去设置',
              success: (res) => {
                if (res.confirm && wx.openSetting) wx.openSetting({})
              }
            })
            return
          }
          wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
        }
      })
    }
    if (localPath) {
      save(localPath)
      return
    }
    const fallbackDownload = () => {
      if (!wx.downloadFile) {
        this.setData({ previewSaving: false })
        wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
        return
      }
      wx.downloadFile({
        url,
        success: (res) => {
          if (res.statusCode === 200 && res.tempFilePath) save(res.tempFilePath)
          else {
            this.setData({ previewSaving: false })
            wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
          }
        },
        fail: () => {
          this.setData({ previewSaving: false })
          wx.showToast({ title: '保存失败，可长按图片保存', icon: 'none' })
        }
      })
    }
    wx.getImageInfo({
      src: url,
      success: (info) => {
        if (info && info.path) save(info.path)
        else fallbackDownload()
      },
      fail: fallbackDownload
    })
  },

  openPreview(url, items) {
    if (!url) return
    let list = this.normalizePreviewItems(items)
    if (!list.length) list = [{ id: '', url }]
    let index = list.findIndex((item) => item.url === url)
    if (index < 0) {
      list.unshift({ id: '', url })
      index = 0
    }
    const clock = lockClock()
    const current = list[index]
    const src = previewSrc(current)
    const localSrc = previewLocalGet(src)
    this._triedThumbFallback = false
    pvLog('open', {
      index,
      total: list.length,
      id: current.id,
      src: src.slice(0, 160),
      isThumb: src !== String(current.url || ''),
      thumb: String(current.thumb || '').slice(0, 160),
      url: String(current.url || '').slice(0, 160),
      original: String(current.original_url || '').slice(0, 160)
    })
    this.setData({
      previewOpen: true,
      previewLoaded: !!localSrc,
      previewFailed: false,
      previewUrl: localSrc || src,
      previewList: list,
      previewIndex: index,
      previewCellId: current.id,
      previewMockup: false,
      previewInfoOpen: false,
      previewInfo: this.buildPreviewInfo(current),
      previewDetail: this.buildPreviewInfo(current),
      previewIsThumb: src !== String(current.url || ''),
      previewThumbFailed: false,
      previewClockTime: clock.time,
      previewClockDate: clock.date
    })
    // 未命中本地缓存时下载并回填；同时预热前后相邻预览图实现滑动秒开
    if (!localSrc) {
      prefetchPreviewLocal(src).then((path) => {
        if (path && this.data.previewUrl === src) this.setData({ previewUrl: path, previewLoaded: true })
      })
    }
    this.prefetchNeighborPreviews(index)
    this.upgradePreviewToOriginal(index)
    reportTask('view_images', { value: 1 }).catch(() => null)
    this.fillPreviewDims(current)
    this.loadPreviewSizes(current)
  },

  // 缩略图先出图保证秒开，再后台拉取原图替换，避免入库缩略图偏小被放大发糊
  upgradePreviewToOriginal(index) {
    const list = this.data.previewList || []
    const item = list[index]
    if (!item) return
    const current = String(this.data.previewUrl || '').trim()
    const candidates = [item.preview_hd, item.original_url]
      .map((value) => apiMediaUrl(String(value || '').trim()))
      .filter((value, pos, arr) => /^https?:\/\//i.test(value) && value !== current && arr.indexOf(value) === pos)
    if (!candidates.length) return
    const key = String(index) + ':' + candidates.join('|')
    this._previewUpgradeKey = key
    const tryNext = (pos) => {
      if (pos >= candidates.length || this._previewUpgradeKey !== key) return
      const full = candidates[pos]
      prefetchPreviewLocal(full).then((path) => {
        if (this._previewUpgradeKey !== key) return
        if (!path) {
          tryNext(pos + 1)
          return
        }
        if (Number(this.data.previewIndex) !== index) return
        if (!this.data.previewOpen || this.data.previewFailed) return
        this.setData({ previewUrl: path, previewIsThumb: false, previewLoaded: true })
        pvLog('upgrade preview', { index, src: full.slice(0, 160) })
      }).catch(() => tryNext(pos + 1))
    }
    tryNext(0)
  },

  // 预热相邻预览图（前后各 2 张）到本地，滑动切换时直接命中本地文件
  prefetchNeighborPreviews(index) {
    const list = this.data.previewList || []
    if (!list.length) return
    const from = Number(index) || 0
    for (let offset = 1; offset <= 2; offset += 1) {
      ;[from + offset, from - offset].forEach((pos) => {
        if (pos < 0 || pos >= list.length) return
        const item = list[pos]
        if (!item) return
        prefetchPreviewLocal(previewSrc(item)).catch(() => null)
      })
    }
  },

  togglePreviewInfo() {
    this.setData({ previewInfoOpen: !this.data.previewInfoOpen })
  },

  copyDetail(event) {
    const dataset = event.currentTarget.dataset || {}
    const value = String(dataset.value || '').trim()
    if (!value) return
    const isSource = String(dataset.key || '') === 'source_url'
    wx.setClipboardData({
      data: value,
      success: () => {
        if (isSource) {
          wx.showModal({
            title: '原贴地址已复制',
            content: '请在手机浏览器地址栏粘贴打开原贴。',
            showCancel: false,
            confirmText: '知道了'
          })
          return
        }
        wx.showToast({ title: '已复制', icon: 'none' })
      },
      fail: () => wx.showToast({ title: '复制失败', icon: 'none' })
    })
  },

  reportDownload(target) {
    const item = target || (this.data.previewList || [])[this.data.previewIndex] || {}
    const imageId = String(item.id || '')
    if (!imageId) return
    if (!this._downloadReported) this._downloadReported = {}
    if (this._downloadReported[imageId]) return
    this._downloadReported[imageId] = true
    request(`/albums/${this.data.bindingId}/download`, {
      method: 'POST',
      data: {
        image_id: imageId,
        album_id: String(item.album_id || ''),
        album_name: String(item.album_name || this.data.albumName || ''),
        image_url: String(item.url || ''),
        thumb: String(item.thumb || ''),
        filename: String(item.filename || item.name || '')
      }
    }).catch(() => null)
  },

  // 遮罩点击：详情面板打开时先收起详情，再点一次才退出大图
  handlePreviewMaskTap() {
    if (this.data.previewInfoOpen) {
      this.setData({ previewInfoOpen: false })
      return
    }
    this.closePreview()
  },

  // 详情打开时，点击图片区域也能收起详情
  handlePreviewBodyTap() {
    if (this.data.previewInfoOpen) this.setData({ previewInfoOpen: false })
  },

  onPreviewImageLoad() {
    pvLog('image load', {
      src: String(this.data.previewUrl || '').slice(0, 160),
      isThumb: !!this.data.previewIsThumb,
      thumbFailed: !!this.data.previewThumbFailed
    })
    if (!this.data.previewLoaded || this.data.previewFailed) this.setData({ previewLoaded: true, previewFailed: false })
  },

  // 预览优先缩略图；缩略图失败回退大图，大图也失败才上报失效
  onPreviewImageError(event) {
    const item = (this.data.previewList || [])[this.data.previewIndex] || {}
    const current = String(this.data.previewUrl || '')
    const thumb = String(item.thumb || '')
    // 回退大图优先用 original_url（如经 /api/media/proxy 的 EdgeOne 缓存版，秒开），
    // 再退回原始 url，避免 RAW stbfile 直连几十秒才出图
    const full = apiMediaUrl(String(item.fallback_thumb || item.original_url || item.url || ''))
    pvLog('image error', {
      errMsg: (event && event.detail && event.detail.errMsg) || '',
      src: current.slice(0, 160),
      isThumb: !!this.data.previewIsThumb,
      thumb: thumb.slice(0, 160),
      url: full.slice(0, 160)
    })
    if (this.data.previewIsThumb && full && full !== current) {
      this._triedThumbFallback = true
      this.setData({
        previewUrl: full,
        previewLoaded: false,
        previewFailed: false,
        previewIsThumb: false,
        previewThumbFailed: true
      })
      pvLog('thumb failed, fallback to url')
      return
    }
    if (thumb && thumb !== current && !this._triedThumbFallback) {
      this._triedThumbFallback = true
      this.setData({
        previewUrl: thumb,
        previewLoaded: false,
        previewFailed: false,
        previewIsThumb: true,
        previewThumbFailed: false
      })
      pvLog('url failed, fallback to thumb')
      return
    }
    this.setData({ previewLoaded: false, previewFailed: true })
    pvLog('preview failed', { id: item.id })
    feedback.report('preview_error', '预览图加载失败', {
      id: item.id,
      src: current.slice(0, 500),
      thumb: String(item.thumb || '').slice(0, 500),
      original: String(item.original_url || '').slice(0, 500),
      url: String(item.url || '').slice(0, 500)
    })
    this.reportBrokenImage(item)
  },

  // 原图与缩略图都打不开时上报失效，管理员可在「失效图片」里重新拉取或删除
  reportBrokenImage(item) {
    const imageId = String((item && (item.id || item.image_id)) || '')
    if (!/^[0-9a-fA-F]{24}$/.test(imageId)) return
    if (this._brokenReported[imageId]) return
    this._brokenReported[imageId] = true
    request(
      `/albums/${this.data.bindingId}/images/${imageId}/broken?scene=${encodeURIComponent(this._scene || '')}&lt=${encodeURIComponent(this._lt || '')}&qid=${this._qid || 0}`,
      { method: 'POST', data: { reason: 'preview' } }
    ).catch(() => {
      delete this._brokenReported[imageId]
    })
  },

  openBroken() {
    if (!this.data.canManage) return
    this.setData({ brokenOpen: true })
    this.loadBroken()
    this.syncBrokenJob()
  },

  closeBroken() {
    this._stopBrokenPolling()
    this.setData({ brokenOpen: false })
  },

  loadBroken() {
    if (!this.data.bindingId) return
    this.setData({ brokenLoading: true })
    request(`/admin/bindings/${this.data.bindingId}/broken-images?limit=100`)
      .then((data) => {
        const items = (data && data.items) || []
        this.setData({
          brokenItems: items,
          brokenTotal: Number((data && data.total) || 0),
          brokenLoading: false
        })
        if (!items.length) {
          wx.showToast({ title: '暂无失效图片', icon: 'none' })
        }
      })
      .catch((error) => {
        this.setData({ brokenLoading: false })
        wx.showToast({ title: error.message || '读取失败', icon: 'none' })
      })
  },

  _stopBrokenPolling() {
    if (this._brokenTimer) {
      clearInterval(this._brokenTimer)
      this._brokenTimer = null
    }
  },

  _startBrokenPolling() {
    if (this._brokenTimer) return
    this._brokenTimer = setInterval(() => this.pollBrokenJob(), 1500)
  },

  _applyBrokenJob(job, afterPoll) {
    if (!job) return
    const state = String(job.state || 'idle')
    const total = Number(job.total || 0)
    const processed = Number(job.processed || 0)
    const restored = Number(job.restored || 0)
    const failed = Number(job.failed || 0)
    if (state === 'running') {
      this.setData({
        brokenBusy: true,
        brokenJobState: 'running',
        brokenStatusText: `正在恢复 ${processed}/${total}：成功 ${restored}，失败 ${failed}`
      })
      this._startBrokenPolling()
      return
    }
    this._stopBrokenPolling()
    if (state === 'done') {
      const stamp = Number(job.finished_at || 0)
      const isNew = Boolean(stamp) && stamp !== Number(this._brokenJobSeenAt || 0)
      if (isNew) this._brokenJobSeenAt = stamp
      const statusText = total
        ? `恢复完成：成功 ${restored} 张，仍失败 ${failed} 张${failed ? '，可点击「清理全部」' : ''}`
        : '暂无失效图片'
      if (isNew || afterPoll) {
        this.setData({
          brokenBusy: false,
          brokenJobState: 'done',
          brokenStatusText: statusText
        })
      } else {
        this.setData({ brokenBusy: false, brokenJobState: 'done' })
      }
      if (afterPoll && isNew) {
        wx.showToast({ title: `恢复完成 ${restored}/${total}`, icon: 'none' })
        this.load(this.data.tab, true)
        this.loadBroken()
      }
      return
    }
    if (state === 'failed') {
      this.setData({
        brokenBusy: false,
        brokenJobState: 'idle',
        brokenStatusText: job.error ? `批量恢复中止：${job.error}` : '批量恢复中止，请重试'
      })
      return
    }
    this.setData({ brokenBusy: false, brokenJobState: 'idle' })
  },

  pollBrokenJob() {
    if (!this.data.bindingId) return
    request(`/admin/bindings/${this.data.bindingId}/broken-images/refresh-status`)
      .then((data) => {
        this._applyBrokenJob((data && data.job) || data || {}, true)
      })
      .catch(() => {})
  },

  syncBrokenJob() {
    if (!this.data.bindingId) return
    request(`/admin/bindings/${this.data.bindingId}/broken-images/refresh-status`)
      .then((data) => {
        this._applyBrokenJob((data && data.job) || data || {}, false)
      })
      .catch(() => {})
  },

  refreshAllBroken() {
    if (this.data.brokenBusy || this.data.brokenJobState === 'running') {
      wx.showToast({ title: '正在批量处理中', icon: 'none' })
      return
    }
    if (!this.data.brokenTotal) {
      wx.showToast({ title: '暂无失效图片', icon: 'none' })
      return
    }
    wx.showModal({
      title: '一键恢复失效图片',
      content: `将自动尝试恢复全部 ${this.data.brokenTotal} 张失效图片，可能需要几分钟；期间可关闭弹层。完成后仍无法恢复的可一键清理。`,
      confirmText: '开始恢复',
      success: (res) => {
        if (!res.confirm) return
        wx.showLoading({ title: '启动中', mask: true })
        request(`/admin/bindings/${this.data.bindingId}/broken-images/refresh-all`, { method: 'POST' })
          .then((data) => {
            wx.hideLoading()
            this._applyBrokenJob((data && data.job) || {}, true)
            if (data && data.already_running) {
              wx.showToast({ title: '批量恢复已在进行中', icon: 'none' })
            }
          })
          .catch((error) => {
            wx.hideLoading()
            wx.showToast({ title: error.message || '启动失败', icon: 'none' })
          })
      }
    })
  },

  deleteAllBroken() {
    if (this.data.brokenBusy || this.data.brokenJobState === 'running') {
      wx.showToast({ title: '正在批量恢复中，请稍候', icon: 'none' })
      return
    }
    const total = Number(this.data.brokenTotal || 0)
    if (!total) {
      wx.showToast({ title: '暂无失效图片', icon: 'none' })
      return
    }
    wx.showModal({
      title: '清理全部失效图片',
      content: `确认永久删除全部 ${total} 张失效图片？删除后不可恢复，建议先「一键恢复」再清理剩余。`,
      confirmText: '全部删除',
      confirmColor: '#ff444f',
      success: (res) => {
        if (!res.confirm) return
        wx.showLoading({ title: '清理中', mask: true })
        request(`/admin/bindings/${this.data.bindingId}/broken-images/delete-all`, { method: 'POST' })
          .then((data) => {
            wx.hideLoading()
            const deleted = Number((data && data.deleted) || 0)
            wx.showToast({ title: `已清理 ${deleted} 张`, icon: 'none' })
            this.setData({ brokenStatusText: '', brokenJobState: 'idle', brokenBusy: false })
            this.load(this.data.tab, true)
            this.loadBroken()
          })
          .catch((error) => {
            wx.hideLoading()
            wx.showToast({ title: error.message || '清理失败', icon: 'none' })
          })
      }
    })
  },

  // 重新拉取：回到来源链接解析，写回可访问的原图
  refreshBroken(event) {
    if (this.data.brokenBusy) {
      wx.showToast({ title: '正在批量处理中，请稍候', icon: 'none' })
      return
    }
    const imageId = String(event.currentTarget.dataset.id || '')
    if (!imageId) return
    wx.showLoading({ title: '重新拉取', mask: true })
    request(`/admin/bindings/${this.data.bindingId}/images/${imageId}/refresh-source`, {
      method: 'POST'
    })
      .then(() => {
        wx.hideLoading()
        wx.showToast({ title: '已恢复', icon: 'success' })
        this.setData({
          brokenItems: (this.data.brokenItems || []).filter((item) => String(item._id || item.id) !== imageId)
        })
        this.load(this.data.tab, true)
        this.loadBroken()
      })
      .catch((error) => {
        wx.hideLoading()
        wx.showToast({ title: error.message || '重新拉取失败', icon: 'none' })
      })
  },

  deleteBroken(event) {
    if (this.data.brokenBusy) {
      wx.showToast({ title: '正在批量处理中，请稍候', icon: 'none' })
      return
    }
    const imageId = String(event.currentTarget.dataset.id || '')
    if (!imageId) return
    wx.showModal({
      title: '删除失效图片',
      content: '删除后不可恢复，确认删除这张失效图片？',
      confirmText: '删除',
      confirmColor: '#ff444f',
      success: (res) => {
        if (!res.confirm) return
        wx.showLoading({ title: '删除中', mask: true })
        request(`/admin/bindings/${this.data.bindingId}/images/${imageId}`, { method: 'DELETE' })
          .then(() => {
            wx.hideLoading()
            this.setData({
              brokenItems: (this.data.brokenItems || []).filter((item) => String(item._id || item.id) !== imageId)
            })
            this.load(this.data.tab, true)
            this.loadBroken()
          })
          .catch((error) => {
            wx.hideLoading()
            wx.showToast({ title: error.message || '删除失败', icon: 'none' })
          })
      }
    })
  },

  closePreview() {
    const cellId = this.data.previewCellId
    this._triedThumbFallback = false
    this._sizeKey = ''
    this.setData({
      previewOpen: false,
      previewMockup: false,
      previewInfoOpen: false,
      previewIsThumb: false,
      previewSaving: !!this.data.downloadBusy,
      previewSizes: { orig: 0, thumb: 0, origText: '', thumbText: '', loading: false },
      previewSizeText: ''
    })
    this.syncListPosition(cellId)
  },

  // 大图预览中删除当前图片（仅管理员）
  previewDelete() {
    if (!this.data.canManage) return
    const imageId = String(this.data.previewCellId || '')
    if (!isDeletableImageId(imageId)) {
      wx.showToast({ title: '该图片无法删除', icon: 'none' })
      return
    }
    wx.showModal({
      title: '删除图片',
      content: '删除后不可恢复，确认删除这张图片？',
      confirmText: '删除',
      confirmColor: '#ff444f',
      success: (res) => {
        if (!res.confirm) return
        wx.showLoading({ title: '删除中', mask: true })
        request(`/admin/bindings/${this.data.bindingId}/images/${imageId}`, { method: 'DELETE' })
          .then(() => {
            wx.hideLoading()
            wx.showToast({ title: '已删除', icon: 'success' })
            const list = (this.data.previewList || []).slice()
            let index = Number(this.data.previewIndex) || 0
            list.splice(index, 1)
            this.load(this.data.tab, true)
            if (!list.length) {
              this._sizeKey = ''
              this.setData({
                previewOpen: false,
                previewMockup: false,
                previewInfoOpen: false,
                previewIsThumb: false,
                previewSizes: { orig: 0, thumb: 0, origText: '', thumbText: '', loading: false },
                previewList: [],
                previewIndex: 0,
                previewCellId: ''
              })
              return
            }
            if (index >= list.length) index = list.length - 1
            const current = list[index]
            const clock = lockClock()
            this.setData({
              previewList: list,
              previewIndex: index,
              previewCellId: current.id || '',
              previewUrl: previewSrc(current),
              previewLoaded: false,
              previewMockup: false,
              previewInfoOpen: false,
              previewIsThumb: previewSrc(current) !== String(current.url || ''),
              previewThumbFailed: false,
              previewInfo: this.buildPreviewInfo(current),
              previewDetail: this.buildPreviewInfo(current),
              previewClockTime: clock.time,
              previewClockDate: clock.date
            })
            this.fillPreviewDims(current)
            this.loadPreviewSizes(current)
          })
          .catch((error) => {
            wx.hideLoading()
            wx.showToast({ title: error.message || '删除失败', icon: 'none' })
          })
      }
    })
  },

  syncListPosition(cellId) {
    if (!cellId) return
    const query = wx.createSelectorQuery()
    query.select('#cell-' + cellId).boundingClientRect()
    query.selectViewport().scrollOffset()
    query.exec((res) => {
      const rect = res && res[0]
      const view = res && res[1]
      if (!rect || !view) return
      const top = Math.max(0, rect.top + (view.scrollTop || 0) - 160)
      wx.pageScrollTo({ scrollTop: top, duration: 0 })
    })
  },

  setPreviewMode(event) {
    const mockup = String(event.currentTarget.dataset.mockup) === '1'
    this.setData({ previewMockup: mockup })
  },

  togglePreviewMockup() {
    this.setData({ previewMockup: !this.data.previewMockup })
  },

  previewTouchStart(event) {
    const touch = (event.touches && event.touches[0]) || {}
    this.previewTouch = { x: Number(touch.clientX) || 0, y: Number(touch.clientY) || 0 }
  },

  previewTouchEnd(event) {
    const start = this.previewTouch
    this.previewTouch = null
    if (!start) return
    const touch = (event.changedTouches && event.changedTouches[0]) || {}
    const dx = (Number(touch.clientX) || 0) - start.x
    const dy = (Number(touch.clientY) || 0) - start.y
    const ax = Math.abs(dx)
    const ay = Math.abs(dy)
    if (ax < 60 && ay < 60) return
    if (ax > ay * 1.2) {
      this.setData({ previewMockup: !this.data.previewMockup })
      return
    }
    if (ay > ax * 1.2) this.stepPreview(dy < 0 ? 1 : -1)
  },

  stepPreview(step) {
    const list = this.data.previewList || []
    if (list.length < 2 && !this.data.hasMore) return
    const from = Number(this.data.previewIndex) || 0
    const next = Math.min(list.length - 1, Math.max(0, from + step))
    if (next === from) {
      if (step > 0 && this.data.hasMore) {
        this.loadPreviewMore(step)
        return
      }
      wx.showToast({ title: step > 0 ? '已经是最后一张' : '已经是第一张', icon: 'none' })
      return
    }
    const item = list[next] || {}
    const src = previewSrc(item)
    this._triedThumbFallback = false
    pvLog('step', { from, next, id: item.id, src: src.slice(0, 160) })
    const local = previewLocalGet(src)
    this.setData({
      previewIndex: next,
      previewLoaded: !!local,
      previewFailed: false,
      previewUrl: local || src,
      previewCellId: item.id || '',
      previewIsThumb: src !== String(item.url || ''),
      previewThumbFailed: false,
      previewInfo: this.buildPreviewInfo(item),
      previewDetail: this.buildPreviewInfo(item)
    })
    if (!local) {
      prefetchPreviewLocal(src).then((path) => {
        if (path && this.data.previewUrl !== path) this.setData({ previewUrl: path, previewLoaded: true })
      })
    }
    this.prefetchNeighborPreviews(next)
    this.upgradePreviewToOriginal(next)
    this.fillPreviewDims(item)
    this.loadPreviewSizes(item)
    this.ensurePreviewMore()
  },

  // 大图快滑到已加载列表末尾时自动续拉，避免预览停在第 30 张
  ensurePreviewMore() {
    if (!this.data.previewOpen) return
    const list = this.data.previewList || []
    if (!list.length) return
    const from = Number(this.data.previewIndex) || 0
    if (list.length - 1 - from > 5) return
    if (!this.data.hasMore || this.data.loadingMore || this._previewMorePending) return
    this.loadPreviewMore(0)
  },

  loadPreviewMore(step) {
    if (this._previewMorePending) return
    const tab = this.data.tab
    const key = LIST_KEY[tab] || 'images'
    const before = (this.data[key] || []).length
    const from = Number(this.data.previewIndex) || 0
    this._previewMorePending = true
    this.load(tab, false).then(() => {
      this._previewMorePending = false
      const raw = this.data[key] || []
      if (raw.length <= before) return
      const items = this.normalizePreviewItems(raw)
      if (!items.length) return
      const url = this.data.previewUrl
      const found = items.findIndex(
        (item) => previewSrc(item) === url || previewLocalGet(previewSrc(item)) === url || item.url === url
      )
      const index = found < 0 ? Math.max(0, from) : found
      this.setData({ previewList: items, previewIndex: index })
      if (!step) this.loadPreviewSizes(items[index] || {})
      if (step) {
        const next = Math.min(items.length - 1, index + step)
        if (next !== index) {
          const item = items[next] || {}
          const src = previewSrc(item)
          const local = previewLocalGet(src)
          pvLog('more-step', { next, id: item.id, src: src.slice(0, 160) })
          this.setData({
            previewIndex: next,
            previewLoaded: !!local,
            previewFailed: false,
            previewUrl: local || src,
            previewCellId: item.id || '',
            previewIsThumb: src !== String(item.url || ''),
            previewThumbFailed: false,
            previewInfo: this.buildPreviewInfo(item),
      previewDetail: this.buildPreviewInfo(item)
          })
          if (!local) {
            prefetchPreviewLocal(src).then((path) => {
              if (path && this.data.previewUrl !== path) this.setData({ previewUrl: path, previewLoaded: true })
            })
          }
          this.prefetchNeighborPreviews(next)
          this.upgradePreviewToOriginal(next)
          this.fillPreviewDims(item)
          this.loadPreviewSizes(item)
        }
      }
      this.ensurePreviewMore()
    })
  },

  previewToMockup() {
    const item = (this.data.previewList || [])[this.data.previewIndex] || {}
    // 传远程源而非本地临时路径：本地 wxfile 跨页面可能失效，样机页面会自行加载
    const url = previewSrc(item) || this.data.previewUrl
    if (!url) return
    this.setData({ previewOpen: false, previewMockup: false, previewInfoOpen: false })
    this.syncListPosition(this.data.previewCellId)
    wx.navigateTo({ url: '/subpackages/mockup/mockup?url=' + encodeURIComponent(url) })
  },

  noop() {},

  previewAt(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    const list = this.data.activeList || []
    const item = list[index]
    if (!item) return
    if (item.media_type === 'video') {
      this.openFilm({ currentTarget: { dataset: { index } } })
      return
    }
    this.openPreview(item.url, list)
  },

  previewStreamItem(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    const list = this.data.notes || []
    const item = list[index]
    if (!item || !item.url) return
    if (item.media_type === 'video') {
      if (typeof wx.previewMedia === 'function') {
        wx.previewMedia({ current: 0, sources: [{ url: item.url, type: 'video' }] })
        return
      }
      this.previewClip(item.url)
      return
    }
    this.openPreview(item.url, list)
  },

  openFilm(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    if (!this.data.videos.length) return
    this.setData({ filmOpen: true, filmIndex: index, filmTotal: this.data.videos.length })
  },

  closeFilm() {
    this.setData({ filmOpen: false })
  },

  onFilmChange(event) {
    const index = Number(event.detail.current || 0)
    this.setData({ filmIndex: index })
    if (index >= this.data.videos.length - 2 && this._more.videos) {
      this.load('videos', false)
    }
  },

  previewVideo(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const current = Math.max(
      0,
      this.data.videos.findIndex((item) => item.url === url)
    )
    this.openFilm({ currentTarget: { dataset: { index: current } } })
  },

  previewClip(url) {
    wx.setClipboardData({
      data: url,
      success: () => wx.showToast({ title: '视频链接已复制', icon: 'none' })
    })
  },

  previewNote(event) {
    const url = event.currentTarget.dataset.url
    const kind = event.currentTarget.dataset.kind
    if (!url) return
    if (kind === 'video') {
      const index = this.data.videos.findIndex((item) => item.url === url)
      if (index >= 0) {
        this.openFilm({ currentTarget: { dataset: { index } } })
        return
      }
      if (typeof wx.previewMedia === 'function') {
        wx.previewMedia({ current: 0, sources: [{ url, type: 'video' }] })
        return
      }
      this.previewClip(url)
      return
    }
    this.openPreview(url, this.data.notes)
  },

  toggleFavorite() {
    const favorite = toggleFavorite({
      bindingId: this.data.bindingId,
      albumName: this.data.albumName
    })
    this.setData({ favorite })
    wx.showToast({ title: favorite ? '已收藏' : '已取消收藏', icon: 'none' })
  },

  goBack() {
    const pages = getCurrentPages()
    if (pages.length > 1) {
      wx.navigateBack()
      return
    }
    wx.switchTab({ url: '/pages/index/index' })
  },

  loadAlbumNotices(bindingId) {
    if (!bindingId) return
    fetchAlbumNotices(bindingId)
      .then((res) => {
        this.setData({ albumNotices: (res && res.items) || [] })
      })
      .catch(() => {})
  },

  openAlbumNotice(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    const item = this.data.albumNotices.find((row) => row.id === id)
    if (!item) return
    if (item.action_type === 'url' && item.action_value) {
      wx.navigateTo({ url: `/pages/webview/webview?url=${encodeURIComponent(item.action_value)}` })
      return
    }
    if (item.action_type === 'inbox') {
      wx.navigateTo({ url: '/pages/notices/notices' })
      return
    }
    if (item.action_type === 'pickup') {
      wx.navigateTo({ url: '/pages/pickup/pickup' })
      return
    }
    if (item.action_type === 'album' && item.action_value && Number(item.action_value) !== this.data.bindingId) {
      wx.navigateTo({ url: `/pages/album/album?bindingId=${item.action_value}` })
    }
  },

  openMoreActions() {
    if (!this.data.canManage) return
    const label = this.data.manageMode ? '退出管理模式' : '管理模式'
    wx.showActionSheet({
      itemList: [label, '生成样机'],
      success: (res) => {
        if (res.tapIndex === 0) this.toggleManage()
        if (res.tapIndex === 1) this.goMockup()
      }
    })
  },

  toggleManage() {
    if (!this.data.canManage) return
    const next = !this.data.manageMode
    if (!next) {
      this.setData({ manageMode: false, manageItems: [], selectedCount: 0, allSelected: false })
      return
    }
    const items = (this.data.activeList || []).map((item) =>
      Object.assign({}, item, { selected: false })
    )
    this.setData({ manageMode: true, manageItems: items, selectedCount: 0, allSelected: false })
  },

  // 管理模式：点选切换选中，多选后统一删除
  toggleSelect(event) {
    const index = Number(event.currentTarget.dataset.index)
    const items = this.data.manageItems || []
    const item = items[index]
    if (!item) return
    const selected = !item.selected
    const patch = { [`manageItems[${index}].selected`]: selected }
    const count = Math.max(0, Number(this.data.selectedCount) + (selected ? 1 : -1))
    patch.selectedCount = count
    patch.allSelected = items.length > 0 && count === items.length
    this.setData(patch)
  },

  toggleSelectAll() {
    const items = this.data.manageItems || []
    if (!items.length) return
    const next = !this.data.allSelected
    const patch = {
      selectedCount: next ? items.length : 0,
      allSelected: next
    }
    items.forEach((item, index) => {
      if (!!item.selected !== next) patch[`manageItems[${index}].selected`] = next
    })
    this.setData(patch)
  },

  openUpcoming() {
    const bindingId = Number(this.data.bindingId || 0)
    if (!bindingId) return
    const name = encodeURIComponent(this.data.albumName || '')
    wx.navigateTo({ url: `/pages/album-upcoming/album-upcoming?bindingId=${bindingId}&name=${name}` })
  },

  deleteSelected() {
    const items = this.data.manageItems || []
    const picked = items.filter((item) => item.selected)
    if (!picked.length) {
      wx.showToast({ title: '请先选择图片', icon: 'none' })
      return
    }
    const ids = []
    let skipped = 0
    picked.forEach((item) => {
      const imageId = String(item.id || item.image_id || '')
      if (isDeletableImageId(imageId)) ids.push(imageId)
      else skipped += 1
    })
    if (!ids.length) {
      wx.showToast({ title: '存在无法识别的图片，不能删除', icon: 'none' })
      return
    }
    const content = skipped
      ? `已选 ${picked.length} 项，其中 ${skipped} 项无法识别将被跳过，确认删除其余 ${ids.length} 项？删除后不可恢复`
      : `确认删除选中的 ${ids.length} 项？删除后不可恢复`
    wx.showModal({
      title: '删除图片',
      content,
      confirmText: '删除',
      confirmColor: '#ff444f',
      success: (res) => {
        if (!res.confirm) return
        this.runDelete(ids)
      }
    })
  },

  // 逐张调用删除接口，最多 3 路并发，避免一次打满后端
  runDelete(ids) {
    wx.showLoading({ title: '删除中', mask: true })
    let cursor = 0
    let failed = 0
    const worker = () => {
      if (cursor >= ids.length) return Promise.resolve()
      const imageId = ids[cursor]
      cursor += 1
      return request(`/admin/bindings/${this.data.bindingId}/images/${imageId}`, {
        method: 'DELETE'
      })
        .catch(() => {
          failed += 1
        })
        .then(worker)
    }
    const workers = []
    for (let i = 0; i < 3; i += 1) workers.push(worker())
    Promise.all(workers).then(() => {
      wx.hideLoading()
      const done = ids.length - failed
      wx.showToast({
        title: failed ? `已删除 ${done} 项，${failed} 项失败` : `已删除 ${done} 项`,
        icon: 'none'
      })
      this.setData({ manageMode: false, manageItems: [], selectedCount: 0, allSelected: false })
      this.load(this.data.tab, true)
    })
  },

  openNoteEdit(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    const events = this.data.noteEvents || []
    const ev = events[index]
    if (!ev) return
    const imageIds = (ev.items || [])
      .map((it) => String(it.id || it.image_id || ''))
      .filter((id) => /^[0-9a-fA-F]{24}$/.test(id))
    this.setData({
      noteEdit: {
        open: true,
        title: ev.hasNote ? '编辑手记' : '写手记',
        text: ev.noteText || '',
        imageIds,
        saving: false
      }
    })
  },

  onNoteInput(event) {
    this.setData({ 'noteEdit.text': event.detail.value })
  },

  closeNoteEdit() {
    if (this.data.noteEdit.saving) return
    this.setData({ 'noteEdit.open': false })
  },

  noop() {},

  saveNoteEdit() {
    const edit = this.data.noteEdit
    if (!edit.open || edit.saving) return
    if (!edit.imageIds.length) {
      wx.showToast({ title: '该事件暂不支持编辑手记', icon: 'none' })
      return
    }
    this.setData({ 'noteEdit.saving': true })
    request(`/admin/bindings/${this.data.bindingId}/notes/merge`, {
      method: 'POST',
      data: { image_ids: edit.imageIds, text: edit.text }
    })
      .then(() => {
        wx.showToast({ title: '已保存', icon: 'success' })
        this.setData({ 'noteEdit.open': false })
        this.load('notes', true)
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '保存失败', icon: 'none' })
      })
      .then(() => this.setData({ 'noteEdit.saving': false }))
  },

  goUpload() {
    wx.navigateTo({
      url: `/pages/upload/upload?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    })
  },

  goMockup() {
    wx.navigateTo({ url: '/subpackages/mockup/mockup' })
  },

  goUnlock() {
    const sceneQuery = this._scene ? `&scene=${encodeURIComponent(this._scene)}` : ''
    const ltQuery = this._lt ? `&lt=${encodeURIComponent(this._lt)}` : ''
    const qidQuery = this._qid ? `&qid=${this._qid}` : ''
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}${sceneQuery}${ltQuery}${qidQuery}`
    })
  },

  // onLoad 未解锁且 browser：替换当前页，返回键不再回到锁态相册
  redirectToUnlock() {
    const sceneQuery = this._scene ? `&scene=${encodeURIComponent(this._scene)}` : ''
    const ltQuery = this._lt ? `&lt=${encodeURIComponent(this._lt)}` : ''
    const qidQuery = this._qid ? `&qid=${this._qid}` : ''
    wx.redirectTo({
      url: `/pages/unlock/unlock?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}${sceneQuery}${ltQuery}${qidQuery}`
    })
  },

  maybeReportBrowse() {
    if (this._browseReported || !this.data.bindingId) return
    this._browseReported = true
    reportTask('browse', { binding_id: String(this.data.bindingId) }).catch(() => {
      this._browseReported = false
    })
  },

  onShareAppMessage() {
    if (this.data.shareEnabled !== false) {
      reportTask('share', {}).catch(() => null)
    }
    return {
      title: this.data.albumName || '相册',
      path: `/pages/album/album?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    }
  },

  onShareTimeline() {
    return {
      title: this.data.albumName || '相册',
      query: `bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    }
  }
})
