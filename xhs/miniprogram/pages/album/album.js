const { request, reportTask } = require('../../utils/api')
const prefetch = require('../../utils/prefetch')
const theme = require('../../utils/theme')
const { recordHistory, isFavorite, toggleFavorite } = require('../../utils/library')

const PAGE_SIZE = 30
const NOTE_PAGE_SIZE = 20

const LIST_KEY = { photos: 'images', videos: 'videos', notes: 'notes' }

const pad2 = (value) => (value < 10 ? `0${value}` : String(value))

// 手记按自然日分组，日期以后台上传时间戳为基准，按北京时间（UTC+8）展示，保证跨设备口径一致
const BASE_OFFSET = 8 * 3600 * 1000
const dayKey = (stamp) => {
  if (!stamp) return '未知日期'
  const date = new Date(typeof stamp === 'number' ? stamp : String(stamp))
  if (Number.isNaN(date.getTime())) {
    return String(stamp).slice(0, 10) || '未知日期'
  }
  const beijing = new Date(date.getTime() + BASE_OFFSET)
  return `${beijing.getFullYear()}-${pad2(beijing.getMonth() + 1)}-${pad2(beijing.getDate())}`
}

// 日期分组标题：今天 / 昨天 / M月D日（跨年补年份），口径与网页版一致
const dayLabel = (stamp) => {
  const key = dayKey(stamp)
  if (key === '未知日期') return key
  const now = new Date(Date.now() + BASE_OFFSET)
  const today = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`
  const yesterdayDate = new Date(now.getTime() - 24 * 3600 * 1000)
  const yesterday = `${yesterdayDate.getFullYear()}-${pad2(yesterdayDate.getMonth() + 1)}-${pad2(yesterdayDate.getDate())}`
  if (key === today) return '今天'
  if (key === yesterday) return '昨天'
  const parts = key.split('-')
  const sameYear = String(now.getFullYear()) === parts[0]
  return sameYear ? `${Number(parts[1])}月${Number(parts[2])}日` : `${parts[0]}年${Number(parts[1])}月${Number(parts[2])}日`
}

// 共享事件时间：当天只显示 HH:mm，跨天显示 M月D日 HH:mm（北京时间）
const eventTime = (stamp) => {
  const date = new Date(stamp)
  if (Number.isNaN(date.getTime())) return ''
  const beijing = new Date(date.getTime() + BASE_OFFSET)
  const now = new Date(Date.now() + BASE_OFFSET)
  const sameDay =
    beijing.getFullYear() === now.getFullYear() &&
    beijing.getMonth() === now.getMonth() &&
    beijing.getDate() === now.getDate()
  const hhmm = `${pad2(beijing.getHours())}:${pad2(beijing.getMinutes())}`
  return sameDay ? hhmm : `${beijing.getMonth() + 1}月${beijing.getDate()}日 ${hhmm}`
}

const WEEK_LABELS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

const lockClock = () => {
  const now = new Date(Date.now() + BASE_OFFSET)
  return {
    time: `${pad2(now.getHours())}:${pad2(now.getMinutes())}`,
    date: `${now.getMonth() + 1}月${now.getDate()}日 ${WEEK_LABELS[now.getDay()]}`
  }
}

const MODE_OPTIONS = [
  { value: 'waterfall', label: '瀑布流' },
  { value: 'grid', label: '宫格' },
  { value: 'large', label: '大图' },
  { value: 'date', label: '日期' }
]

const SORT_OPTIONS = [
  { key: 'captured-desc', field: 'capturedAt', dir: 'desc', label: '按拍摄时间倒序' },
  { key: 'captured-asc', field: 'capturedAt', dir: 'asc', label: '按拍摄时间正序' },
  { key: 'created-desc', field: 'createdAt', dir: 'desc', label: '按上传时间倒序' },
  { key: 'created-asc', field: 'createdAt', dir: 'asc', label: '按上传时间正序' }
]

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

const decorate = (item) => {
  const record = Object.assign({}, item)
  record.duration_text = durationLabel(item.duration)
  record.ratio = ratioOf(item)
  record.wf_height = waterfallHeight(item)
  return record
}

// 依次放入当前最矮的一列，保持三列视觉平衡
const buildColumns = (list) => {
  const columns = [[], [], []]
  const heights = [0, 0, 0]
  list.forEach((item, filmIndex) => {
    let index = 0
    if (heights[1] < heights[index]) index = 1
    if (heights[2] < heights[index]) index = 2
    columns[index].push(Object.assign({}, item, { film_index: filmIndex }))
    heights[index] += (item.wf_height || 260) + 10
  })
  return columns
}

Page({
  data: {
    bindingId: 0,
    albumName: '',
    tab: 'photos',
    mode: 'grid',
    sortField: 'capturedAt',
    sortDir: 'desc',
    filterOpen: false,
    modeOptions: MODE_OPTIONS,
    sortOptions: SORT_OPTIONS,
    cover: '',
    images: [],
    videos: [],
    activeList: [],
    viewGroups: [],
    columns: [[], [], []],
    notes: [],
    noteGroups: [],
    noteEvents: [],
    stats: { photos: 0, videos: 0, view_count: 0 },
    totals: { photos: 0, videos: 0, notes: 0 },
    loading: true,
    loadingMore: false,
    hasMore: false,
    error: '',
    favorite: false,
    statusBarHeight: 20,
    filmOpen: false,
    themeClass: 'theme-light',
    filmIndex: 0,
    filmTotal: 0,
    validUntil: '',
    cutoffLabel: '',
    canManage: false,
    manageMode: false,
    previewOpen: false,
    previewUrl: '',
    previewList: [],
    previewIndex: 0,
    previewCellId: '',
    previewMockup: false,
    previewClockTime: '',
    previewClockDate: '',
    noteEdit: { open: false, title: '', text: '', imageIds: [], saving: false }
  },

  onLoad(query) {
    const bindingId = Number(query.bindingId || 0)
    const albumName = decodeURIComponent(query.name || '')
    const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
    this._page = { images: 0, videos: 0, notes: 0 }
    this._more = { images: true, videos: true, notes: true }
    this._scene = String(query.scene || getApp().globalData.entryScene || '')
    this._lt = String(query.lt || '')
    this._qid = Number(query.qid || 0) || 0
    this._browseReported = false
    this.setData({
      bindingId,
      albumName,
      statusBarHeight: info.statusBarHeight || 20,
      validUntil: decodeURIComponent(query.validUntil || '')
    })
    recordHistory({ bindingId, albumName })
    this.setData({ favorite: isFavorite(bindingId) })
    getApp()
      .whenReady()
      .then((result) => {
        this.setData({ canManage: !!(result && result.is_reviewer) })
      })
      .catch(() => {})
    const browserUrl = decodeURIComponent(query.browserUrl || '')
    const ready = this.load('photos', true)
    if (browserUrl) {
      this._browserUrl = browserUrl
      ready.then(
        () => this.promptBrowser(),
        () => this.promptBrowser()
      )
    }
  },

  promptBrowser() {
    const url = this._browserUrl
    if (!url) return
    this._browserUrl = ''
    wx.setClipboardData({
      data: url,
      success: () => {
        wx.showModal({
          title: '已解锁',
          content: '相册链接已复制，请粘贴到手机浏览器打开。',
          showCancel: false,
          confirmText: '知道了'
        })
      },
      fail: () => {
        wx.showModal({
          title: '已解锁',
          content: '请点击右上角在浏览器中打开。',
          showCancel: false
        })
      }
    })
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    if (this.data.bindingId) {
      this.setData({ favorite: isFavorite(this.data.bindingId) })
    }
  },

  onPullDownRefresh() {
    this.load(this.data.tab, true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  onReady() {
    this.setupAutoLoad()
  },

  onUnload() {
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

  buildGroups(list) {
    const field = this.data.sortField
    const groups = []
    let current = null
    list.forEach((item, index) => {
      const raw = field === 'createdAt' ? item.created_at : (item.captured_at || item.created_at)
      const key = dayKey(raw)
      if (!current || current.key !== key) {
        current = { key, label: dayLabel(raw), items: [] }
        groups.push(current)
      }
      current.items.push(Object.assign({}, item, { index }))
    })
    return groups
  },

  refreshLayout() {
    const tab = this.data.tab
    const base = tab === 'notes' ? [] : (this.data[LIST_KEY[tab] || 'images'] || [])
    this.setData({
      activeList: base,
      viewGroups: this.buildGroups(base),
      columns: buildColumns(base)
    })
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

  closeFilter() {
    this.setData({ filterOpen: false })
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
      this.load(tab, true)
    }
  },

  switchTab(event) {
    const tab = String(event.currentTarget.dataset.tab || '')
    if (!LIST_KEY[tab] || tab === this.data.tab) return
    const key = LIST_KEY[tab] || 'images'
    const hasContent = (this.data[key] || []).length > 0
    const list = tab === 'notes' ? [] : (this.data[key] || [])
    this.setData({
      tab,
      error: '',
      hasMore: !!this._more[key],
      filmOpen: false,
      activeList: list,
      viewGroups: this.buildGroups(list),
      columns: buildColumns(list)
    })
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

  load(tab, reset) {
    const key = LIST_KEY[tab] || 'images'
    const page = reset ? 1 : (this._page[key] || 0) + 1
    const params = this.loadParams(tab, page)
    this.setData(reset ? { loading: true, error: '' } : { loadingMore: true, error: '' })
    const path = `/albums/${this.data.bindingId}/images`
    const defaultSort = this.data.sortField === 'capturedAt' && this.data.sortDir === 'desc'
    const extra = { lt: this._lt, qid: this._qid }
    // 刷新/切排序后已有分页缓存可能过期，先丢掉再按需重新预取
    if (reset) prefetch.clearAlbumPages()
    let prefetched = null
    if (tab === 'photos' && reset && defaultSort) {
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
        this.setData({
          loading: false,
          loadingMore: false,
          error: error.message || '相册加载失败'
        })
      })
  },

  applyList(tab, reset, data) {
    const key = LIST_KEY[tab] || 'images'
    const page = reset ? 1 : (this._page[key] || 0) + 1
    const items = (data.items || []).map(decorate)
    const list = reset ? items : this.data[key].concat(items)
    const total = Number(data.total || list.length)
    this._page[key] = page
    this._more[key] = list.length < total && items.length > 0
    const patch = {
      [key]: list,
      loading: false,
      loadingMore: false,
      hasMore: !!this._more[key]
    }
    if (tab === 'videos') patch.filmTotal = list.length
    patch.totals = { ...this.data.totals, [tab]: total }
    if (tab === 'photos' && data.stats) {
      patch.stats = {
        photos: Number(data.stats.photos || 0),
        videos: Number(data.stats.videos || 0),
        view_count: Number(data.stats.view_count || 0)
      }
    }
    if (tab === 'photos' && !this.data.cover && list.length) {
      patch.cover = list[0].thumb || list[0].url || ''
      patch.albumName = this.data.albumName || '相册'
    }
    if (data.valid_until) patch.validUntil = String(data.valid_until)
    if (data.cutoff_label) patch.cutoffLabel = String(data.cutoff_label)
    if (tab === 'notes') {
      patch.noteEvents = this.buildNoteEvents(list)
    }
    if (tab === 'photos' || tab === 'videos') {
      patch.viewGroups = this.buildGroups(list)
      if (this.data.tab === tab) {
        patch.activeList = list
        patch.columns = buildColumns(list)
      }
    }
    this.setData(patch)
    // 首屏没铺满时继续补拉，交由哨兵判断是否需要下一页
    if (this.data.hasMore && reset) setTimeout(() => this.checkSentinel(), 80)
    // 缺宽高的图异步量一次真实尺寸，再重建瀑布流，保证按原图比例（长边）排布
    if (tab === 'photos' || tab === 'videos') {
      measureMissing(list, () => {
        if (this.data.tab !== tab) return
        const key = LIST_KEY[tab] || 'images'
        this.setData({ columns: buildColumns(this.data[key] || list) })
      })
    }
    if (data.album_name && data.album_name !== this.data.albumName) {
      this.setData({ albumName: data.album_name })
      recordHistory({ bindingId: this.data.bindingId, albumName: data.album_name })
    }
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
      list.push({ id: item.id || '', url: item.url })
    })
    return list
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
    this.setData({
      previewOpen: true,
      previewUrl: current.url,
      previewList: list,
      previewIndex: index,
      previewCellId: current.id,
      previewMockup: false,
      previewClockTime: clock.time,
      previewClockDate: clock.date
    })
  },

  closePreview() {
    const cellId = this.data.previewCellId
    this.setData({ previewOpen: false, previewMockup: false })
    this.syncListPosition(cellId)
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
    this.setData({
      previewIndex: next,
      previewUrl: item.url || '',
      previewCellId: item.id || ''
    })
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
      const found = items.findIndex((item) => item.url === url)
      const index = found < 0 ? Math.max(0, from) : found
      this.setData({ previewList: items, previewIndex: index })
      if (step) {
        const next = Math.min(items.length - 1, index + step)
        if (next !== index) {
          const item = items[next] || {}
          this.setData({
            previewIndex: next,
            previewUrl: item.url || '',
            previewCellId: item.id || ''
          })
        }
      }
      this.ensurePreviewMore()
    })
  },

  previewToMockup() {
    const url = this.data.previewUrl
    if (!url) return
    this.setData({ previewOpen: false, previewMockup: false })
    this.syncListPosition(this.data.previewCellId)
    wx.navigateTo({ url: '/subpackages/mockup/mockup?url=' + encodeURIComponent(url) })
  },

  noop() {},

  previewAt(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    const list = this.data.activeList || []
    const item = list[index]
    if (!item) return
    if (this.data.manageMode) {
      this.confirmDelete(item)
      return
    }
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
    if (this.data.manageMode) {
      this.confirmDelete(item)
      return
    }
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

  toggleManage() {
    if (!this.data.canManage) return
    const next = !this.data.manageMode
    this.setData({ manageMode: next })
    if (next) wx.showToast({ title: '点击图片可删除', icon: 'none' })
  },

  confirmDelete(item) {
    if (!item) return Promise.resolve()
    const imageId = String(item.id || item.image_id || '')
    if (!/^[0-9a-fA-F]{24}$/.test(imageId)) {
      wx.showToast({ title: '本地直传图片请在审核页处理', icon: 'none' })
      return Promise.resolve()
    }
    return new Promise((resolve) => {
      wx.showModal({
        title: '删除图片',
        content: '删除后不可恢复，确认删除？',
        success: (res) => {
          if (!res.confirm) {
            resolve()
            return
          }
          request(`/admin/bindings/${this.data.bindingId}/images/${imageId}`, { method: 'DELETE' })
            .then(() => {
              wx.showToast({ title: '已删除', icon: 'none' })
              this.load(this.data.tab, true)
              resolve()
            })
            .catch((error) => {
              wx.showToast({ title: (error && error.message) || '删除失败', icon: 'none' })
              resolve()
            })
        },
        fail: () => resolve()
      })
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
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}${sceneQuery}`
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
    reportTask('share', {}).catch(() => null)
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
