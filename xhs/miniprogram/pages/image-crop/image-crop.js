const RATIOS = { background: 750 / 480, avatar: 1 }
const OUTPUT_WIDTH = { background: 1440, avatar: 600 }
const MAX_ZOOM = 4

function touchPoint(touch) {
  return {
    x: Number(touch.x !== undefined ? touch.x : touch.clientX) || 0,
    y: Number(touch.y !== undefined ? touch.y : touch.clientY) || 0
  }
}

function distance(a, b) {
  const dx = a.x - b.x
  const dy = a.y - b.y
  return Math.sqrt(dx * dx + dy * dy)
}

Page({
  data: {
    title: '调整图片',
    tip: '',
    statusBar: 20,
    safeBottom: 0,
    frameW: 0,
    frameH: 0,
    loading: true,
    busy: false
  },

  onLoad(options) {
    this.type = options && options.type === 'avatar' ? 'avatar' : 'background'
    this.path = decodeURIComponent((options && options.path) || '')
    const sys = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
    let menu = null
    try {
      menu = wx.getMenuButtonBoundingClientRect ? wx.getMenuButtonBoundingClientRect() : null
    } catch (error) {
      menu = null
    }
    const statusBar = menu && menu.top ? menu.top : (sys.statusBarHeight || 20) + 8
    const barHeight = menu && menu.height ? menu.height : 44
    const rightInset = menu && menu.left ? Math.max(24, sys.windowWidth - menu.left + 10) : 24
    const ratio = RATIOS[this.type]
    const maxW = Math.min(sys.windowWidth - 48, (690 * sys.windowWidth) / 750)
    let frameW = Math.max(220, maxW)
    let frameH = frameW / ratio
    const maxH = sys.windowHeight - statusBar - 200
    if (frameH > maxH) {
      frameH = maxH
      frameW = frameH * ratio
    }
    this.outputW = OUTPUT_WIDTH[this.type]
    this.outputH = Math.round(this.outputW / ratio)
    this.setData({
      title: this.type === 'avatar' ? '调整头像' : '调整背景',
      tip: this.type === 'avatar' ? '头像将按正方形居中显示' : '背景将铺满个人页顶部',
      statusBar,
      barHeight,
      rightInset,
      safeBottom: sys.safeArea ? Math.max(0, sys.screenHeight - sys.safeArea.bottom) : 0,
      frameW,
      frameH
    })
    if (this.path) {
      this.initCanvas()
    } else {
      this.setData({ loading: false })
      wx.showToast({ title: '图片不存在', icon: 'none' })
    }
  },

  initCanvas() {
    const query = wx.createSelectorQuery()
    query.select('#cropCanvas').fields({ node: true, size: true }).exec((res) => {
      const item = res && res[0]
      if (!item || !item.node) {
        this.setData({ loading: false })
        wx.showToast({ title: '画布初始化失败', icon: 'none' })
        return
      }
      const canvas = item.node
      canvas.width = this.outputW
      canvas.height = this.outputH
      this.canvas = canvas
      this.ctx = canvas.getContext('2d')
      const image = canvas.createImage()
      image.onload = () => {
        this.image = image
        const W = this.data.frameW
        const H = this.data.frameH
        this.minScale = Math.max(W / image.width, H / image.height)
        this.scale = this.minScale
        this.tx = 0
        this.ty = 0
        this.setData({ loading: false })
        this.render()
      }
      image.onerror = () => {
        this.setData({ loading: false })
        wx.showToast({ title: '图片读取失败', icon: 'none' })
      }
      image.src = this.path
    })
  },

  render() {
    const ctx = this.ctx
    const image = this.image
    if (!ctx || !image) return
    const W = this.data.frameW
    const H = this.data.frameH
    const k = this.outputW / W
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, this.outputW, this.outputH)
    ctx.save()
    ctx.scale(k, k)
    const dw = image.width * this.scale
    const dh = image.height * this.scale
    ctx.drawImage(image, (W - dw) / 2 + this.tx, (H - dh) / 2 + this.ty, dw, dh)
    ctx.restore()
  },

  clampOffset() {
    const W = this.data.frameW
    const H = this.data.frameH
    const dw = this.image.width * this.scale
    const dh = this.image.height * this.scale
    const maxX = Math.max(0, (dw - W) / 2)
    const maxY = Math.max(0, (dh - H) / 2)
    this.tx = Math.max(-maxX, Math.min(maxX, this.tx))
    this.ty = Math.max(-maxY, Math.min(maxY, this.ty))
  },

  onTouchStart(event) {
    const touches = (event.touches || []).map(touchPoint)
    if (touches.length >= 2) {
      this.pinchStartDist = distance(touches[0], touches[1]) || 1
      this.pinchStartScale = this.scale
      this.pinchStartTx = this.tx
      this.pinchStartTy = this.ty
      this.pinchCenter = {
        x: (touches[0].x + touches[1].x) / 2,
        y: (touches[0].y + touches[1].y) / 2
      }
      this.dragStart = null
      return
    }
    if (touches.length === 1) {
      this.pinchStartDist = 0
      this.dragStart = {
        x: touches[0].x,
        y: touches[0].y,
        tx: this.tx,
        ty: this.ty
      }
    }
  },

  onTouchMove(event) {
    if (!this.image) return
    const touches = (event.touches || []).map(touchPoint)
    if (touches.length >= 2 && this.pinchStartDist) {
      const next = this.pinchStartScale * (distance(touches[0], touches[1]) / this.pinchStartDist)
      const scale = Math.max(this.minScale, Math.min(this.minScale * MAX_ZOOM, next))
      const W = this.data.frameW
      const H = this.data.frameH
      const center = this.pinchCenter
      const px = center.x - W / 2
      const py = center.y - H / 2
      const contentX = (px - this.pinchStartTx) / this.pinchStartScale
      const contentY = (py - this.pinchStartTy) / this.pinchStartScale
      this.scale = scale
      this.tx = px - contentX * scale
      this.ty = py - contentY * scale
      this.clampOffset()
      this.render()
      return
    }
    if (touches.length === 1 && this.dragStart) {
      this.tx = this.dragStart.tx + (touches[0].x - this.dragStart.x)
      this.ty = this.dragStart.ty + (touches[0].y - this.dragStart.y)
      this.clampOffset()
      this.render()
    }
  },

  onTouchEnd(event) {
    const touches = (event.touches || []).map(touchPoint)
    if (touches.length === 1) {
      this.pinchStartDist = 0
      this.dragStart = {
        x: touches[0].x,
        y: touches[0].y,
        tx: this.tx,
        ty: this.ty
      }
      return
    }
    this.dragStart = null
    if (!touches.length) this.pinchStartDist = 0
  },

  confirm() {
    if (this.data.busy || this.data.loading || !this.image) return
    this.setData({ busy: true })
    wx.canvasToTempFilePath({
      canvas: this.canvas,
      x: 0,
      y: 0,
      width: this.outputW,
      height: this.outputH,
      destWidth: this.outputW,
      destHeight: this.outputH,
      fileType: 'jpg',
      quality: 0.92,
      success: (res) => {
        const channel = this.getOpenerEventChannel && this.getOpenerEventChannel()
        if (channel && channel.emit) channel.emit('done', res.tempFilePath)
        wx.navigateBack()
      },
      fail: () => {
        this.setData({ busy: false })
        wx.showToast({ title: '生成图片失败', icon: 'none' })
      }
    })
  },

  cancel() {
    wx.navigateBack()
  }
})
