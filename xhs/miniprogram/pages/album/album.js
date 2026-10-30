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
    cover: '',
    images: [],
    videos: [],
    columns: [[], [], []],
    notes: [],
    noteGroups: [],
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
    cutoffLabel: ''
  },

  onLoad(query) {
    const bindingId = Number(query.bindingId || 0)
    const albumName = decodeURIComponent(query.name || '')
    const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
    this._page = { photos: 0, videos: 0, notes: 0 }
    this._more = { photos: true, videos: true, notes: true }
    this._scene = String(query.scene || getApp().globalData.entryScene || '')
    this._browseReported = false
    this.setData({
      bindingId,
      albumName,
      statusBarHeight: info.statusBarHeight || 20,
      validUntil: decodeURIComponent(query.validUntil || '')
    })
    recordHistory({ bindingId, albumName })
    this.setData({ favorite: isFavorite(bindingId) })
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

  onReachBottom() {
    if (this.data.hasMore && !this.data.loadingMore) {
      this.load(this.data.tab, false)
    }
  },

  setMode(event) {
    const mode = String(event.currentTarget.dataset.mode || '')
    if (!mode || mode === this.data.mode) return
    const list = this.data[this.data.tab === 'videos' ? 'videos' : 'images'] || []
    this.setData({ mode, columns: buildColumns(list) })
  },

  switchTab(event) {
    const tab = String(event.currentTarget.dataset.tab || '')
    if (!LIST_KEY[tab] || tab === this.data.tab) return
    const hasContent = (this.data[LIST_KEY[tab]] || []).length > 0
    const list = this.data[LIST_KEY[tab]] || []
    this.setData({
      tab,
      error: '',
      hasMore: !!this._more[tab],
      filmOpen: false,
      columns: buildColumns(list)
    })
    if (!hasContent) {
      this.load(tab, true)
    }
  },

  groupNotes(notes) {
    const groups = []
    let current = null
    notes.forEach((note) => {
      const day = dayKey(note.captured_at || note.created_at)
      if (!current || current.day !== day) {
        current = { day, items: [] }
        groups.push(current)
      }
      current.items.push(note)
    })
    return groups
  },

  load(tab, reset) {
    const key = LIST_KEY[tab] || 'images'
    const page = reset ? 1 : (this._page[key] || 0) + 1
    const pageSize = tab === 'notes' ? NOTE_PAGE_SIZE : PAGE_SIZE
    const params = { page, page_size: pageSize }
    if (this._scene) params.scene = this._scene
    if (tab === 'videos') params.type = 'video'
    if (tab === 'photos') params.type = 'image'
    this.setData(reset ? { loading: true, error: '' } : { loadingMore: true, error: '' })
    const path = tab === 'notes' ? `/albums/${this.data.bindingId}/notes` : `/albums/${this.data.bindingId}/images`
    const prefetched = tab === 'photos' && reset
      ? prefetch.takeAlbumFirstPage(this.data.bindingId, this._scene)
      : null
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
      hasMore: !!this._more[this.data.tab]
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
      patch.noteGroups = this.groupNotes(list)
    }
    if ((tab === 'photos' || tab === 'videos') && this.data.tab === tab) {
      patch.columns = buildColumns(list)
    }
    this.setData(patch)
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
    const urls = this.data.images.map((item) => item.url).filter(Boolean)
    if (!url || !urls.length) return
    wx.previewImage({ current: url, urls })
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
    const urls = this.data.notes
      .filter((item) => item.media_type !== 'video')
      .map((item) => item.url)
      .filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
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
