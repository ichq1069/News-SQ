const { fetchMedalWall, unlockFrame, equipFrame } = require('../../utils/api')
const theme = require('../../utils/theme')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const PREVIEW_LAYER_CENTER = 56
const PREVIEW_HOLE_RADIUS = 44
const PREVIEW_SIZE = 112
const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/

function hexToRgba(hex, alpha) {
  const raw = String(hex || '').trim()
  if (!HEX_COLOR_RE.test(raw)) return `rgba(148, 163, 184, ${alpha})`
  const r = parseInt(raw.slice(1, 3), 16)
  const g = parseInt(raw.slice(3, 5), 16)
  const b = parseInt(raw.slice(5, 7), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function frameStylePreview(style) {
  if (!style || typeof style !== 'object') return null
  const colors = (Array.isArray(style.colors) ? style.colors : []).filter((c) => HEX_COLOR_RE.test(String(c || '')))
  if (!colors.length) return null
  const width = Math.max(2, Math.min(20, Number(style.width) || 6))
  const glow = HEX_COLOR_RE.test(String(style.glow || '')) ? String(style.glow) : ''
  const glowBlur = Math.max(0, Math.min(80, Number(style.glow_blur) || 0))
  const glowAlpha = Number(style.glow_alpha)
  const alpha = (isNaN(glowAlpha) ? 55 : Math.max(0, Math.min(100, glowAlpha))) / 100
  const shadow = glow ? `box-shadow:0 0 ${Math.max(1, Math.round(glowBlur / 2))}rpx ${hexToRgba(glow, alpha)};` : ''
  const innerSize = Math.max(40, PREVIEW_SIZE - width * 2)
  const inner = `width:${innerSize}rpx;height:${innerSize}rpx;`
  const gradient = style.mode === 'gradient' && colors.length >= 2
  if (gradient) {
    const angle = Math.max(0, Math.min(360, Number(style.angle) || 135))
    return {
      wrap: `border:0;background:linear-gradient(${angle}deg, ${colors.join(', ')});${shadow}`,
      inner
    }
  }
  const dashed = style.dashed ? 'dashed' : 'solid'
  return {
    wrap: `border:${width}rpx ${dashed} ${colors[0]};${shadow}`,
    inner
  }
}

function framePreviewStyle(frame) {
  if (!frame || frame.kind !== 'image' || !frame.image_url) return ''
  const geometry = frame.image_geometry
  const hasGeometry = geometry && Number(geometry.width) > 0 && Number(geometry.height) > 0 && Number(geometry.r) > 0
  const width = hasGeometry ? Number(geometry.width) : 1
  const height = hasGeometry ? Number(geometry.height) : 1
  const cx = hasGeometry ? Number(geometry.cx) : width / 2
  const cy = hasGeometry ? Number(geometry.cy) : height / 2
  const radius = hasGeometry ? Number(geometry.r) : Math.min(width, height) * 0.38
  const scale = PREVIEW_HOLE_RADIUS / radius
  const left = PREVIEW_LAYER_CENTER - cx * scale
  const top = PREVIEW_LAYER_CENTER - cy * scale
  return `left:${left.toFixed(1)}rpx;top:${top.toFixed(1)}rpx;width:${(width * scale).toFixed(1)}rpx;height:${(height * scale).toFixed(1)}rpx;`
}

function decorateFrames(frames) {
  if (!Array.isArray(frames)) return []
  return frames.map((item) => {
    const preview = item && item.style ? frameStylePreview(item.style) : null
    const previewClass = !item
      ? ''
      : item.kind === 'image'
        ? 'frame-image'
        : preview
          ? 'frame-param'
          : String(item.css_class || '')
    return Object.assign({}, item, {
      preview_style: framePreviewStyle(item),
      preview_class: previewClass,
      preview_wrap_style: preview ? preview.wrap : '',
      preview_inner_style: preview ? preview.inner : ''
    })
  })
}

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    balance: 0,
    medals: [],
    frames: [],
    medalTotal: 0,
    medalUnlocked: 0,
    busy: false
  },

  onLoad() {
    this.load()
  },

  onShow() {
    if (!this.data.loading) this.load(true)
  },

  onPullDownRefresh() {
    this.load(true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  load(silent) {
    if (!silent) this.setData({ loading: true, error: '' })
    return fetchMedalWall()
      .then((data) => {
        this.setData({
          loading: false,
          error: '',
          balance: Number(data.balance || 0),
          medals: data.medals || [],
          frames: decorateFrames(data.frames || []),
          medalTotal: Number(data.medal_total || 0),
          medalUnlocked: Number(data.medal_unlocked || 0)
        })
        const app = getApp()
        if (app && app.globalData && app.globalData.profile) {
          const equipped = data.equipped_frame || null
          app.globalData.profile.avatar_frame = equipped
          app.globalData.profile.medal_count = Number(data.medal_unlocked || 0)
        }
      })
      .catch((error) => {
        if (silent) return
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  retry() {
    this.load()
  },

  onTapFrame(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    if (!id || this.data.busy) return
    const frame = this.data.frames.find((item) => Number(item.id) === id)
    if (!frame) return
    if (frame.equipped) {
      wx.showToast({ title: '正在使用该头像框', icon: 'none' })
      return
    }
    if (frame.owned) {
      this.applyEquip(id)
      return
    }
    if (frame.unlock_type === 'points') {
      const price = Number(frame.price_points || 0)
      if (this.data.balance < price) {
        wx.showToast({ title: '积分不足', icon: 'none' })
        return
      }
      wx.showModal({
        title: '兑换头像框',
        content: '将消耗 ' + price + ' 积分兑换「' + frame.name + '」，兑换后立即佩戴。',
        confirmText: '兑换',
        cancelText: '取消',
        success: (res) => {
          if (res.confirm) this.applyUnlock(id)
        }
      })
      return
    }
    if (frame.unlock_type === 'medal') {
      wx.showToast({ title: '解锁勋章「' + (frame.unlock_medal_name || '') + '」后可用', icon: 'none' })
      return
    }
    this.applyEquip(id)
  },

  applyUnlock(id) {
    this.setData({ busy: true })
    unlockFrame(id)
      .then((data) => {
        this.setData({ busy: false })
        this.applyPayload(data)
        wx.showToast({ title: '兑换成功', icon: 'success' })
      })
      .catch((error) => {
        this.setData({ busy: false })
        wx.showToast({ title: (error && error.message) || '兑换失败', icon: 'none' })
      })
  },

  applyEquip(id) {
    this.setData({ busy: true })
    equipFrame(id)
      .then((data) => {
        this.setData({ busy: false })
        this.applyPayload(data)
        wx.showToast({ title: '已佩戴', icon: 'success' })
      })
      .catch((error) => {
        this.setData({ busy: false })
        wx.showToast({ title: (error && error.message) || '佩戴失败', icon: 'none' })
      })
  },

  onTapRemoveFrame() {
    if (this.data.busy) return
    const equipped = this.data.frames.find((item) => item.equipped)
    if (!equipped) return
    this.setData({ busy: true })
    equipFrame(0)
      .then((data) => {
        this.setData({ busy: false })
        this.applyPayload(data)
        wx.showToast({ title: '已取消佩戴', icon: 'none' })
      })
      .catch((error) => {
        this.setData({ busy: false })
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
      })
  },

  applyPayload(data) {
    if (!data) return
    this.setData({
      balance: Number(data.balance || 0),
      frames: data.frames ? decorateFrames(data.frames) : this.data.frames,
      medals: data.medals || this.data.medals,
      medalTotal: Number(data.medal_total || this.data.medalTotal),
      medalUnlocked: Number(data.medal_unlocked || this.data.medalUnlocked)
    })
    const app = getApp()
    if (app && app.globalData && app.globalData.profile) {
      app.globalData.profile.avatar_frame = data.equipped_frame || null
      app.globalData.profile.medal_count = Number(data.medal_unlocked || 0)
    }
  }
})
