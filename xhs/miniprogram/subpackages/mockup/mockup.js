const engine = require('./mockup-engine')
const theme = require('../../utils/theme')
const { request } = require('../../utils/api')
const { apiBase } = require('../../config')

const CONFIG_KEY = 'stb.mockup.config'

const FITS = [
  { key: 'cover', label: '铺满' },
  { key: 'contain', label: '整张' }
]

const EXPORT_SCALES = [
  { key: 1, label: '1x' },
  { key: 2, label: '2x' },
  { key: 3, label: '3x' }
]

function setPath(target, path, value) {
  const keys = path.split('.')
  let cur = target
  for (let i = 0; i < keys.length - 1; i += 1) {
    if (typeof cur[keys[i]] !== 'object' || cur[keys[i]] === null) cur[keys[i]] = {}
    cur = cur[keys[i]]
  }
  cur[keys[keys.length - 1]] = value
}

function isHex(value) {
  return /^#[0-9a-fA-F]{6}$/.test(String(value || '').trim())
}

Page({
  data: {
    themeClass: 'theme-light',
    devices: engine.DEVICE_LIST.map((item) => ({ key: item.key, label: item.label })),
    modes: engine.MODES,
    timeStyles: engine.TIME_STYLES,
    dateStyles: engine.DATE_STYLES,
    fits: FITS,
    exportScales: EXPORT_SCALES,
    config: engine.createDefaultConfig(),
    widgetText: '',
    wallpaperLabel: '',
    wallpaperUrl: '',
    sampledColor: '',
    saving: false,
    sourceOpen: false,
    onlineOpen: false,
    albums: [],
    albumsLoading: false,
    albumsError: '',
    activeAlbumId: 0,
    onlineImages: [],
    onlineLoading: false,
    onlineError: ''
  },

  onLoad(options) {
    const url = options && options.url ? decodeURIComponent(options.url) : ''
    if (url) this.pendingWallpaper = url
  },

  onReady() {
    this.setData({
      themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
    })
    const stored = wx.getStorageSync(CONFIG_KEY)
    if (stored) this.setData({ config: engine.mergeConfig(stored) })
    const firstWidget = (this.data.config.lock.widgets || [])[0]
    this.setData({ widgetText: (firstWidget && firstWidget.text) || '' })
    this.initCanvas()
      .then(() => this.ensureTemplate())
      .then(() => {
        this.drawPreview()
        if (this.pendingWallpaper) {
          const url = this.pendingWallpaper
          this.pendingWallpaper = ''
          this.applyWallpaper(url, '相册图片')
        }
      })
  },

  createOffscreen(width, height) {
    return wx.createOffscreenCanvas({ type: '2d', width, height })
  },

  renderDeps() {
    return {
      createOffscreen: (w, h) => this.createOffscreen(w, h)
    }
  },

  loadImageSource(src, maxEdge) {
    return new Promise((resolve, reject) => {
      wx.getImageInfo({
        src,
        success: (info) => {
          let width = Math.max(1, Math.round(Number(info.width) || 1))
          let height = Math.max(1, Math.round(Number(info.height) || 1))
          const limit = Number(maxEdge) || 0
          if (limit) {
            const ratio = Math.min(1, limit / Math.max(width, height))
            width = Math.max(1, Math.round(width * ratio))
            height = Math.max(1, Math.round(height * ratio))
          }
          const canvas = this.createOffscreen(width, height)
          const ctx = canvas.getContext('2d')
          const img = canvas.createImage()
          img.onload = () => {
            try {
              ctx.drawImage(img, 0, 0, width, height)
              try {
                canvas.sourceImage = img
              } catch (e) { /* noop */ }
              resolve(canvas)
            } catch (err) {
              reject(err)
            }
          }
          img.onerror = () => reject(new Error('图片解码失败'))
          img.src = src
        },
        fail: () => reject(new Error('图片读取失败'))
      })
    })
  },

  applyWallpaper(src, label) {
    return this.loadImageSource(src, 1600)
      .then((img) => this.loadWallpaperInfo(img, label))
      .catch(() => wx.showToast({ title: '图片加载失败，请检查图片地址', icon: 'none' }))
  },

  noop() {},

  onShareAppMessage() {
    return { title: '壁纸样机工坊', path: '/subpackages/mockup/mockup' }
  },

  initCanvas() {
    return new Promise((resolve) => {
      wx.createSelectorQuery()
        .in(this)
        .select('#mockupCanvas')
        .fields({ node: true, size: true })
        .exec((res) => {
          const field = res && res[0]
          if (!field || !field.node) return resolve()
          const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
          const dpr = Math.min(info.pixelRatio || 1, 2)
          const canvas = field.node
          canvas.width = Math.round(field.width * dpr)
          canvas.height = Math.round(field.height * dpr)
          this.canvas = canvas
          this.ctx = canvas.getContext('2d')
          resolve()
        })
    })
  },

  drawPreview() {
    if (!this.canvas || !this.ctx) return
    try {
      engine.render(
        this.ctx,
        this.data.config,
        { wallpaper: this.wallpaper || null, foreground: this.foreground || null, template: this.template || null },
        { w: this.canvas.width, h: this.canvas.height },
        this.renderDeps(),
        this.data.sampledColor || undefined
      )
      this.drawBrandCode(this.ctx, { w: this.canvas.width, h: this.canvas.height })
    } catch (err) {
      console.error('[mockup] render failed', err)
    }
  },

  loadBrandCode() {
    if (this.brandCode) return Promise.resolve(this.brandCode)
    if (this.brandCodeTried) return Promise.resolve(null)
    if (this.brandCodeLoading) return this.brandCodeLoading
    this.brandCodeLoading = new Promise((resolve) => {
      const url = `${apiBase}/api/wechat/mini/brandcode?scene=mockup&page=${encodeURIComponent('subpackages/mockup/mockup')}&width=430`
      wx.request({
        url,
        responseType: 'arrayBuffer',
        success: (res) => {
          const data = res.data
          if (!data || !data.byteLength) {
            this.brandCodeTried = true
            resolve(null)
            return
          }
          const fs = wx.getFileSystemManager()
          const path = `${wx.env.USER_DATA_PATH}/mockup-brandcode.png`
          fs.writeFile({
            filePath: path,
            data,
            success: () => {
              this.loadImageSource(path, 430)
                .then((img) => {
                  this.brandCode = img
                  this.brandCodeTried = true
                  resolve(img)
                })
                .catch(() => {
                  this.brandCodeTried = true
                  resolve(null)
                })
            },
            fail: () => {
              this.brandCodeTried = true
              resolve(null)
            }
          })
        },
        fail: () => {
          this.brandCodeTried = true
          resolve(null)
        }
      })
    }).then((info) => {
      this.brandCodeLoading = null
      return info
    })
    return this.brandCodeLoading
  },

  drawBrandCode(ctx, size) {
    if (!ctx || !size || !this.data.config.export.withQr) return
    if (!this.brandCode) {
      if (!this.brandCodeTried) this.loadBrandCode().then(() => this.drawPreview())
      return
    }
    const img = this.brandCode
    if (!img || !img.width || !img.height) return
    const unit = Math.min(size.w, size.h)
    const box = Math.round(unit * 0.16)
    const pad = Math.round(box * 0.12)
    const margin = Math.round(unit * 0.04)
    const x = size.w - box - pad * 2 - margin
    const y = size.h - box - pad * 2 - margin
    const r = Math.round(box * 0.18)
    ctx.save()
    ctx.fillStyle = 'rgba(255,255,255,0.94)'
    ctx.beginPath()
    ctx.moveTo(x + r, y)
    ctx.arcTo(x + box + pad * 2, y, x + box + pad * 2, y + box + pad * 2, r)
    ctx.arcTo(x + box + pad * 2, y + box + pad * 2, x, y + box + pad * 2, r)
    ctx.arcTo(x, y + box + pad * 2, x, y, r)
    ctx.arcTo(x, y, x + box + pad * 2, y, r)
    ctx.closePath()
    ctx.fill()
    ctx.drawImage(img, x + pad, y + pad, box, box)
    ctx.restore()
  },

  ensureTemplate() {
    const device = this.data.config.device
    if (!engine.isPhotoDevice(device)) {
      this.template = null
      return Promise.resolve()
    }
    const tpl = engine.PHOTO_TEMPLATES[device]
    if (!tpl) return Promise.resolve()
    return this.loadImageSource(tpl.image, 0)
      .then((img) => {
        this.template = img
      })
      .catch(() => {
        this.template = null
      })
  },

  updateLive(path, value) {
    const config = engine.mergeConfig(JSON.parse(JSON.stringify(this.data.config)))
    setPath(config, path, value)
    this.setData({ config })
    this.drawPreview()
  },

  update(path, value) {
    this.updateLive(path, value)
    wx.setStorageSync(CONFIG_KEY, this.data.config)
  },

  pickDevice(e) {
    const device = e.currentTarget.dataset.value
    this.update('device', device)
    this.ensureTemplate().then(() => this.drawPreview())
  },

  pickMode(e) {
    this.update('mode', e.currentTarget.dataset.value)
  },

  pickTimeStyle(e) {
    this.update('lock.time.style', e.currentTarget.dataset.value)
  },

  pickDateStyle(e) {
    this.update('lock.dateStyle', e.currentTarget.dataset.value)
  },

  pickFit(e) {
    this.update('wallpaper.fit', e.currentTarget.dataset.value)
  },

  pickExportScale(e) {
    this.update('export.scale', Number(e.currentTarget.dataset.value))
  },

  onSlider(e) {
    this.update(e.currentTarget.dataset.path, Number(e.detail.value))
  },

  onSliderChanging(e) {
    this.updateLive(e.currentTarget.dataset.path, Number(e.detail.value))
  },

  onSwitch(e) {
    this.update(e.currentTarget.dataset.path, Boolean(e.detail.value))
  },

  onTextBlur(e) {
    const path = e.currentTarget.dataset.path
    const value = String(e.detail.value || '')
    if (value === String(this.getDeep(path) || '')) return
    this.update(path, value)
  },

  onWidgetText(e) {
    const text = String(e.detail.value || '')
    this.setData({ widgetText: text })
    const config = engine.mergeConfig(JSON.parse(JSON.stringify(this.data.config)))
    if (!Array.isArray(config.lock.widgets) || !config.lock.widgets.length) {
      config.lock.widgets = [{ text }]
    } else {
      config.lock.widgets = Object.assign([], config.lock.widgets, [{ ...config.lock.widgets[0], text }])
    }
    this.setData({ config })
    wx.setStorageSync(CONFIG_KEY, config)
    this.drawPreview()
  },

  onColorBlur(e) {
    const path = e.currentTarget.dataset.path
    const raw = String(e.detail.value || '').trim()
    if (!isHex(raw)) {
      wx.showToast({ title: '颜色格式如 #1878f3', icon: 'none' })
      return
    }
    this.update(path, raw.toLowerCase())
  },

  getDeep(path) {
    return path.split('.').reduce((acc, key) => (acc == null ? acc : acc[key]), this.data.config)
  },

  onWallpaperUrl(e) {
    this.setData({ wallpaperUrl: String(e.detail.value || '') })
  },

  loadWallpaperUrl() {
    const url = this.data.wallpaperUrl.trim()
    if (!url) {
      wx.showToast({ title: '请输入图片 URL', icon: 'none' })
      return
    }
    this.loadWallpaper(url, url.length > 42 ? `${url.slice(0, 40)}…` : url)
  },

  openSourcePicker() {
    this.setData({
      sourceOpen: true,
      onlineOpen: false,
      onlineImages: [],
      onlineError: '',
      activeAlbumId: 0
    })
  },

  closeSourcePicker() {
    this.setData({ sourceOpen: false, onlineOpen: false })
  },

  pickLocalImage() {
    this.setData({ sourceOpen: false, onlineOpen: false })
    this.pickImage((src) => this.applyWallpaper(src, '本地图片'))
  },

  openOnlineAlbums() {
    if (this.data.onlineOpen) {
      this.setData({ onlineOpen: false })
      return
    }
    this.setData({ onlineOpen: true, albumsLoading: !this.data.albums.length })
    if (this.data.albums.length) return
    return getApp()
      .whenReady()
      .then((result) => {
        if (!result) throw new Error(getApp().globalData.loginError || '登录失败')
        return request('/albums')
      })
      .then((data) => {
        const albums = (data.albums || []).filter((item) => item.unlocked)
        this.setData({ albums, albumsLoading: false })
        if (!albums.length) {
          this.setData({ albumsError: '暂无可访问的在线相册，请先在首页解锁' })
        }
      })
      .catch((error) => {
        this.setData({ albumsLoading: false, albumsError: error.message || '相册加载失败' })
      })
  },

  chooseOnlineAlbum(event) {
    const id = Number(event.currentTarget.dataset.id)
    if (!id || id === this.data.activeAlbumId) return
    this.setData({
      activeAlbumId: id,
      onlineImages: [],
      onlineLoading: true,
      onlineError: ''
    })
    return request('/albums/' + id + '/images', {
      data: { page: 1, page_size: 40, type: 'image', sort: 'desc', sort_field: 'createdAt' }
    })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          id: item.id,
          url: item.url || item.thumb || '',
          thumb: item.thumb || item.url || ''
        }))
        this.setData({
          onlineImages: items.filter((item) => item.url),
          onlineLoading: false
        })
        if (!items.length) this.setData({ onlineError: '该相册暂无可选图片' })
      })
      .catch((error) => {
        this.setData({ onlineLoading: false, onlineError: error.message || '图片加载失败' })
      })
  },

  pickOnlineImage(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    this.setData({ sourceOpen: false, onlineOpen: false })
    this.applyWallpaper(url, '在线相册')
  },

  chooseForeground() {
    this.pickImage((src) => {
      this.loadImageSource(src, 1600)
        .then((img) => {
          this.foreground = img
          this.setData({ foregroundLabel: '已选择' })
          this.drawPreview()
        })
        .catch(() => wx.showToast({ title: '图片加载失败', icon: 'none' }))
    })
  },

  clearForeground() {
    this.foreground = null
    this.setData({ foregroundLabel: '' })
    this.drawPreview()
  },

  pickImage(onSuccess) {
    const finish = (tempFilePath) => {
      if (tempFilePath) onSuccess(tempFilePath)
    }
    if (wx.chooseMedia) {
      wx.chooseMedia({
        count: 1,
        mediaType: ['image'],
        sourceType: ['album', 'camera'],
        sizeType: ['original', 'compressed'],
        success: (res) => {
          const file = res.tempFiles && res.tempFiles[0]
          if (file && file.tempFilePath) finish(file.tempFilePath)
        },
        fail: (err) => {
          const message = (err && err.errMsg) || ''
          if (!message || message.indexOf('cancel') >= 0) return
          wx.showToast({ title: '无法打开相册，请在设置中允许访问', icon: 'none' })
        }
      })
      return
    }
    wx.chooseImage({
      count: 1,
      sizeType: ['original', 'compressed'],
      sourceType: ['album', 'camera'],
      success: (res) => {
        const path = res.tempFilePaths && res.tempFilePaths[0]
        if (path) finish(path)
      },
      fail: (err) => {
        const message = (err && err.errMsg) || ''
        if (!message || message.indexOf('cancel') >= 0) return
        wx.showToast({ title: '无法打开相册，请在设置中允许访问', icon: 'none' })
      }
    })
  },

  loadWallpaper(url, label) {
    return this.applyWallpaper(url, label)
  },

  loadWallpaperInfo(info, label) {
    this.wallpaper = info
    const config = Object.assign({}, this.data.config, {
      wallpaper: Object.assign({}, this.data.config.wallpaper, {
        scale: 1,
        offsetX: 0,
        offsetY: 0
      })
    })
    this.setData({ config, wallpaperLabel: label })
    wx.setStorageSync(CONFIG_KEY, config)
    this.refreshSampledColor()
    this.drawPreview()
  },

  clearWallpaper() {
    this.wallpaper = null
    this.setData({ wallpaperLabel: '' })
    this.drawPreview()
  },

  refreshSampledColor() {
    let sampled = ''
    if (this.data.config.colors.auto && this.wallpaper) {
      sampled = engine.sampleColor(this.wallpaper) || ''
    }
    this.setData({ sampledColor: sampled })
  },

  onAutoColor(e) {
    this.update('colors.auto', Boolean(e.detail.value))
    this.refreshSampledColor()
    this.drawPreview()
  },

  resetAll() {
    wx.removeStorageSync(CONFIG_KEY)
    this.wallpaper = null
    this.foreground = null
    const fresh = engine.createDefaultConfig()
    this.setData({
      config: fresh,
      widgetText: (fresh.lock.widgets[0] || {}).text || '',
      wallpaperLabel: '',
      wallpaperUrl: '',
      sampledColor: ''
    })
    this.drawPreview()
    wx.showToast({ title: '已恢复默认', icon: 'none' })
  },

  saveImage() {
    if (this.data.saving) return
    this.ensureTemplate().then(() => this.doSaveImage())
  },

  doSaveImage() {
    const scale = Number(this.data.config.export.scale) || 1
    const size = engine.designSize(this.data.config.device)
    const width = Math.round(size.w * scale)
    const height = Math.round(size.h * scale)
    const off = wx.createOffscreenCanvas({ type: '2d', width, height })
    const offCtx = off.getContext('2d')
    engine.render(
      offCtx,
      this.data.config,
      { wallpaper: this.wallpaper || null, foreground: this.foreground || null, template: this.template || null },
      { w: width, h: height },
      this.renderDeps(),
      this.data.sampledColor || undefined
    )
    this.setData({ saving: true })
    const withQr = Boolean(this.data.config.export.withQr)
    const finishExport = () => {
      wx.canvasToTempFilePath({
        canvas: off,
        x: 0,
        y: 0,
        width,
        height,
        destWidth: width,
        destHeight: height,
        fileType: 'png',
        quality: 1,
        success: (res) => {
          this.exportTempFile(res.tempFilePath)
        },
        fail: (err) => {
          this.setData({ saving: false })
          wx.showToast({ title: (err && err.errMsg) || '导出失败', icon: 'none' })
        }
      })
    }
    if (!withQr) {
      finishExport()
      return
    }
    this.loadBrandCode().then((info) => {
      if (info) {
        this.brandCode = info
        this.drawBrandCode(offCtx, { w: width, h: height })
      }
      finishExport()
    })
  },

  exportTempFile(filePath) {
    const done = (ok, message) => {
      this.setData({ saving: false })
      wx.showToast({ title: message, icon: ok ? 'success' : 'none' })
      if (ok) {
        wx.previewImage({ urls: [filePath], fail: () => {} })
      }
    }
    wx.saveImageToPhotosAlbum({
      filePath,
      success: () => done(true, '已保存到相册'),
      fail: (err) => {
        const msg = (err && err.errMsg) || ''
        if (msg.includes('auth') || msg.includes('deny') || msg.includes('authorize')) {
          wx.showModal({
            title: '需要相册权限',
            content: '请在设置中允许保存图片到相册',
            confirmText: '去设置',
            success: (res) => {
              if (res.confirm) wx.openSetting()
              else done(false, '未保存')
            }
          })
          return
        }
        done(false, msg || '保存失败')
      }
    })
  }
})
