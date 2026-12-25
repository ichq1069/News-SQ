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

function emblemPreviewStyle(pos, size, color, bg) {
  const s = Math.max(14, Math.round(size * 0.72))
  const inner = Math.max(8, Math.round(s * 0.5))
  const offsets = {
    top: `left:50%;top:${-Math.round(s * 0.18)}rpx;transform:translateX(-50%);`,
    'top-right': `right:${-Math.round(s * 0.12)}rpx;top:${-Math.round(s * 0.12)}rpx;`,
    right: `right:${-Math.round(s * 0.18)}rpx;top:50%;transform:translateY(-50%);`,
    'bottom-right': `right:${-Math.round(s * 0.12)}rpx;bottom:${-Math.round(s * 0.12)}rpx;`,
    bottom: `left:50%;bottom:${-Math.round(s * 0.18)}rpx;transform:translateX(-50%);`,
    'bottom-left': `left:${-Math.round(s * 0.12)}rpx;bottom:${-Math.round(s * 0.12)}rpx;`,
    left: `left:${-Math.round(s * 0.18)}rpx;top:50%;transform:translateY(-50%);`,
    'top-left': `left:${-Math.round(s * 0.12)}rpx;top:${-Math.round(s * 0.12)}rpx;`
  }
  const posStyle = offsets[pos] || offsets['bottom-right']
  const badge = bg
    ? `width:${s}rpx;height:${s}rpx;border-radius:50%;background:${bg};color:${color};font-size:${inner}rpx;display:flex;align-items:center;justify-content:center;line-height:1;box-shadow:0 2rpx 8rpx rgba(0,0,0,0.25);`
    : `color:${color};font-size:${inner}rpx;line-height:1;text-shadow:0 2rpx 8rpx rgba(0,0,0,0.35);`
  return `${posStyle}${badge}`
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
  const animMap = { spin: 'frame-anim-spin', pulse: 'frame-anim-pulse', spin_pulse: 'frame-anim-spin-pulse' }
  const anim = animMap[style.anim] || ''
  const speed = Math.max(1, Math.min(20, Number(style.anim_speed) || 6))
  const animStyle = anim ? `animation-duration:${speed}s;` : ''
  let ring
  if (gradient) {
    const angle = Math.max(0, Math.min(360, Number(style.angle) || 135))
    ring = `background:linear-gradient(${angle}deg, ${colors.join(', ')});${shadow}${animStyle}`
  } else if (style.dashed) {
    ring = `border:${width}rpx dashed ${colors[0]};box-sizing:border-box;background:transparent;${shadow}${animStyle}`
  } else {
    ring = `background:${colors[0]};${shadow}${animStyle}`
  }
  const emblems = []
  const emblemText = String(style.emblem || '').trim()
  if (emblemText) {
    const size = Math.max(20, Math.min(60, Number(style.emblem_size) || 36))
    const color = HEX_COLOR_RE.test(String(style.emblem_color || '')) ? String(style.emblem_color) : '#ffffff'
    const bg = HEX_COLOR_RE.test(String(style.emblem_bg || '')) ? String(style.emblem_bg) : ''
    const positions = style.emblem_pos === 'all' ? ['top', 'right', 'bottom', 'left'] : [String(style.emblem_pos || 'bottom-right')]
    positions.forEach((pos) => emblems.push({ text: emblemText, style: emblemPreviewStyle(pos, size, color, bg) }))
  }
  return { ring, inner, anim, emblems }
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
      preview_wrap_style: preview ? 'border:0;background:transparent;box-shadow:none;position:relative;overflow:visible;' : '',
      preview_ring_style: preview ? preview.ring : '',
      preview_anim_class: preview ? preview.anim : '',
      preview_inner_style: preview ? preview.inner : '',
      preview_emblems: preview ? preview.emblems : []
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
