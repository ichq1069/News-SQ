const { request, subscribe, resetSubscribe, fetchNoticeUnread, fetchComebackSubscribe, createAppLoginQrcode } = require('../../utils/api')
const heroBackground = require('../../utils/hero-background')
const { appId, version } = require('../../config')
const theme = require('../../utils/theme')
const notifyBindings = require('../../utils/notify-bindings')
const prefetch = require('../../utils/prefetch')
const { applyShareMenu, copyPageLink: copyPageLinkAction } = require('../../utils/share')
const {
  decorateAlbums,
  attachBlockAlbums,
  normalizeComponents,
  resolveTheme,
  updateActiveTab,
  fetchPageVersion,
  trackDiyEvent
} = require('../../utils/diy-page')
const {
  readHistory,
  clearHistory,
  readFavorites
} = require('../../utils/library')

const FRAME_LAYER_CENTER = 100
const FRAME_HOLE_RADIUS = 76
const AVATAR_WRAP_SIZE = 152
const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/

function hexToRgba(hex, alpha) {
  const raw = String(hex || '').trim()
  if (!HEX_COLOR_RE.test(raw)) return `rgba(148, 163, 184, ${alpha})`
  const r = parseInt(raw.slice(1, 3), 16)
  const g = parseInt(raw.slice(3, 5), 16)
  const b = parseInt(raw.slice(5, 7), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function emblemStyleFor(pos, size, color, bg, scale) {
  const k = scale || 1
  const s = Math.max(14, Math.round(size * k))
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

function frameStyleParts(style) {
  const empty = { ring: '', inner: '', anim: '', emblems: [] }
  if (!style || typeof style !== 'object') return empty
  const colors = (Array.isArray(style.colors) ? style.colors : []).filter((c) => HEX_COLOR_RE.test(String(c || '')))
  if (!colors.length) return empty
  const width = Math.max(2, Math.min(20, Number(style.width) || 6))
  const glow = HEX_COLOR_RE.test(String(style.glow || '')) ? String(style.glow) : ''
  const glowBlur = Math.max(0, Math.min(80, Number(style.glow_blur) || 0))
  const glowAlpha = Number(style.glow_alpha)
  const alpha = (isNaN(glowAlpha) ? 55 : Math.max(0, Math.min(100, glowAlpha))) / 100
  const shadow = glow ? `box-shadow:0 0 ${glowBlur}rpx ${hexToRgba(glow, alpha)};` : ''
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
  const innerSize = AVATAR_WRAP_SIZE - width * 2
  const inner = `top:${width}rpx;left:${width}rpx;width:${innerSize}rpx;height:${innerSize}rpx;`
  const emblems = []
  const emblemText = String(style.emblem || '').trim()
  if (emblemText) {
    const size = Math.max(20, Math.min(60, Number(style.emblem_size) || 36))
    const color = HEX_COLOR_RE.test(String(style.emblem_color || '')) ? String(style.emblem_color) : '#ffffff'
    const bg = HEX_COLOR_RE.test(String(style.emblem_bg || '')) ? String(style.emblem_bg) : ''
    const positions = style.emblem_pos === 'all' ? ['top', 'right', 'bottom', 'left'] : [String(style.emblem_pos || 'bottom-right')]
    positions.forEach((pos) => emblems.push({ text: emblemText, style: emblemStyleFor(pos, size, color, bg, 1) }))
  }
  return { ring, inner, anim, emblems }
}

function frameImageStyle(image, geometry) {
  if (!image) return ''
  const hasGeometry = geometry && Number(geometry.width) > 0 && Number(geometry.height) > 0 && Number(geometry.r) > 0
  const width = hasGeometry ? Number(geometry.width) : 1
  const height = hasGeometry ? Number(geometry.height) : 1
  const cx = hasGeometry ? Number(geometry.cx) : width / 2
  const cy = hasGeometry ? Number(geometry.cy) : height / 2
  const radius = hasGeometry ? Number(geometry.r) : Math.min(width, height) * 0.38
  const scale = FRAME_HOLE_RADIUS / radius
  const left = FRAME_LAYER_CENTER - cx * scale
  const top = FRAME_LAYER_CENTER - cy * scale
  return `left:${left.toFixed(1)}rpx;top:${top.toFixed(1)}rpx;width:${(width * scale).toFixed(1)}rpx;height:${(height * scale).toFixed(1)}rpx;`
}

function frameParts(frame) {
  const empty = { css: '', image: '', style: '', ring: '', inner: '', anim: '', emblems: [] }
  if (!frame) return empty
  if (frame.kind === 'image') {
    const image = String(frame.image_url || '')
    return { css: '', image, style: frameImageStyle(image, frame.image_geometry), ring: '', inner: '', anim: '', emblems: [] }
  }
  if (frame.style) {
    const parts = frameStyleParts(frame.style)
    if (parts.ring) {
      return { css: '', image: '', style: '', ring: parts.ring, inner: parts.inner, anim: parts.anim, emblems: parts.emblems }
    }
  }
  const cls = String(frame.css_class || '')
  return { css: /^frame-[a-z0-9-]+$/.test(cls) ? cls : '', image: '', style: '', ring: '', inner: '', anim: '', emblems: [] }
}

function applyReviewMinimalSections(sections) {
  sections.hero = true
  sections.stats = false
  sections.points = false
  sections.diy = false
  sections.functions = false
  sections.notify = false
  sections.settings = true
  return sections
}

function selectNotifyTemplate(result) {
  const templates = (result && result.notification_templates) || {}
  const order = [templates.album, templates.access, templates.review]
  for (let index = 0; index < order.length; index += 1) {
    if (order[index]) return order[index]
  }
  return (result && result.review_template_id) || ''
}

function notifyLabelFor(result) {
  const templates = (result && result.notification_templates) || {}
  if (templates.album) return '相册更新提醒'
  if (templates.access) return '相册访问提醒'
  if (templates.review) return '审核结果通知'
  return '订阅通知'
}

function formatPointTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function decoratePointLogs(logs) {
  if (!Array.isArray(logs)) return []
  return logs.map((item) =>
    Object.assign({}, item, {
      display_delta: `${Number(item.delta) > 0 ? '+' : ''}${Number(item.delta) || 0}`,
      display_time: formatPointTime(item.created_at)
    })
  )
}

function withIndex(items) {
  if (!Array.isArray(items)) return []
  return items.map((item, index) =>
    Object.assign({}, item, {
      no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
    })
  )
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    officialBound: false,
    unionidBound: false,
    officialUnsubscribed: false,
    officialFollowName: '',
    loading: true,
    error: '',
    birthDays: 0,
    createdAt: '',
    groups: [],
    groupLabel: '',
    badge: '',
    privilegeLabel: '',
    albums: [],
    unlockedCount: 0,
    searchableCount: 0,
    favorites: [],
    history: [],
    templates: [],
    notifyLabel: '订阅通知',
    notifyEnabled: false,
    notifyBusy: false,
    nickname: '',
    avatarUrl: '',
    backgroundUrl: '',
    heroGradientStyle: '',
    avatarText: '微',
    avatarFrameClass: '',
    avatarFrameImage: '',
    avatarFrameStyle: '',
    avatarFrameRing: '',
    avatarFrameAnim: '',
    avatarFrameInnerStyle: '',
    avatarFrameEmblems: [],
    avatarBadgeText: '',
    birthOpen: false,
    points: 0,
    pointStreak: 0,
    pointTotal: 0,
    pointLogs: [],
    todayChecked: false,
    profileUid: '',
    themeMode: 'auto',
    themeLabel: '跟随系统',
    themeClass: theme.initialClass(),
    consentQuota: 0,
    consentCount: 0,
    resetBusy: false,
    noticeUnread: 0,
    officialUrl: '',
    officialHint: '',
    searchKeyword: '',
    diyComponents: [],
    diyPageVersion: 0,
    sections: {},
    shareEnabled: true,
    copyLinkBusy: false,
    isReviewer: false,
    appVersion: version || ''
  },

  onLoad() {
    this.applyTheme()
    this.applyMineCache()
    this.applyDiyCache()
  },

  onShow() {
    this.applyTheme()
    applyShareMenu(this.data.shareEnabled !== false)
    this.syncTabBar()
    this.loadNoticeUnread()
    this.applyMineCache()
    this.syncProfileFromGlobal()
    this.applyDiyCache()
    const hasContent =
      (this.data.albums && this.data.albums.length) ||
      (this.data.pointLogs && this.data.pointLogs.length) ||
      (this.data.diyComponents && this.data.diyComponents.length)
    this.checkDiyVersion()
    if (this._refreshAfterRebind) {
      this._refreshAfterRebind = false
      this.load({ silent: true })
      return
    }
    if (hasContent && this._lastLoadAt && Date.now() - this._lastLoadAt < 15000) return
    this.load({ silent: !!hasContent })
  },

  onUnload() {},

  startDiyVersionPolling() {},

  stopDiyVersionPolling() {},

  onHide() {
    this.stopDiyVersionPolling()
  },

  onUnload() {
    this.stopDiyVersionPolling()
  },

  startDiyVersionPolling() {
    if (this._diyVersionTimer) return
    this._diyVersionTimer = setInterval(() => this.checkDiyVersion(), 20000)
  },

  stopDiyVersionPolling() {
    if (!this._diyVersionTimer) return
    clearInterval(this._diyVersionTimer)
    this._diyVersionTimer = null
  },

  checkDiyVersion() {
    if (this._diyVersionChecking) return
    if (this._lastDiyVersionCheckAt && Date.now() - this._lastDiyVersionCheckAt < 5000) return
    this._diyVersionChecking = true
    this._lastDiyVersionCheckAt = Date.now()
    fetchPageVersion('mine')
      .then((result) => {
        const remoteVersion = Number((result && result.version) || 0)
        const renderedVersion = Number(this.data.diyPageVersion || 0)
        if (remoteVersion === renderedVersion) return
        trackDiyEvent('mine', 'version_check', '')
        return this.loadDiy()
      })
      .catch(() => {})
      .then(() => {
        this._diyVersionChecking = false
      })
  },

  applyMineCache() {
    let cached = null
    try {
      cached = wx.getStorageSync('mine_snapshot_v1')
    } catch (error) {
      cached = null
    }
    if (!cached) return
    const patch = { loading: false }
    if (cached.profile && !this.data.nickname) {
      this.applyProfile(cached.profile)
    }
    if (Array.isArray(cached.albums)) {
      patch.albums = cached.albums
      patch.unlockedCount = cached.unlockedCount || 0
      patch.searchableCount = cached.searchableCount || 0
    }
    if (cached.points !== undefined) {
      patch.points = cached.points
      patch.pointStreak = cached.pointStreak || 0
      patch.pointTotal = cached.pointTotal || 0
      patch.todayChecked = Boolean(cached.todayChecked)
      patch.pointLogs = cached.pointLogs || []
    }
    if (cached.unionidBound !== undefined) patch.unionidBound = Boolean(cached.unionidBound)
    this.setData(patch)
  },

  saveMineCache() {
    try {
      wx.setStorageSync('mine_snapshot_v1', {
        profile: {
          nickname: this.data.nickname,
          avatar_url: this.data.avatarUrl,
          background_url: this.data.backgroundUrl,
          uid: this.data.profileUid
        },
        albums: this.data.albums || [],
        unlockedCount: this.data.unlockedCount || 0,
        searchableCount: this.data.searchableCount || 0,
        unionidBound: Boolean(this.data.unionidBound),
        points: this.data.points || 0,
        pointStreak: this.data.pointStreak || 0,
        pointTotal: this.data.pointTotal || 0,
        todayChecked: Boolean(this.data.todayChecked),
        pointLogs: this.data.pointLogs || [],
        ts: Date.now()
      })
    } catch (error) {
      // 缓存失败不影响页面
    }
  },

  applyTheme() {
    const mode = theme.readMode()
    const resolved = theme.apply(mode)
    const dark = resolved === 'dark'
    this.setData({
      themeMode: mode,
      themeLabel: theme.label(mode),
      themeClass: dark ? 'theme-dark' : 'theme-light',
      heroGradientStyle: heroBackground.styleFor(dark)
    })
  },

  cycleTheme() {
    const next = theme.nextMode(this.data.themeMode)
    const resolved = theme.setMode(next)
    this.setData({
      themeMode: next,
      themeLabel: theme.label(next),
      themeClass: resolved === 'dark' ? 'theme-dark' : 'theme-light'
    })
    wx.showToast({ title: theme.label(next), icon: 'none' })
  },

  applyConsents(consents) {
    const list = Array.isArray(consents) ? consents : []
    const accepted = list.filter((item) => item && item.status === 'accept')
    const quota = accepted.reduce((sum, item) => sum + Number(item.quota || 0), 0)
    this.setData({ consentQuota: quota, consentCount: accepted.length })
  },

  syncTabBar() {
    if (typeof this.getTabBar !== 'function') return
    const tabBar = this.getTabBar()
    if (!tabBar) return
    const list = tabBar.data.list || []
    let index = -1
    for (let i = 0; i < list.length; i += 1) {
      if (list[i].type === 'mine' || String(list[i].page_path || '').indexOf('pages/mine') === 0) {
        index = i
        break
      }
    }
    if (index < 0) index = 1
    tabBar.setData({ selected: index })
  },

  onPullDownRefresh() {
    this.load().then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  refreshLocal() {
    this.setData({
      favorites: withIndex(readFavorites()),
      history: withIndex(readHistory())
    })
  },

  syncProfileFromGlobal() {
    const profile = (getApp().globalData && getApp().globalData.profile) || {}
    const patch = {}
    if (profile.nickname !== undefined && profile.nickname !== this.data.nickname) {
      patch.nickname = profile.nickname
      patch.avatarText = profile.nickname ? profile.nickname.slice(0, 1) : '微'
    }
    if (profile.avatar_url !== undefined && profile.avatar_url !== this.data.avatarUrl) {
      patch.avatarUrl = profile.avatar_url
    }
    if (profile.background_url !== undefined && profile.background_url !== this.data.backgroundUrl) {
      patch.backgroundUrl = profile.background_url
    }
    if (profile.avatar_frame !== undefined) {
      const parts = frameParts(profile.avatar_frame)
      if (parts.css !== this.data.avatarFrameClass) patch.avatarFrameClass = parts.css
      if (parts.image !== this.data.avatarFrameImage) patch.avatarFrameImage = parts.image
      if (parts.style !== this.data.avatarFrameStyle) patch.avatarFrameStyle = parts.style
      if (parts.ring !== this.data.avatarFrameRing) patch.avatarFrameRing = parts.ring
      if (parts.anim !== this.data.avatarFrameAnim) patch.avatarFrameAnim = parts.anim
      if (parts.inner !== this.data.avatarFrameInnerStyle) patch.avatarFrameInnerStyle = parts.inner
      if (JSON.stringify(parts.emblems) !== JSON.stringify(this.data.avatarFrameEmblems || [])) {
        patch.avatarFrameEmblems = parts.emblems
      }
    }
    if (Object.keys(patch).length) this.setData(patch)
  },

  applyProfile(profile) {
    if (!profile) return
    const nickname = profile.nickname || ''
    const avatarUrl = profile.avatar_url || ''
    const backgroundUrl = profile.background_url || ''
    const avatarFrame = profile.avatar_frame || null
    const frame = frameParts(avatarFrame)
    getApp().globalData.profile = {
      nickname,
      avatar_url: avatarUrl,
      background_url: backgroundUrl,
      uid: profile.uid || '',
      avatar_frame: avatarFrame,
      medal_count: Number(profile.medal_count || 0)
    }
    const groups = Array.isArray(profile.groups) ? profile.groups : []
    const privileges = profile.privileges || {}
    const parts = []
    if (privileges.skip_ad) parts.push('免广告解锁')
    if (Number(privileges.daily_extra || 0) > 0) parts.push(`每日额外 ${Number(privileges.daily_extra)} 次`)
    if (Number(privileges.point_multiplier || 1) > 1) parts.push(`积分 ×${Number(privileges.point_multiplier)}`)
    const groupLabel = groups
      .map((item) => (item && item.expires_at ? `${item.name}（至 ${item.expires_at.slice(0, 10)}）` : (item && item.name) || ''))
      .filter(Boolean)
      .join(' · ')
    const activeGroup = profile.active_group || groups.find((item) => item && item.active) || null
    const activeGroupName = (activeGroup && activeGroup.name) || ''
    const activeGroupLabel = activeGroupName
      ? `${activeGroupName}${groups.length > 1 ? ` · 另有 ${groups.length - 1} 组` : ''}`
      : (groupLabel ? groupLabel : '')
    const follows = Array.isArray(profile.official_follow) ? profile.official_follow : []
    const subscribed = follows.filter((item) => item && item.subscribed)
    const unsubscribed = follows.filter((item) => item && item.subscribed === false)
    const followNameSource = (unsubscribed[0] || subscribed[0] || null)
    const followPatch = {}
    if (follows.length) {
      followPatch.unionidBound = subscribed.length > 0
      followPatch.officialBound = subscribed.length > 0
    }
    this.setData(Object.assign({
      nickname,
      avatarUrl,
      backgroundUrl,
      avatarText: nickname ? nickname.slice(0, 1) : '微',
      avatarFrameClass: frame.css,
      avatarFrameImage: frame.image,
      avatarFrameStyle: frame.style,
      avatarFrameRing: frame.ring,
      avatarFrameAnim: frame.anim,
      avatarFrameInnerStyle: frame.inner,
      avatarFrameEmblems: frame.emblems,
      officialUnsubscribed: unsubscribed.length > 0,
      officialFollowName: (followNameSource && followNameSource.name) || '',
      profileUid: profile.uid || this.data.profileUid,
      birthDays: Number(profile.birth_days || 0),
      createdAt: profile.created_at || '',
      groups,
      groupLabel,
      activeGroupName,
      activeGroupLabel,
      badge: String(privileges.badge || ''),
      privilegeLabel: parts.join(' · ')
    }, followPatch))
  },

  showBirthInfo() {
    this.setData({ birthOpen: true })
  },

  closeBirthInfo() {
    this.setData({ birthOpen: false })
  },

  noop() {},

  openProfilePage() {
    wx.navigateTo({ url: '/pages/profile/profile' })
  },

  chooseHeroBackground() {
    wx.navigateTo({ url: '/pages/hero-background/hero-background' })
  },

  openOfficialRebind() {
    this._refreshAfterRebind = true
    wx.navigateTo({ url: '/pages/settings/settings?bind=1' })
  },

  applyDiyCache() {
    try {
      const cached = wx.getStorageSync('diy_page_v1_mine')
      if (!cached || !cached.config) return
      const profile = (getApp().globalData && getApp().globalData.profile) || {}
      const viewer = profile.uid || ''
      if (String(cached.viewer || '') !== String(viewer)) return
      const diyTheme = resolveTheme(cached.config.theme)
      const components = normalizeComponents(cached.config.components || [], diyTheme, 0)
      const albums = decorateAlbums(this.data.albums || [])
      const sections = Object.assign({}, cached.config.sections || {})
      if (cached.isReview) {
        applyReviewMinimalSections(sections)
      }
      const shareEnabled = cached.config.share_enabled !== false
      const patch = { sections, shareEnabled, diyPageVersion: Number(cached.version || 0) }
      applyShareMenu(shareEnabled)
      if (components.length && !(this.data.diyComponents && this.data.diyComponents.length)) {
        patch.diyComponents = attachBlockAlbums(components, albums)
      } else if (components.length) {
        patch.diyComponents = attachBlockAlbums(this.data.diyComponents, albums)
      }
      this.setData(patch)
    } catch (error) {
      // 缓存异常时回退到网络加载
    }
  },

  loadDiy() {
    if (this._diyLoading) return Promise.resolve()
    this._diyLoading = true
    return getApp()
      .whenReady()
      .then(() =>
        request('/page', {
          data: { page_key: 'mine', app_id: appId, client_version: version }
        })
      )
      .then((page) => {
        const config = (page && page.config) || {}
        const remoteVersion = Number((page && page.version) || 0)
        const renderedVersion = Number(this.data.diyPageVersion || 0)
        const remoteHash = String((page && page.config_hash) || '')
        const hashChanged = !!remoteHash && remoteHash !== String(this.data.diyConfigHash || '')
        const albums = decorateAlbums(this.data.albums || [])
        const sections = Object.assign({}, config.sections || {})
        if (page && page.is_review) {
          applyReviewMinimalSections(sections)
        }
        const hasContent = !!(this.data.diyComponents && this.data.diyComponents.length)
        const versionChanged = hasContent && remoteVersion !== renderedVersion
        const shareEnabled = config.share_enabled !== false
        applyShareMenu(shareEnabled)
        if (!hasContent || versionChanged || hashChanged) {
          const diyTheme = resolveTheme(config.theme)
          const components = normalizeComponents(config.components || [], diyTheme, 0)
          this.setData({
            diyComponents: components.length ? attachBlockAlbums(components, albums) : [],
            diyPageVersion: remoteVersion,
            diyConfigHash: remoteHash,
            sections,
            shareEnabled
          })
          if (components.length) prefetch.prefetchAccesses(this.data.albums || [])
        } else {
          this.setData({
            diyComponents: attachBlockAlbums(this.data.diyComponents, albums),
            diyPageVersion: remoteVersion,
            diyConfigHash: remoteHash,
            sections,
            shareEnabled
          })
        }
        try {
          const profile = (getApp().globalData && getApp().globalData.profile) || {}
          wx.setStorageSync('diy_page_v1_mine', {
            config,
            version: remoteVersion,
            config_hash: remoteHash,
            viewer: String(profile.uid || ''),
            isReview: !!(page && page.is_review),
            ts: Date.now()
          })
        } catch (error) {
          // 缓存失败不影响页面
        }
        if (versionChanged) this.showDiyUpdateNotice()
      })
      .catch(() => {
        if (!this.data.diyComponents || !this.data.diyComponents.length) {
          this.setData({ diyComponents: [] })
        }
      })
      .then(() => {
        this._diyLoading = false
      })
  },

  showDiyUpdateNotice() {
    wx.showModal({
      title: '我的页面已更新',
      content: '已同步最新装修内容。若显示异常，可点击「立即刷新」重新加载。',
      confirmText: '立即刷新',
      cancelText: '知道了',
      success: (res) => {
        if (res.confirm) this.loadDiy()
      }
    })
  },

  switchDiyTab(event) {
    const dataset = event.currentTarget.dataset || {}
    const blockId = String(dataset.id || '')
    const tabIndex = Number(dataset.index || 0)
    if (!blockId) return
    this.setData({ diyComponents: updateActiveTab(this.data.diyComponents, blockId, tabIndex) })
  },

  handleLink(event) {
    const link = String(event.currentTarget.dataset.link || '').trim()
    if (!link) return
    if (link.indexOf('album:') === 0) {
      const bindingId = Number(link.slice(6))
      if (!bindingId) return
      const album = this.findAlbum(bindingId)
      if (album && !album.unlocked) {
        wx.navigateTo({
          url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${encodeURIComponent(album.album_name || '')}`
        })
        return
      }
      this.enterAlbum(bindingId)
      return
    }
    if (link.indexOf('note:') === 0) {
      const noteId = Number(link.slice(5))
      if (noteId) wx.navigateTo({ url: `/pages/note/note?id=${noteId}` })
      return
    }
    if (link.indexOf('/pages/') === 0 || link.indexOf('pages/') === 0) {
      wx.navigateTo({ url: link.charAt(0) === '/' ? link : `/${link}` })
      return
    }
    wx.setClipboardData({
      data: link,
      success: () => wx.showToast({ title: '链接已复制', icon: 'none' })
    })
  },

  handleTap(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    if (item.unlocked) {
      this.enterAlbum(item.id)
      return
    }
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${item.id}&name=${encodeURIComponent(item.album_name || '')}`
    })
  },

  enterAlbum(bindingId) {
    prefetch.prefetchAccess(bindingId).catch(() => null)
    prefetch.prefetchAlbumFirstPage(bindingId, getApp().globalData.entryScene).catch(() => null)
    wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}` })
  },

  handleService(event) {
    const key = event.currentTarget.dataset.key
    if (key === 'search') {
      wx.navigateTo({ url: '/pages/search/search' })
    } else if (key === 'privacy') {
      this.openPrivacy()
    } else if (key === 'about') {
      wx.navigateTo({ url: '/pages/about/about' })
    } else if (key === 'redeem') {
      wx.navigateTo({ url: '/pages/redeem/redeem' })
    } else if (key === 'copy') {
      this.copyPageLink()
    } else if (key === 'pickup') {
      wx.navigateTo({ url: '/pages/pickup/pickup' })
    }
  },

  copyPageLink() {
    if (this.data.shareEnabled === false || this.data.copyLinkBusy) return
    this.setData({ copyLinkBusy: true })
    copyPageLinkAction('mine', 'pages/mine/mine').then(() => {
      this.setData({ copyLinkBusy: false })
    })
  },

  onSearchInput(event) {
    this.setData({ searchKeyword: (event.detail && event.detail.value) || '' })
  },

  submitSearch() {
    const keyword = String(this.data.searchKeyword || '').trim()
    wx.navigateTo({ url: `/pages/search/search${keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''}` })
  },

  openProfile() {
    wx.pageScrollTo({ scrollTop: 0, duration: 200 })
  },

  load(options) {
    const opts = options || {}
    if (opts.silent) {
      this.setData({ error: '' })
    } else {
      this.setData({ loading: true, error: '' })
    }
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const notifyTemplate = selectNotifyTemplate(loginResult)
        this.applyProfile(loginResult.profile)
        this.setData({
          templates: notifyTemplate ? [notifyTemplate] : [],
          notifyLabel: notifyLabelFor(loginResult),
          unionidBound: Boolean(loginResult.unionid_bound),
          officialBound: Boolean(loginResult.unionid_bound)
        })
        this.applyConsents(loginResult.subscribe_consents)
        return request('/status')
      })
      .then((data) => {
        const albums = data.albums || []
        const notifyTemplate = selectNotifyTemplate(data)
        if (data.profile) this.applyProfile(data.profile)
        this.setData({
          albums,
          unlockedCount: albums.filter((item) => item.unlocked).length,
          searchableCount: albums.filter((item) => item.searchable !== false).length,
          unionidBound: Boolean(data.unionid_bound),
          officialBound: Boolean(data.unionid_bound) || this.data.officialBound,
          isReviewer: Boolean(data.is_reviewer),
          templates: notifyTemplate ? [notifyTemplate] : [],
          notifyLabel: notifyLabelFor(data),
          loading: false
        })
        this.loadDiy()
        return request('/points').catch(() => null)
      })
      .then((points) => {
        if (!points) return
        this.setData({
          points: points.balance || 0,
          pointStreak: points.streak || 0,
          pointTotal: points.total_earned || 0,
          todayChecked: Boolean(points.today_checked),
          pointLogs: decoratePointLogs(points.logs)
        })
        this.saveMineCache()
      })
      .catch((error) => {
        const hasCache = Boolean(
          (this.data.albums && this.data.albums.length) ||
            this.data.nickname ||
            this.data.profileUid
        )
        if (hasCache) {
          this.setData({ loading: false, error: '' })
          wx.showToast({ title: error.message || '网络波动，已显示缓存', icon: 'none' })
          return
        }
        this.setData({
          loading: false,
          error: error.message || '加载失败'
        })
      })
      .then(() => {
        this._lastLoadAt = Date.now()
        this.saveMineCache()
      })
  },

  resetNotify() {
    if (this.data.resetBusy) return
    this.setData({ resetBusy: true })
    resetSubscribe()
      .then((data) => {
        this.applyConsents(data.items)
        this.setData({ notifyEnabled: false })
        wx.showToast({ title: '已重置授权次数', icon: 'none' })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '重置失败', icon: 'none' })
      })
      .then(() => this.setData({ resetBusy: false }))
  },

  openCheckin() {
    this._lastLoadAt = 0
    wx.navigateTo({ url: '/pages/checkin/checkin' })
  },

  goAlbums() {
    wx.navigateTo({ url: '/pages/albums/albums' })
  },

  goPrivileges() {
    wx.navigateTo({ url: '/pages/privileges/privileges' })
  },

  goMedals() {
    wx.navigateTo({ url: '/pages/medals/medals' })
  },

  goPickup() {
    wx.navigateTo({ url: '/pages/pickup/pickup' })
  },

  goFavorites() {
    wx.navigateTo({ url: '/pages/favorites/favorites' })
  },

  goPointLogs() {
    wx.navigateTo({ url: '/pages/point-logs/point-logs' })
  },

  goPointShop() {
    wx.navigateTo({ url: '/pages/point-shop/point-shop' })
  },

  goTasks() {
    wx.navigateTo({ url: '/pages/tasks/tasks' })
  },

  loadNoticeUnread() {
    const app = getApp()
    const ready = app && app.whenReady ? app.whenReady() : Promise.resolve()
    Promise.resolve(ready)
      .then(() => fetchNoticeUnread())
      .then((res) => this.setData({ noticeUnread: Number((res && res.unread) || 0) }))
      .catch(() => {})
  },

  goNotices() {
    wx.navigateTo({ url: '/pages/notices/notices' })
  },

  goSettings() {
    wx.navigateTo({ url: '/pages/settings/settings' })
  },

  goComeback() {
    wx.navigateTo({ url: '/pages/comeback/comeback' })
  },

  subscribeOfficial() {
    const open = (url) => {
      if (!url) {
        wx.showToast({ title: this.data.officialHint || '暂未配置服务号提醒', icon: 'none' })
        return
      }
      wx.navigateTo({ url: '/pages/webview/webview?url=' + encodeURIComponent(url) })
    }
    if (this.data.officialUrl) {
      open(this.data.officialUrl)
      return
    }
    wx.showLoading({ title: '获取中…', mask: true })
    fetchComebackSubscribe()
      .then((data) => {
        wx.hideLoading()
        const url = (data && data.official_url) || ''
        const hint = (data && data.official_hint) || ''
        this.setData({ officialUrl: url, officialHint: hint })
        open(url)
      })
      .catch((error) => {
        wx.hideLoading()
        wx.showToast({ title: (error && error.message) || '获取失败', icon: 'none' })
      })
  },

  showAppLoginCode() {
    if (this._appLoginCreating) return
    this._appLoginCreating = true
    wx.showLoading({ title: '生成中…', mask: true })
    createAppLoginQrcode()
      .then((data) => {
        this._appLoginCreating = false
        wx.hideLoading()
        if (!data || !data.ok || !data.challenge) {
          wx.showToast({
            title: (data && data.message) || '生成失败',
            icon: 'none'
          })
          return
        }
        const code = String(data.challenge || '')
        wx.setClipboardData({
          data: code,
          success: () => {
            wx.showModal({
              title: 'App 登录码已复制',
              content: '请粘贴到社群相册 App 的「小程序码」登录页完成登录。有效期约 10 分钟。',
              showCancel: false,
              confirmText: '知道了'
            })
          },
          fail: () => {
            wx.showModal({
              title: 'App 登录码',
              content: code,
              showCancel: false,
              confirmText: '复制'
            })
          }
        })
      })
      .catch((error) => {
        this._appLoginCreating = false
        wx.hideLoading()
        wx.showToast({
          title: (error && error.message) || '生成失败',
          icon: 'none'
        })
      })
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
  },

  handleImageTap(event) {
    const link = String(event.currentTarget.dataset.link || '').trim()
    const url = String(event.currentTarget.dataset.url || '').trim()
    if (link) {
      this.handleLink(event)
      return
    }
    if (!url) return
    wx.previewImage({ current: url, urls: [url] })
  },

  enableNotify() {
    this.requestNotify(this.data.templates)
  },

  enableNotifyBlock(event) {
    const dataset = event.currentTarget.dataset || {}
    const buttonKey = String(dataset.buttonKey || dataset.buttonkey || '').trim()
    if (buttonKey) {
      if (this.data.notifyBusy) return
      this.setData({ notifyBusy: true })
      notifyBindings
        .requestFor(buttonKey, 'pages/mine/mine')
        .then((accepted) => {
          this.setData({ notifyEnabled: accepted, notifyBusy: false })
          wx.showToast({ title: accepted ? '已开启通知' : '未开启通知', icon: 'none' })
        })
        .catch(() => this.setData({ notifyBusy: false }))
      return
    }
    const raw = String(dataset.templates || '')
    const ids = raw.split(',').filter(Boolean)
    this.requestNotify(ids.length ? ids : this.data.templates)
  },

  requestNotify(ids) {
    if (!ids || !ids.length) {
      wx.showToast({ title: '后台未配置通知模板', icon: 'none' })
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
        const saving = items.length
          ? subscribe(items, 'pages/mine/mine')
          : Promise.resolve()
        saving
          .then((data) => {
            const accepted = ids.some((id) => res[id] === 'accept')
            if (data && data.items) this.applyConsents(data.items)
            this.setData({ notifyEnabled: accepted })
            wx.showToast({ title: accepted ? '已增加一次通知授权' : '未开启通知', icon: 'none' })
          })
          .catch((error) => {
            wx.showToast({ title: error.message || '设置失败', icon: 'none' })
          })
          .then(() => this.setData({ notifyBusy: false }))
      },
      fail: (error) => {
        this.setData({ notifyBusy: false })
        const msg = error.errMsg || ''
        if (msg.includes('main switch') || msg.includes('switch off') || msg.includes('全局开关')) {
          resetSubscribe()
            .then((data) => {
              this.applyConsents(data && data.items)
              this.setData({ consentQuota: 0, consentCount: 0, notifyEnabled: false })
            })
            .catch(() => {})
          wx.showToast({ title: '通知总开关未开启，请在微信设置中开启', icon: 'none' })
          return
        }
        wx.showToast({ title: msg || '开启失败', icon: 'none' })
      }
    })
  },

  findAlbum(bindingId) {
    return this.data.albums.find((item) => Number(item.id) === Number(bindingId))
  },

  openEntry(event) {
    const item = event.currentTarget.dataset.item || {}
    const bindingId = Number(item.bindingId || item.id || 0)
    if (!bindingId) return
    const album = this.findAlbum(bindingId)
    if (!album) {
      wx.showToast({ title: '相册已不可访问', icon: 'none' })
      return
    }
    const name = encodeURIComponent(album.album_name || item.albumName || '')
    if (album.unlocked) {
      const scene = (getApp().globalData && getApp().globalData.entryScene) || ''
      prefetch.prefetchAccess(bindingId).catch(() => null)
      prefetch.prefetchAlbumFirstPage(bindingId, scene).catch(() => null)
      wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}&name=${name}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${name}` })
  },

  clearHistory() {
    clearHistory()
    this.setData({ history: [] })
    wx.showToast({ title: '已清空访问记录', icon: 'none' })
  },

  openPrivacy() {
    if (!wx.openPrivacyContract) {
      wx.showToast({ title: '当前微信版本不支持', icon: 'none' })
      return
    }
    wx.openPrivacyContract({
      fail: () => wx.showToast({ title: '隐私协议打开失败', icon: 'none' })
    })
  },

  goUpload() {
    wx.navigateTo({ url: '/pages/upload/upload' })
  },

  goReview() {
    wx.navigateTo({ url: '/pages/review/review' })
  },

  goParse() {
    wx.navigateTo({ url: '/pages/album-parse/album-parse' })
  },

  goDownloadLookup() {
    wx.navigateTo({ url: '/pages/download-lookup/download-lookup' })
  },

  goAlbumAdmin() {
    wx.navigateTo({ url: '/pages/album-admin/album-admin' })
  },

  goAdmin() {
    wx.navigateTo({ url: '/pages/admin/admin' })
  },

  toggleReviewMode() {
    request('/admin/review-mode')
      .then((data) => {
        const active = Boolean(data && data.active)
        const current = (data && data.review_version) || ''
        wx.showModal({
          title: '审核模式',
          content: active
            ? '当前审核模式已开启（版本 ' + current + '），关闭后恢复线上模式。'
            : '当前审核模式已关闭，开启后普通用户将进入审核模式。',
          confirmText: active ? '关闭' : '开启',
          cancelText: '取消',
          success: (res) => {
            if (!res.confirm) return
            request('/admin/review-mode', {
              method: 'PUT',
              data: { review_version: active ? '' : version }
            })
              .then(() => {
                wx.showToast({
                  title: active ? '已关闭审核模式' : '已开启审核模式',
                  icon: 'success'
                })
              })
              .catch((err) => {
                wx.showToast({
                  title: (err && err.message) || '操作失败',
                  icon: 'none'
                })
              })
          }
        })
      })
      .catch((err) => {
        wx.showToast({ title: (err && err.message) || '查询失败', icon: 'none' })
      })
  },

  goSearch() {
    wx.navigateTo({ url: '/pages/search/search' })
  },

  goMockup() {
    wx.navigateTo({ url: '/subpackages/mockup/mockup' })
  },

  goAbout() {
    wx.navigateTo({ url: '/pages/about/about' })
  },

  copyHomePath() {
    wx.setClipboardData({
      data: '/pages/index/index',
      success: () => wx.showToast({ title: '路径已复制', icon: 'none' })
    })
  },

  onShareAppMessage() {
    const uid = this.data.profileUid || ''
    const query = uid ? `?inviter=${encodeURIComponent(uid)}` : ''
    return { title: '我的相册', path: `/pages/index/index${query}` }
  },

  onShareTimeline() {
    const uid = this.data.profileUid || ''
    return { title: '我的相册', query: uid ? `inviter=${encodeURIComponent(uid)}` : '' }
  }
})
