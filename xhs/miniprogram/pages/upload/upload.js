const { request, subscribe, uploadAlbumImage } = require('../../utils/api')
const theme = require('../../utils/theme')

const MAX_BYTES = 20 * 1024 * 1024
const MAX_COUNT = 9
const IMAGE_EXTS = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp']
const STATUS_TEXT = {
  pending: '待上传',
  uploading: '上传中',
  review: '待审核',
  done: '已入库',
  error: '上传失败',
  duplicate: '重复跳过'
}

function formatSize(bytes) {
  const size = Number(bytes || 0)
  if (!size) return '大小待校验'
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)}MB`
  if (size >= 1024) return `${Math.round(size / 1024)}KB`
  return `${size}B`
}

function fileExt(path) {
  const match = /\.([a-zA-Z0-9]+)$/.exec(path || '')
  return match ? match[1].toLowerCase() : ''
}

function reviewTemplateId(result) {
  const templates = (result && result.notification_templates) || {}
  return templates.review || (result && result.review_template_id) || ''
}

function reviewConsentQuota(consents, templateId) {
  if (!templateId) return 0
  const list = Array.isArray(consents) ? consents : []
  return list
    .filter((item) => item && item.template_id === templateId && item.status === 'accept')
    .reduce((sum, item) => sum + Number(item.quota || 0), 0)
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    bindingId: 0,
    albumName: '',
    albums: [],
    albumNames: [],
    albumIndex: 0,
    loading: true,
    error: '',
    lockedBindingId: 0,
    lockedName: '',
    items: [],
    selectedCount: 0,
    totalSizeText: '0KB',
    doneCount: 0,
    reviewCount: 0,
    duplicateCount: 0,
    errorCount: 0,
    progress: 0,
    uploading: false,
    allDone: false,
    templates: [],
    notifyQuota: 0,
    notifyBusy: false
  },

  onLoad(query) {
    const bindingId = Number(query.bindingId || 0)
    const albumName = decodeURIComponent(query.name || '')
    if (albumName) wx.setNavigationBarTitle({ title: '上传照片' })
    try {
      wx.removeStorageSync('user_qq')
    } catch (e) {}
    this.loadAlbums(bindingId)
  },

  onShow() {
    if (this._shown && this.data.lockedBindingId) {
      this.loadAlbums(this.data.lockedBindingId)
    }
    this._shown = true
  },

  loadAlbums(preferredId) {
    this.setData({ loading: true, error: '', lockedBindingId: 0, lockedName: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const reviewTemplate = reviewTemplateId(loginResult)
        this.setData({
          templates: reviewTemplate ? [reviewTemplate] : [],
          notifyQuota: reviewConsentQuota(loginResult.subscribe_consents, reviewTemplate)
        })
        return request('/status').catch(() => request('/albums'))
      })
      .then((data) => {
        if (data && (data.notification_templates || data.review_template_id !== undefined)) {
          const reviewTemplate = reviewTemplateId(data)
          this.setData({
            templates: reviewTemplate ? [reviewTemplate] : [],
            notifyQuota: reviewConsentQuota(data.subscribe_consents, reviewTemplate)
          })
        }
        const all = data.albums || []
        const unlocked = all.filter((item) => item.unlocked)
        const preferred = preferredId
          ? all.find((item) => Number(item.id) === Number(preferredId))
          : null
        if (preferred && !preferred.unlocked) {
          this.setData({
            loading: false,
            error: '该相册今日尚未解锁',
            lockedBindingId: preferred.id,
            lockedName: preferred.album_name || ''
          })
          return
        }
        if (!unlocked.length) {
          this.setData({
            loading: false,
            error: '暂无可上传的相册，请先在首页解锁'
          })
          return
        }
        const selected = preferred || unlocked[0]
        let index = unlocked.findIndex(
          (item) => Number(item.id) === Number(selected.id)
        )
        if (index < 0) index = 0
        const album = unlocked[index]
        this.setData({
          albums: unlocked,
          albumNames: unlocked.map((item) => item.album_name || '未命名相册'),
          albumIndex: index,
          bindingId: album.id,
          albumName: album.album_name || '',
          loading: false,
          error: ''
        })
        wx.setNavigationBarTitle({
          title: album.album_name ? `上传到${album.album_name}` : '上传照片'
        })
      })
      .catch((error) => {
        this.setData({
          loading: false,
          error: error.message || '相册加载失败'
        })
      })
  },

  onAlbumChange(event) {
    const index = Number(event.detail.value)
    const album = this.data.albums[index]
    const currentIndex = this.data.albumIndex
    if (!album || Number(album.id) === Number(this.data.bindingId)) return
    if (this.data.uploading) {
      this.setData({ albumIndex: currentIndex })
      wx.showToast({ title: '上传中不可切换相册', icon: 'none' })
      return
    }
    const apply = () => {
      this.setData({
        albumIndex: index,
        bindingId: album.id,
        albumName: album.album_name || '',
        items: [],
        selectedCount: 0,
        totalSizeText: '0KB',
        doneCount: 0,
        reviewCount: 0,
        errorCount: 0,
        progress: 0,
        allDone: false
      })
      wx.setNavigationBarTitle({
        title: album.album_name ? `上传到${album.album_name}` : '上传照片'
      })
    }
    if (this.data.items.length) {
      wx.showModal({
        title: '切换相册',
        content: '切换后会清空当前已选图片，继续？',
        success: (res) => {
          if (res.confirm) apply()
          else this.setData({ albumIndex: currentIndex })
        }
      })
      return
    }
    apply()
  },

  chooseImages() {
    if (this.data.uploading) return
    if (!this.data.bindingId) {
      wx.showToast({ title: '请先选择相册', icon: 'none' })
      return
    }
    const remain = MAX_COUNT - this.data.items.length
    if (remain <= 0) {
      wx.showToast({ title: `一次最多上传 ${MAX_COUNT} 张`, icon: 'none' })
      return
    }
    this.openPicker(remain)
  },

  ensureReviewNotify(next) {
    const ids = this.data.templates || []
    const done = typeof next === 'function' ? next : () => {}
    if (!ids.length) {
      done()
      return
    }
    wx.requestSubscribeMessage({
      tmplIds: ids,
      success: (res) => {
        const items = ids
          .map((id) => ({ template_id: id, status: res[id] }))
          .filter((item) => ['accept', 'reject', 'ban'].includes(item.status))
        const accepted = ids.some((id) => res[id] === 'accept')
        if (accepted) {
          this.setData({ notifyQuota: Number(this.data.notifyQuota || 0) + 1 })
        }
        if (items.length) {
          subscribe(items, 'pages/upload/upload')
            .then((data) => {
              if (data && Array.isArray(data.items)) this.applyConsents(data.items)
            })
            .catch(() => {})
        }
      },
      complete: () => {
        done()
      }
    })
  },

  openPicker(remain) {
    if (wx.chooseMedia) {
      wx.chooseMedia({
        count: remain,
        mediaType: ['image'],
        sourceType: ['album', 'camera'],
        sizeType: ['compressed', 'original'],
        success: (res) => this.addFiles(res.tempFiles || []),
        fail: () => {}
      })
      return
    }
    wx.chooseImage({
      count: remain,
      sizeType: ['compressed', 'original'],
      sourceType: ['album', 'camera'],
      success: (res) => {
        const files = (res.tempFilePaths || []).map((path) => ({
          tempFilePath: path,
          size: 0
        }))
        this.addFiles(files)
      },
      fail: () => {}
    })
  },

  addFiles(files) {
    const items = this.data.items.slice()
    let rejected = 0
    files.forEach((file) => {
      const path = file.tempFilePath || ''
      const size = Number(file.size || 0)
      const ext = fileExt(path)
      // 小程序临时路径可能没有扩展名，扩展名未知时交由后端兜底校验
      if (!path || size > MAX_BYTES || (ext && !IMAGE_EXTS.includes(ext))) {
        rejected += 1
        return
      }
      if (items.length >= MAX_COUNT) return
      items.push({
        id: `${Date.now()}-${items.length}-${Math.floor(Math.random() * 1000)}`,
        path,
        size,
        sizeText: formatSize(size),
        status: 'pending',
        statusText: STATUS_TEXT.pending,
        message: ''
      })
    })
    this.setData({ items, allDone: false })
    this.refreshSummary(items)
    if (rejected) {
      wx.showToast({
        title: `已跳过 ${rejected} 张不支持或超 20MB 的图片`,
        icon: 'none'
      })
    }
  },

  refreshSummary(items) {
    const list = items || this.data.items
    const done = list.filter((item) => item.status === 'done').length
    const review = list.filter((item) => item.status === 'review').length
    const error = list.filter((item) => item.status === 'error').length
    const duplicate = list.filter((item) => item.status === 'duplicate').length
    const finished = done + review + error + duplicate
    const total = list.length
    const bytes = list.reduce((sum, item) => sum + Number(item.size || 0), 0)
    this.setData({
      selectedCount: total,
      totalSizeText: bytes ? formatSize(bytes) : '0KB',
      doneCount: done,
      reviewCount: review,
      duplicateCount: duplicate,
      errorCount: error,
      progress: total ? Math.round((finished * 100) / total) : 0
    })
  },

  updateItem(id, patch) {
    const next = Object.assign({}, patch)
    if (patch.status) next.statusText = STATUS_TEXT[patch.status] || patch.status
    const items = this.data.items.map((item) =>
      item.id === id ? Object.assign({}, item, next) : item
    )
    this.setData({ items })
    this.refreshSummary(items)
  },

  findItem(id) {
    return this.data.items.find((item) => item.id === id)
  },

  removeItem(event) {
    if (this.data.uploading) {
      wx.showToast({ title: '上传中不可移除', icon: 'none' })
      return
    }
    const id = event.currentTarget.dataset.id
    const items = this.data.items.filter((item) => item.id !== id)
    this.setData({ items, allDone: false })
    this.refreshSummary(items)
  },

  preview(event) {
    const url = event.currentTarget.dataset.url
    const urls = this.data.items.map((item) => item.path).filter(Boolean)
    if (!url || !urls.length) return
    wx.previewImage({ current: url, urls })
  },

  startUpload() {
    if (!this.data.bindingId) {
      wx.showToast({ title: '请先选择相册', icon: 'none' })
      return
    }
    if (this.data.uploading) return
    const ids = this.data.items
      .filter((item) => item.status === 'pending' || item.status === 'error')
      .map((item) => item.id)
    if (!ids.length) {
      wx.showToast({ title: '没有待上传的图片', icon: 'none' })
      return
    }
    this.ensureReviewNotify(() => this.runQueue(ids))
  },

  goReview() {
    wx.navigateTo({ url: '/pages/review/review' })
  },

  retryFailed() {
    if (this.data.uploading) return
    const ids = this.data.items
      .filter((item) => item.status === 'error')
      .map((item) => item.id)
    if (!ids.length) return
    this.runQueue(ids)
  },

  retryItem(event) {
    if (this.data.uploading) return
    const id = event.currentTarget.dataset.id
    this.updateItem(id, { status: 'pending', message: '' })
    this.runQueue([id])
  },

  runQueue(ids) {
    if (this.data.uploading || !ids.length) return
    this._queue = ids.slice()
    this.setData({ uploading: true, allDone: false })
    this.uploadNext()
  },

  uploadNext() {
    const id = this._queue.shift()
    if (!id) {
      this.finishUpload()
      return
    }
    const item = this.findItem(id)
    if (!item || !item.path) {
      this.uploadNext()
      return
    }
    this.updateItem(id, { status: 'uploading', message: '' })
    uploadAlbumImage(this.data.bindingId, item.path)
      .then((data) => {
        if (data && data.duplicate) {
          this.updateItem(id, {
            status: 'duplicate',
            message: data.message || '该图片已在相册中'
          })
          return
        }
        const status = (data && data.status) || 'pending'
        const approved = status === 'approved'
        this.updateItem(id, {
          status: approved ? 'done' : 'review',
          message: approved ? '已入库' : '审核通过后可在相册看到'
        })
      })
      .catch((error) => {
        this.updateItem(id, {
          status: 'error',
          message: (error && error.message) || '上传失败'
        })
      })
      .then(() => {
        this.uploadNext()
      })
  },

  finishUpload() {
    const done = this.data.doneCount
    const review = this.data.reviewCount
    const duplicate = this.data.duplicateCount
    const failed = this.data.errorCount
    this.setData({ uploading: false, allDone: true })
    this.refreshSummary()
    if (!done && !review && !duplicate && failed) {
      wx.showToast({ title: '上传失败，请重试', icon: 'none' })
      return
    }
    const parts = []
    if (done) parts.push(`${done} 张已入库`)
    if (review) parts.push(`${review} 张待审核`)
    if (duplicate) parts.push(`${duplicate} 张重复跳过`)
    if (failed) parts.push(`${failed} 张失败`)
    wx.showToast({
      title: parts.length ? `完成，${parts.join('，')}` : '上传完成',
      icon: 'none'
    })
  },

  applyConsents(consents) {
    const templateId = (this.data.templates && this.data.templates[0]) || ''
    this.setData({ notifyQuota: reviewConsentQuota(consents, templateId) })
  },

  enableNotify() {
    const ids = this.data.templates
    if (!ids.length) {
      wx.showToast({ title: '后台未配置审核结果模板', icon: 'none' })
      return
    }
    if (this.data.notifyBusy) return
    this.setData({ notifyBusy: true })
    wx.requestSubscribeMessage({
      tmplIds: ids,
      success: (res) => {
        const items = ids
          .map((id) => ({ template_id: id, status: res[id] }))
          .filter((item) => ['accept', 'reject', 'ban'].includes(item.status))
        const accepted = ids.some((id) => res[id] === 'accept')
        const saving = items.length
          ? subscribe(items, 'pages/upload/upload')
          : Promise.resolve()
        saving
          .then((data) => {
            if (data && Array.isArray(data.items)) {
              this.applyConsents(data.items)
            } else if (accepted) {
              this.setData({ notifyQuota: Number(this.data.notifyQuota || 0) + 1 })
            }
            wx.showToast({
              title: accepted ? '已开启微信审核通知' : '未开启通知',
              icon: 'none'
            })
          })
          .catch((error) => {
            wx.showToast({ title: error.message || '设置失败', icon: 'none' })
          })
          .then(() => this.setData({ notifyBusy: false }))
      },
      fail: (error) => {
        this.setData({ notifyBusy: false })
        const msg = (error && error.errMsg) || ''
        if (msg.includes('main switch') || msg.includes('switch off') || msg.includes('全局开关')) {
          wx.showToast({ title: '通知总开关未开启，请在微信设置中开启', icon: 'none' })
          return
        }
        wx.showToast({ title: msg || '开启失败', icon: 'none' })
      }
    })
  },

  goUnlock() {
    if (this.data.lockedBindingId) {
      wx.navigateTo({
        url: `/pages/unlock/unlock?bindingId=${this.data.lockedBindingId}&name=${encodeURIComponent(this.data.lockedName || '')}`
      })
      return
    }
    wx.switchTab({ url: '/pages/index/index' })
  }
})
