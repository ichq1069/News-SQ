const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/
const BASE_SIZE = 152
const SHEEN_BG = 'conic-gradient(from 205deg, rgba(255,255,255,0) 0deg, rgba(255,255,255,0.9) 30deg, rgba(255,255,255,0.18) 62deg, rgba(255,255,255,0) 100deg, rgba(255,255,255,0) 218deg, rgba(255,255,255,0.32) 248deg, rgba(255,255,255,0) 288deg)'

function hexToRgb(hex) {
  return [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)]
}

function hex2(value) {
  const text = Math.max(0, Math.min(255, Math.round(value))).toString(16)
  return text.length < 2 ? '0' + text : text
}

function mixHex(a, b, t) {
  const A = hexToRgb(a)
  const B = hexToRgb(b)
  return '#' + hex2(A[0] + (B[0] - A[0]) * t) + hex2(A[1] + (B[1] - A[1]) * t) + hex2(A[2] + (B[2] - A[2]) * t)
}

function lightenHex(color, t) {
  return mixHex(color, '#ffffff', t)
}

function darkenHex(color, t) {
  return mixHex(color, '#000000', t)
}

function hexToRgba(hex, alpha) {
  const raw = String(hex || '').trim()
  if (!HEX_COLOR_RE.test(raw)) return 'rgba(148, 163, 184, ' + alpha + ')'
  const rgb = hexToRgb(raw)
  return 'rgba(' + rgb[0] + ', ' + rgb[1] + ', ' + rgb[2] + ', ' + alpha + ')'
}

function metallicGradient(colors, angle) {
  if (colors.length === 1) return colors[0]
  const stops = []
  if (colors.length === 2) {
    stops.push(colors[0] + ' 0%')
    stops.push(lightenHex(colors[0], 0.55) + ' 16%')
    stops.push(colors[1] + ' 40%')
    stops.push(lightenHex(colors[1], 0.38) + ' 54%')
    stops.push(darkenHex(colors[0], 0.12) + ' 74%')
    stops.push(colors[0] + ' 100%')
  } else {
    stops.push(colors[0] + ' 0%')
    stops.push(lightenHex(colors[0], 0.5) + ' 12%')
    stops.push(colors[1] + ' 34%')
    stops.push(lightenHex(colors[1], 0.5) + ' 48%')
    stops.push(colors[2] + ' 68%')
    stops.push(lightenHex(colors[2], 0.35) + ' 82%')
    stops.push(colors[0] + ' 100%')
  }
  return 'linear-gradient(' + angle + 'deg, ' + stops.join(', ') + ')'
}

function emblemGradient(colors, angle) {
  if (colors.length === 1) {
    return 'linear-gradient(135deg, ' + darkenHex(colors[0], 0.18) + ', ' + darkenHex(colors[0], 0.42) + ')'
  }
  const dark = colors.map((color) => darkenHex(color, 0.34))
  if (dark.length === 2) {
    return 'linear-gradient(' + angle + 'deg, ' + dark[0] + ' 0%, ' + mixHex(dark[0], '#ffffff', 0.16) + ' 42%, ' + dark[1] + ' 100%)'
  }
  return 'linear-gradient(' + angle + 'deg, ' + dark[0] + ' 0%, ' + dark[1] + ' 52%, ' + dark[2] + ' 100%)'
}

function emblemStyleFor(pos, s, color, bgCss, k) {
  const offsets = {
    top: 'left:50%;top:' + (-Math.round(s * 0.4)) + 'rpx;transform:translateX(-50%);',
    'top-right': 'right:' + Math.round(s * 0.12) + 'rpx;top:' + Math.round(s * 0.12) + 'rpx;',
    right: 'right:' + (-Math.round(s * 0.4)) + 'rpx;top:50%;transform:translateY(-50%);',
    'bottom-right': 'right:' + Math.round(s * 0.12) + 'rpx;bottom:' + Math.round(s * 0.12) + 'rpx;',
    bottom: 'left:50%;bottom:' + (-Math.round(s * 0.4)) + 'rpx;transform:translateX(-50%);',
    'bottom-left': 'left:' + Math.round(s * 0.12) + 'rpx;bottom:' + Math.round(s * 0.12) + 'rpx;',
    left: 'left:' + (-Math.round(s * 0.4)) + 'rpx;top:50%;transform:translateY(-50%);',
    'top-left': 'left:' + Math.round(s * 0.12) + 'rpx;top:' + Math.round(s * 0.12) + 'rpx;'
  }
  const posStyle = offsets[pos] || offsets['bottom-right']
  const borderW = Math.max(1, Math.round(2 * k))
  const fontSize = Math.max(8, Math.round(s * 0.55))
  const shadowY = Math.max(1, Math.round(2 * k))
  const shadowBlur = Math.max(2, Math.round(8 * k))
  return 'width:' + s + 'rpx;height:' + s + 'rpx;border-radius:50%;background:' + bgCss + ';border:' + borderW + 'rpx solid rgba(255,255,255,0.92);color:' + color + ';font-size:' + fontSize + 'rpx;box-shadow:0 ' + shadowY + 'rpx ' + shadowBlur + 'rpx rgba(0,0,0,0.32);text-shadow:0 1rpx ' + Math.max(1, Math.round(2 * k)) + 'rpx rgba(0,0,0,0.3);' + posStyle
}

function frameStyleParts(style, baseSize) {
  const size = Number(baseSize) > 0 ? Number(baseSize) : BASE_SIZE
  const k = size / BASE_SIZE
  const empty = { ring: '', sheen: '', glow: '', slot: '', inner: '', anim: '', glowAnim: '', emblems: [] }
  if (!style || typeof style !== 'object') return empty
  const colors = (Array.isArray(style.colors) ? style.colors : []).filter((c) => HEX_COLOR_RE.test(String(c || '')))
  if (!colors.length) return empty
  const width = Math.max(2, Math.min(20, Number(style.width) || 6))
  const widthRpx = Math.max(1, Math.round(width * k))
  const glow = HEX_COLOR_RE.test(String(style.glow || '')) ? String(style.glow) : ''
  const glowBlur = Math.max(0, Math.min(80, Number(style.glow_blur) || 0))
  const glowAlphaRaw = Number(style.glow_alpha)
  const glowAlpha = isNaN(glowAlphaRaw) ? 0.55 : Math.max(0, Math.min(100, glowAlphaRaw)) / 100
  const animRaw = String(style.anim || '')
  const anim = ['spin', 'pulse', 'spin_pulse'].indexOf(animRaw) >= 0 ? animRaw : 'none'
  const speed = Math.max(1, Math.min(20, Number(style.anim_speed) || 6))
  const wantsSpin = anim === 'spin' || anim === 'spin_pulse'
  const wantsPulse = anim === 'pulse' || anim === 'spin_pulse'
  let glowColor = glow
  let blur = glowBlur
  let alpha = glowAlpha
  if (wantsPulse) {
    if (!glowColor) glowColor = colors[0]
    if (!blur) blur = 24
    if (isNaN(glowAlphaRaw)) alpha = 0.36
  }
  let glowCss = ''
  if (glowColor && blur > 0) {
    glowCss = 'box-shadow:0 0 ' + Math.max(1, Math.round(blur * 0.55 * k)) + 'rpx ' + hexToRgba(glowColor, Math.min(1, alpha * 0.85))
      + ', 0 0 ' + Math.max(2, Math.round(blur * 1.35 * k)) + 'rpx ' + hexToRgba(glowColor, Math.min(1, alpha * 0.45)) + ';'
      + (wantsPulse ? 'animation-duration:' + speed + 's;' : '')
  }
  const gradient = style.mode === 'gradient' && colors.length >= 2
  const angle = Math.max(0, Math.min(360, Number(style.angle) || 135))
  const insetShadow = 'inset 0 0 0 ' + Math.max(1, Math.round(1.5 * k)) + 'rpx rgba(255,255,255,0.38), inset 0 -'
    + Math.max(1, Math.round(4 * k)) + 'rpx ' + Math.max(2, Math.round(9 * k)) + 'rpx rgba(0,0,0,0.20), 0 '
    + Math.round(2 * k) + 'rpx ' + Math.max(1, Math.round(6 * k)) + 'rpx rgba(15,23,42,0.22)'
  const duration = wantsSpin ? 'animation-duration:' + speed + 's;' : ''
  let ring = ''
  let sheen = ''
  if (style.dashed) {
    ring = 'border:' + Math.max(1, Math.round(width * k)) + 'rpx dashed ' + colors[0] + ';box-sizing:border-box;background:transparent;'
  } else if (gradient) {
    ring = 'background:' + metallicGradient(colors, angle) + ';box-shadow:' + insetShadow + ';' + duration
    sheen = 'background:' + SHEEN_BG + ';'
  } else {
    ring = 'background:' + colors[0] + ';box-shadow:' + insetShadow + ';' + duration
    sheen = 'background:' + SHEEN_BG + ';'
  }
  const innerSize = Math.max(8, size - widthRpx * 2)
  const slot = 'top:' + widthRpx + 'rpx;left:' + widthRpx + 'rpx;'
  const inner = 'width:' + innerSize + 'rpx;height:' + innerSize + 'rpx;border:'
    + Math.max(1, Math.round(2 * k)) + 'rpx solid rgba(255,255,255,0.92);box-sizing:border-box;'
  const emblems = []
  const emblemText = String(style.emblem || '').trim()
  if (emblemText) {
    const baseEmblem = Math.max(20, Math.min(60, Number(style.emblem_size) || 36))
    const s = Math.max(10, Math.round(baseEmblem * k))
    const color = HEX_COLOR_RE.test(String(style.emblem_color || '')) ? String(style.emblem_color) : '#ffffff'
    const customBg = HEX_COLOR_RE.test(String(style.emblem_bg || '')) ? String(style.emblem_bg) : ''
    const bgCss = customBg || (gradient ? emblemGradient(colors, angle) : emblemGradient([colors[0]], angle))
    const positions = style.emblem_pos === 'all' ? ['top', 'right', 'bottom', 'left'] : [String(style.emblem_pos || 'bottom-right')]
    positions.forEach((pos) => emblems.push({
      text: emblemText,
      style: emblemStyleFor(pos, s, color, bgCss, k)
    }))
  }
  const ringAnim = wantsSpin ? (anim === 'spin_pulse' ? 'frame-anim-spin-pulse' : 'frame-anim-spin') : ''
  const glowAnim = wantsPulse && glowCss ? 'frame-anim-pulse' : ''
  return { ring, sheen, glow: glowCss, slot, inner, anim: ringAnim, glowAnim, emblems }
}

module.exports = {
  frameStyleParts,
  hexToRgba,
  SHEEN_BG
}
