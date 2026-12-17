const { request, subscribe } = require('./api')
const { applyShareMenu, copyPageLink: copyPageLinkAction } = require('./share')
const prefetch = require('./prefetch')
const notifyBindings = require('./notify-bindings')
const themeUtil = require('./theme')
const { appId, apiBase, version } = require('../config')

const DEFAULT_THEME = {
  background: '#f8f8f8',
  card: '#ffffff',
  text: '#141414',
  muted: '#9c9c9c',
  primary: '#1878f3',
  ink: '#141414',
  line: 'rgba(0, 0, 0, 0.06)'
}

const LEGACY_COLORS = {
  '#f5f5f5': '#141414',
  '#1a1a1a': '#141414',
  '#8e8e93': '#9c9c9c',
  '#9c9c9c': '#9c9c9c',
  '#ff2d55': '#1878f3',
  '#ff6a00': '#1878f3',
  '#ff8fa3': '#1878f3',
  '#c0432a': '#1878f3',
  'rgba(255,45,85,0.12)': '#d8e5ff',
  'rgba(255,106,0,0.10)': '#d8e5ff',
  'rgba(255,255,255,0.12)': 'rgba(0, 0, 0, 0.06)',
  '#efefef': 'rgba(0, 0, 0, 0.06)'
}

const LEGACY_THEME_COLORS = {
  background: {
    '#111111': '#f8f8f8',
    '#f8f8f8': '#f8f8f8',
    '#f4f1ea': '#f8f8f8',
    '#f5f5f5': '#f8f8f8'
  },
  card: {
    '#1c1c1e': '#ffffff',
    '#ffffff': '#ffffff',
    '#fbf9f5': '#ffffff'
  },
  text: {
    '#f5f5f5': '#141414',
    '#1a1a1a': '#141414',
    '#15130f': '#141414'
  },
  muted: {
    '#8e8e93': '#9c9c9c',
    '#9c9c9c': '#9c9c9c',
    '#8c857a': '#9c9c9c'
  },
  primary: {
    '#ff2d55': '#1878f3',
    '#ff6a00': '#1878f3',
    '#c0432a': '#1878f3'
  }
}

function fetchPageVersion(pageKey) {
  return getApp()
    .whenReady()
    .then((loginResult) => {
      if (!loginResult) throw new Error('登录失败')
      return request('/page/version', { data: { page_key: pageKey, app_id: appId, client_version: version } })
    })
}

function selectNotifyTemplates(result) {
  const templates = (result && result.notification_templates) || {}
  const ordered = [templates.album, templates.access, templates.review]
  for (let index = 0; index < ordered.length; index += 1) {
    if (ordered[index]) return [ordered[index]]
  }
  const legacy = (result && result.review_template_id) || ''
  return legacy ? [legacy] : []
}

function mapColor(value) {
  if (!value) return value
  const key = String(value).trim().toLowerCase()
  return LEGACY_COLORS[key] || value
}

function isDarkColor(value) {
  const match = /^#?([0-9a-f]{6})$/i.exec(String(value || '').trim())
  if (!match) return false
  const hex = match[1]
  const red = parseInt(hex.slice(0, 2), 16)
  const green = parseInt(hex.slice(2, 4), 16)
  const blue = parseInt(hex.slice(4, 6), 16)
  return (red * 299 + green * 587 + blue * 114) / 1000 < 128
}

function resolveTheme(theme) {
  const incoming = theme || {}
  const resolved = Object.assign({}, DEFAULT_THEME)
  Object.keys(LEGACY_THEME_COLORS).forEach((key) => {
    const value = incoming[key]
    if (!value) return
    const normalized = String(value).trim().toLowerCase()
    resolved[key] = LEGACY_THEME_COLORS[key][normalized] || mapColor(value)
  })
  if (isDarkColor(resolved.background)) {
    if (isDarkColor(resolved.ink)) resolved.ink = '#f8f8f8'
    if (isDarkColor(resolved.text)) resolved.text = '#f8f8f8'
    if (isDarkColor(resolved.muted)) resolved.muted = '#7d7d7d'
    if (isDarkColor(resolved.line)) resolved.line = 'rgba(255, 255, 255, 0.08)'
  }
  return resolved
}

const AD_TYPES = ['banner', 'grid', 'video', 'custom']

const SERVICE_ITEMS = [
  { key: 'search', icon: '🔍', label: '搜索相册', desc: '按名称或关键字查找' },
  { key: 'contact', icon: '💬', label: '意见反馈', desc: '联系在线客服' },
  { key: 'privacy', icon: '🛡️', label: '隐私保护指引', desc: '查看小程序隐私协议' },
  { key: 'about', icon: 'ℹ️', label: '关于', desc: '版本与使用说明' },
  { key: 'redeem', icon: '🎟️', label: '兑换码', desc: '输入兑换码加入专属用户组' },
  { key: 'copy', icon: '🔗', label: '复制链接', desc: '复制本页链接分享给好友' },
  { key: 'pickup', icon: '📦', label: '在线取件', desc: '获取资料与文件' }
]

const FALLBACK_COMPONENTS = [
  { id: 'albums-fallback', type: 'albums', title: '我的相册', titleStyle: '' }
]

function numberValue(value, fallback) {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : fallback
}

function normalizeImages(images) {
  if (!Array.isArray(images)) return []
  return images
    .map((image) => {
      if (typeof image === 'string') return { url: image.trim(), link: '' }
      if (!image || !image.url) return null
      return { url: String(image.url).trim(), link: String(image.link || '').trim() }
    })
    .filter((image) => image && image.url)
}

function attachBlockAlbums(components, albums) {
  if (!Array.isArray(components)) return components
  return components.map((block) => {
    if (block.type === 'tabs' && Array.isArray(block.tabs)) {
      return Object.assign({}, block, {
        tabs: block.tabs.map((tab) =>
          Object.assign({}, tab, { components: attachBlockAlbums(tab.components, albums) })
        )
      })
    }
    if (block.type === 'columns' && Array.isArray(block.panes)) {
      return Object.assign({}, block, {
        panes: block.panes.map((pane) =>
          Object.assign({}, pane, { components: attachBlockAlbums(pane.components, albums) })
        )
      })
    }
    if (block.type !== 'albums') return block
    const ids = block.albumIds || []
    const picked = ids.length && Array.isArray(albums)
      ? albums.filter((album) => ids.indexOf(String(album.id)) !== -1 || ids.indexOf(String(album.album_id)) !== -1)
      : (Array.isArray(albums) ? albums : [])
    return Object.assign({}, block, { albums: picked })
  })
}

function normalizeComponents(source, theme, depth) {
  if (!Array.isArray(source)) return []
  const level = depth || 0
  return source
    .map((item, index) => normalizeComponent(item, index, theme, level))
    .filter(Boolean)
}

function hasBlockType(components, type) {
  if (!Array.isArray(components)) return false
  return components.some((block) => {
    if (!block) return false
    if (block.type === type) return true
    if (block.type === 'tabs' && Array.isArray(block.tabs)) {
      return block.tabs.some((tab) => hasBlockType(tab.components, type))
    }
    if (block.type === 'columns' && Array.isArray(block.panes)) {
      return block.panes.some((pane) => hasBlockType(pane.components, type))
    }
    return false
  })
}

function updateActiveTab(components, blockId, tabIndex) {
  if (!Array.isArray(components)) return components
  return components.map((block) => {
    if (!block) return block
    if (block.type === 'tabs') {
      const next = Object.assign({}, block, {
        activeTab: block.id === blockId ? tabIndex : (block.activeTab || 0)
      })
      if (Array.isArray(block.tabs)) {
        next.tabs = block.tabs.map((tab) =>
          Object.assign({}, tab, {
            components: updateActiveTab(tab.components, blockId, tabIndex)
          })
        )
      }
      return next
    }
    if (block.type === 'columns' && Array.isArray(block.panes)) {
      return Object.assign({}, block, {
        panes: block.panes.map((pane) =>
          Object.assign({}, pane, {
            components: updateActiveTab(pane.components, blockId, tabIndex)
          })
        )
      })
    }
    return block
  })
}

function decorateAlbums(albums) {
  if (!Array.isArray(albums)) return []
  return albums.map((album, index) =>
    Object.assign({}, album, {
      no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
    })
  )
}

function normalizeComponent(item, index, theme, depth) {
  if (!item || typeof item !== 'object') return null
  const type = String(item.type || '')
  const props = item.props && typeof item.props === 'object' ? item.props : {}
  const base = { id: String(item.id || `block-${index + 1}`), type }

  if (props.locked) {
    return Object.assign(base, {
      locked: true,
      lockText: String(props.lockText || '该内容需要更高权限查看'),
      lockActionText: String(props.lockActionText || ''),
      lockLink: String(props.lockLink || '')
    })
  }

  if (type === 'banner') {
    const height = numberValue(props.height, 320)
    const images = normalizeImages(props.images)
    if (!images.length) return null
    return Object.assign(base, {
      images,
      autoplay: props.autoplay !== false,
      interval: Math.max(1000, numberValue(props.interval, 3500)),
      circular: props.circular !== false,
      indicatorDots: props.indicatorDots !== false,
      wrapStyle: `padding:${numberValue(props.padding, 0)}rpx 0;`,
      swiperStyle: `height:${height}rpx;`,
      imageStyle: `width:100%;height:${height}rpx;`
    })
  }

  if (type === 'image') {
    const src = String(props.url || props.src || '').trim()
    if (!src) return null
    const height = numberValue(props.height, 0)
    return Object.assign(base, {
      src,
      link: String(props.link || '').trim(),
      mode: String(props.mode || (height > 0 ? 'aspectFill' : 'widthFix')),
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx;`,
      imageStyle: `width:100%;border-radius:${Math.min(numberValue(props.radius, 20), 32)}rpx;${height > 0 ? `height:${height}rpx;` : ''}`
    })
  }

  if (type === 'text') {
    const content = String(props.content || props.text || '').trim()
    if (!content) return null
    const size = numberValue(props.size, 30)
    return Object.assign(base, {
      content,
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx 32rpx;`,
      textStyle: `font-size:${size}rpx;color:${mapColor(props.color) || theme.text};text-align:${props.align || 'left'};font-weight:${props.weight || '400'};line-height:1.7;letter-spacing:0.5rpx;white-space:pre-wrap;`
    })
  }

  if (type === 'notice') {
    const text = String(props.text || props.content || '').trim()
    if (!text) return null
    return Object.assign(base, {
      text,
      wrapStyle: `margin:0 32rpx 16rpx;padding:24rpx 28rpx;border-radius:20rpx;background:${mapColor(props.background) || 'var(--surface-2, #f2f2f2)'};box-shadow:0 0 20rpx -2rpx rgba(0,0,0,0.04);`,
      textStyle: `font-size:${numberValue(props.size, 26)}rpx;color:${mapColor(props.color) || 'var(--ink-2, #3c3c3c)'};line-height:1.6;white-space:pre-wrap;`
    })
  }

  if (type === 'button') {
    const text = String(props.text || props.content || '').trim()
    if (!text) return null
    return Object.assign(base, {
      text,
      link: String(props.link || '').trim(),
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx 32rpx;`,
      buttonStyle: `background:${mapColor(props.background) || theme.primary};color:${mapColor(props.color) || '#ffffff'};border-radius:24rpx;font-size:${numberValue(props.size, 28)}rpx;font-weight:500;box-shadow:0 8rpx 24rpx -8rpx rgba(24,120,243,0.4);`
    })
  }

  if (type === 'albums') {
    const title = String(props.title || '').trim()
    const albumIds = Array.isArray(props.albumIds) ? props.albumIds.map((id) => String(id)).filter(Boolean) : []
    return Object.assign(base, {
      title,
      albumIds,
      albums: [],
      titleStyle: `font-size:${numberValue(props.titleSize, 34)}rpx;font-weight:600;color:${mapColor(props.titleColor) || theme.text};`
    })
  }

  if (type === 'grid') {
    const images = normalizeImages(props.images)
    if (!images.length) return null
    const columns = Math.min(4, Math.max(2, numberValue(props.columns, 3)))
    const gap = numberValue(props.gap, 8)
    const height = numberValue(props.height, 220)
    const mode = String(props.mode || 'aspectFill')
    return Object.assign(base, {
      images,
      mode,
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx;`,
      cellStyle: `width:${(100 / columns).toFixed(4)}%;padding:${gap / 2}rpx;box-sizing:border-box;`,
      imageStyle: `width:100%;height:${height}rpx;border-radius:${Math.min(numberValue(props.radius, 20), 32)}rpx;`
    })
  }

  if (type === 'divider') {
    return Object.assign(base, {
      wrapStyle: `padding:${numberValue(props.margin, 24)}rpx 32rpx;`,
      lineStyle: `height:${Math.max(1, numberValue(props.height, 1))}rpx;background:${mapColor(props.color) || theme.line};`
    })
  }

  if (type === 'spacer') {
    return Object.assign(base, {
      spacerStyle: `height:${numberValue(props.height, 32)}rpx;`
    })
  }

  if (type === 'video') {
    const src = String(props.src || props.url || '').trim()
    if (!src) return null
    const poster = String(props.poster || '').trim()
    let autoPoster = ''
    if (!poster) {
      const absolute = /^https?:\/\//i.test(src) ? src : `${apiBase}${src.startsWith('/') ? '' : '/'}${src}`
      if (/^https?:\/\//i.test(absolute)) {
        autoPoster = `${apiBase}/api/notes/assets/video-thumb?url=${encodeURIComponent(absolute)}&w=640`
      }
    }
    return Object.assign(base, {
      src,
      poster,
      autoPoster,
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx;`,
      videoStyle: `width:100%;height:${numberValue(props.height, 420)}rpx;border-radius:${Math.min(numberValue(props.radius, 20), 32)}rpx;`
    })
  }

  if (type === 'ad') {
    const unitId = String(props.adUnitId || props.unitId || '').trim()
    if (!unitId) return null
    const rawType = String(props.adType || 'banner').trim().toLowerCase()
    const adType = AD_TYPES.indexOf(rawType) === -1 ? 'banner' : rawType
    const intervals = numberValue(props.adIntervals, 0)
    return Object.assign(base, {
      unitId,
      adType,
      adTheme: String(props.adTheme || '').trim(),
      // 只有 banner 支持轮播间隔，且微信要求不小于 30 秒
      adIntervals: adType === 'banner' && intervals > 0 ? Math.max(30, intervals) : 0,
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx;`
    })
  }

  if (type === 'rich_text') {
    const html = String(props.html || props.content || '').trim()
    if (!html) return null
    return Object.assign(base, {
      html,
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx;color:${mapColor(props.color) || theme.text};font-size:${numberValue(props.size, 28)}rpx;line-height:1.8;`
    })
  }

  if (type === 'services') {
    const keys = Array.isArray(props.items) && props.items.length ? props.items : SERVICE_ITEMS.map((item) => item.key)
    const services = SERVICE_ITEMS.filter((item) => keys.indexOf(item.key) !== -1)
    return Object.assign(base, {
      title: String(props.title === undefined ? '服务' : props.title),
      services,
      wrapStyle: `padding:8rpx 32rpx 32rpx;`,
      titleStyle: `font-size:30rpx;font-weight:600;color:${theme.text};margin-bottom:16rpx;`
    })
  }

  if (type === 'card') {
    const src = String(props.url || props.src || '').trim()
    const title = String(props.title || '').trim()
    if (!src && !title) return null
    return Object.assign(base, {
      src,
      title,
      description: String(props.description || '').trim(),
      link: String(props.link || '').trim(),
      buttonText: String(props.buttonText || '').trim(),
      wrapStyle: `padding:${numberValue(props.padding, 32)}rpx 32rpx;`,
      cardStyle: `border-radius:${Math.min(numberValue(props.radius, 20), 32)}rpx;`
    })
  }

  if (type === 'nav') {
    const items = Array.isArray(props.navItems)
      ? props.navItems
          .map((item) => {
            if (!item || typeof item !== 'object') return null
            return {
              icon: String(item.icon || '•').slice(0, 4),
              label: String(item.label || '').trim().slice(0, 8),
              link: String(item.link || '').trim()
            }
          })
          .filter((item) => item && item.label)
      : []
    if (!items.length) return null
    const columns = Math.min(4, Math.max(2, numberValue(props.columns, 4)))
    return Object.assign(base, {
      title: String(props.title || '').trim(),
      items,
      wrapStyle: 'padding:8rpx 32rpx 24rpx;',
      cellStyle: `width:${(100 / columns).toFixed(4)}%;`
    })
  }

  if (type === 'search') {
    return Object.assign(base, {
      placeholder: String(props.placeholder || '搜索相册名称或关键字').trim(),
      buttonText: String(props.buttonText || '搜索').trim(),
      wrapStyle: 'padding:12rpx 32rpx;'
    })
  }

  if (type === 'profile') {
    let profile = {}
    try {
      profile = (getApp().globalData && getApp().globalData.profile) || {}
    } catch (error) {
      profile = {}
    }
    const nickname = String(profile.nickname || '').trim()
    return Object.assign(base, {
      title: String(props.title || '').trim(),
      showUid: props.showUid !== false,
      nickname: nickname || '微信用户',
      avatar: String(profile.avatar_url || '').trim(),
      avatarText: nickname ? nickname.slice(0, 1) : '微',
      uid: String(profile.uid || '').trim(),
      wrapStyle: 'padding:12rpx 32rpx;'
    })
  }

  if (type === 'tabs') {
    if (depth) return null
    const tabs = Array.isArray(props.tabs) ? props.tabs : []
    const cleanTabs = tabs
      .map((tab, tabIndex) => {
        if (!tab || typeof tab !== 'object') return null
        return {
          id: `${base.id}-tab-${tabIndex}`,
          label: String(tab.label || `标签${tabIndex + 1}`).trim().slice(0, 16) || `标签${tabIndex + 1}`,
          components: normalizeComponents(tab.components, theme, 1)
        }
      })
      .filter(Boolean)
    if (!cleanTabs.length) return null
    return Object.assign(base, {
      tabs: cleanTabs,
      activeTab: 0,
      wrapStyle: `padding:${numberValue(props.padding, 16)}rpx 0;`,
      activeStyle: `background:${theme.primary};color:#ffffff;`
    })
  }

  if (type === 'columns') {
    if (depth) return null
    const panes = Array.isArray(props.panes) ? props.panes : []
    const cleanPanes = panes
      .map((pane, paneIndex) => {
        if (!pane || typeof pane !== 'object') return null
        return {
          id: `${base.id}-pane-${paneIndex}`,
          width: Math.min(85, Math.max(15, numberValue(pane.width, 100 / Math.max(panes.length, 1)))),
          components: normalizeComponents(pane.components, theme, 1)
        }
      })
      .filter(Boolean)
    if (cleanPanes.length < 2) return null
    return Object.assign(base, {
      panes: cleanPanes,
      wrapStyle: `padding:${numberValue(props.padding, 16)}rpx 32rpx;`,
      columnsStyle: `display:flex;align-items:flex-start;gap:${numberValue(props.gap, 16)}rpx;`
    })
  }

  if (type === 'subscribe') {
    const templates = Array.isArray(props.templateIds) ? props.templateIds.filter(Boolean) : []
    return Object.assign(base, {
      title: String(props.title || '开启更新提醒').trim(),
      description: String(props.description || '开启后可接收对应通知提醒').trim(),
      buttonText: String(props.buttonText || '开启通知').trim(),
      buttonKey: String(props.buttonKey || '').trim(),
      templates,
      templatesCsv: templates.join(','),
      wrapStyle: `margin:16rpx 32rpx;padding:28rpx;border-radius:24rpx;background:var(--surface);box-shadow:0 8rpx 24rpx -12rpx rgba(0,0,0,0.12);`,
      titleStyle: `font-family:var(--sans);font-size:32rpx;font-weight:600;color:${theme.text};`,
      descStyle: `margin-top:8rpx;font-size:24rpx;line-height:1.6;color:${theme.muted};`,
      buttonStyle: `margin-top:24rpx;background:${theme.primary};color:#ffffff;border-radius:999rpx;font-size:26rpx;font-weight:500;box-shadow:0 8rpx 24rpx -8rpx rgba(24,120,243,0.4);`
    })
  }

  return null
}

function initialDark() {
  return themeUtil.resolve(themeUtil.readMode()) === 'dark'
}

function initializeTheme() {
  if (!initialDark()) return DEFAULT_THEME
  return Object.assign({}, DEFAULT_THEME, {
    background: '#000000',
    card: '#141414',
    text: '#f5f5f7',
    ink: '#f5f5f7',
    muted: '#8e8e93',
    line: 'rgba(255, 255, 255, 0.1)'
  })
}

function createDiyPage(pageKey) {
  return {
    data: {
      pageKey,
      pagePath: pageKey === 'home' ? 'pages/index/index' : `pages/diy/diy?pageKey=${pageKey}`,
      loading: true,
      albums: [],
      error: '',
      forbidden: false,
      forbiddenMessage: '',
      accessMode: 'public',
      accessCodeInput: '',
      unlockBusy: false,
      searchKeyword: '',
      components: [],
      theme: initializeTheme(),
      diyThemeClass: initialDark() ? 'theme-dark' : 'theme-light',
      pageTitle: '相册',
      pageVersion: 0,
      configHash: '',
      statusBarHeight: 20,
      navBarHeight: 44,
      navTotalHeight: 64,
      showBack: false,
      subscribeTemplates: [],
      hasSubscribeBlock: false,
      notifyEnabled: false,
      notifyBusy: false,
      shareEnabled: true,
      copyLinkBusy: false
    },

    onLoad(query) {
      const key = this.data.pageKey || String((query && query.pageKey) || 'home')
      let info = {}
      try {
        info = (wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()) || {}
      } catch (error) {
        info = {}
      }
      const statusBarHeight = info.statusBarHeight || 20
      const navBarHeight = 44
      // 缓存延迟到登录完成、确认访问者身份后再套用，避免不同用户共用同一份页面缓存。
      this._cachedPage = wx.getStorageSync('diy_page_v1_' + key) || null
      this.setData({
        pageKey: key,
        pagePath: key === 'home' ? 'pages/index/index' : `pages/diy/diy?pageKey=${key}`,
        statusBarHeight,
        navBarHeight,
        navTotalHeight: statusBarHeight + navBarHeight
      })
    },

    onAccessCodeInput(event) {
      this.setData({ accessCodeInput: String((event.detail && event.detail.value) || '') })
    },

    submitAccessCode() {
      const code = String(this.data.accessCodeInput || '').trim()
      if (!code) {
        wx.showToast({ title: '请输入访问密钥', icon: 'none' })
        return
      }
      if (this.data.unlockBusy) return
      this.setData({ unlockBusy: true })
      request('/page/unlock', {
        method: 'POST',
        data: { page_key: this.data.pageKey, app_id: appId, code }
      })
        .then(() => {
          this.setData({ forbidden: false, forbiddenMessage: '', unlockBusy: false, loading: true })
          this.load()
        })
        .catch((error) => {
          this.setData({ unlockBusy: false })
          wx.showToast({ title: (error && error.message) || '密钥校验失败', icon: 'none' })
        })
    },

    goBack() {
      const pages = getCurrentPages ? getCurrentPages() : []
      if (pages.length > 1) {
        wx.navigateBack({ delta: 1 })
        return
      }
      wx.switchTab({ url: '/pages/index/index' })
    },

    onShow() {
      this.startVersionPolling()
      applyShareMenu(this.data.shareEnabled !== false)
      const nextClass = themeUtil.resolve(themeUtil.readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
      if (this._pageData && this.data.diyThemeClass && this.data.diyThemeClass !== nextClass) {
        this.applyPage(this._pageData)
      }
      const hasContent =
        (this.data.components && this.data.components.length) ||
        (this.data.albums && this.data.albums.length)
      if (!hasContent) {
        this.load()
        return
      }
      this.checkVersion()
      if (!this._lastLoadAt || Date.now() - this._lastLoadAt >= 15000) {
        this.load({ silent: true })
      }
    },

    onHide() {
      this.stopVersionPolling()
    },

    onUnload() {
      this.stopVersionPolling()
    },

    startVersionPolling() {
      if (this._versionTimer) return
      this._versionTimer = setInterval(() => this.checkVersion(), 60000)
    },

    stopVersionPolling() {
      if (!this._versionTimer) return
      clearInterval(this._versionTimer)
      this._versionTimer = null
    },

    checkVersion() {
      if (this._versionChecking) return
      if (this._lastVersionCheckAt && Date.now() - this._lastVersionCheckAt < 5000) return
      this._versionChecking = true
      this._lastVersionCheckAt = Date.now()
      fetchPageVersion(this.data.pageKey)
        .then((result) => {
          const remoteVersion = Number((result && result.version) || 0)
          const renderedVersion = Number(this.data.pageVersion || 0)
          if (remoteVersion === renderedVersion) return
          // 有新版本时清掉旧缓存并强制重新拉取，避免继续展示上一版页面。
          try {
            wx.removeStorageSync('diy_page_v1_' + this.data.pageKey)
          } catch (error) {
            // ignore
          }
          return this.load({ silent: true, force: true })
        })
        .catch(() => {})
        .then(() => {
          this._versionChecking = false
        })
    },

    onPullDownRefresh() {
      this.load({ force: true }).then(
        () => wx.stopPullDownRefresh(),
        () => wx.stopPullDownRefresh()
      )
    },

    load(options) {
      const opts = options || {}
      if (this._loading) {
        if (opts.force) this._pendingForceReload = true
        return Promise.resolve()
      }
      this._loading = true
      if (!opts.silent) {
        this.setData({ loading: true, error: '', forbidden: false, forbiddenMessage: '' })
      } else {
        this.setData({ error: '', forbidden: false, forbiddenMessage: '' })
      }
      return getApp()
        .whenReady()
        .then((loginResult) => {
          if (!loginResult) {
            throw new Error(getApp().globalData.loginError || '登录失败')
          }
          const templates = selectNotifyTemplates(loginResult)
          this._viewerKey = (loginResult && loginResult.profile && loginResult.profile.uid) || ''
          this.setData({ subscribeTemplates: templates })
          return Promise.all([
            request('/page/access', {
              data: { page_key: this.data.pageKey, app_id: appId, client_version: version }
            }),
            prefetch.fetchAlbums(!!opts.force).catch(() => ({ albums: [] })),
            request('/page', {
              data: { page_key: this.data.pageKey, app_id: appId, client_version: version }
            }).catch(() => null)
          ])
        })
        .then((result) => {
          const state = result[0] || {}
          const albumResult = result[1] || { albums: [] }
          const pageData = result[2]
          if (!state.allowed) {
            this.setData({
              forbidden: true,
              accessMode: state.mode || 'public',
              forbiddenMessage: state.reason || '该页面需要授权访问'
            })
            return null
          }
          this.setData({ accessMode: state.mode || 'public' })
          this.applyCachedPage(this._viewerKey || '')
          if (!pageData) throw new Error('加载失败')
          return [pageData, albumResult]
        })
        .then((result) => {
          if (!result) return
          const pageData = result[0] || {}
          const remoteVersion = Number(pageData.version || 0)
          const renderedVersion = Number(this.data.pageVersion || 0)
          const remoteHash = String(pageData.config_hash || '')
          const hashChanged = !!remoteHash && remoteHash !== String(this.data.configHash || '')
          const hasContent = !!(this.data.components && this.data.components.length)
          const versionChanged = hasContent && remoteVersion !== renderedVersion
          if (!hasContent || versionChanged || hashChanged) {
            this.applyPage(pageData)
          }
          const albums = decorateAlbums(result[1].albums)
          this.setData({
            albums,
            components: attachBlockAlbums(this.data.components, albums),
            pageVersion: remoteVersion
          })
          prefetch.prefetchAccesses(result[1].albums)
          try {
            wx.setStorageSync('diy_page_v1_' + this.data.pageKey, {
              title: pageData.title || this.data.pageTitle,
              config: pageData.config || {},
              version: remoteVersion,
              config_hash: remoteHash,
              viewer: String(this._viewerKey || ''),
              albums: result[1].albums || [],
              ts: Date.now()
            })
          } catch (error) {
            // 缓存失败不影响页面
          }
          if (versionChanged) this.showUpdateNotice()
        })
        .catch((error) => {
          if (error && error.statusCode === 403) {
            this.setData({
              forbidden: true,
              forbiddenMessage: error.message || '该页面需要授权访问'
            })
            return
          }
          this.setData({ error: error.message || '加载失败' })
        })
        .then(() => {
          this._loading = false
          this._lastLoadAt = Date.now()
          this.setData({ loading: false })
          if (this._pendingForceReload) {
            this._pendingForceReload = false
            this.load({ silent: true, force: true })
          }
        })
    },

    showUpdateNotice() {
      wx.showToast({ title: '页面已更新', icon: 'none', duration: 1500 })
    },

    applyCachedPage(viewer) {
      const cached = this._cachedPage
      this._cachedPage = null
      if (!cached || !cached.config) return
      if (String(cached.viewer || '') !== String(viewer || '')) return
      if (this.data.components && this.data.components.length) return
      this.applyPage({ title: cached.title || '', config: cached.config })
      const cachedAlbums = decorateAlbums(cached.albums || [])
      this.setData({
        albums: cachedAlbums,
        components: attachBlockAlbums(this.data.components, cachedAlbums),
        pageVersion: Number(cached.version || 0),
        configHash: String(cached.config_hash || '')
      })
    },

    applyPage(pageData) {
      const config = pageData && pageData.config ? pageData.config : {}
      const baseTheme = resolveTheme(config.theme)
      const dark = themeUtil.resolve(themeUtil.readMode()) === 'dark'
      const theme = dark
        ? Object.assign({}, baseTheme, {
            background: '#000000',
            card: '#141414',
            text: '#f5f5f7',
            ink: '#f5f5f7',
            muted: '#8e8e93',
            line: 'rgba(255, 255, 255, 0.1)'
          })
        : baseTheme
      const source = Array.isArray(config.components) ? config.components : []
      const components = normalizeComponents(source, theme, 0)
      const title = config.title || (pageData && pageData.title) || (this.data.pageKey === 'home' ? '相册' : '页面')
      const hasSubscribeBlock = hasBlockType(components, 'subscribe')
      const isHome = this.data.pageKey === 'home'
      const singlePage = config.single_page === true
      const shareEnabled = config.share_enabled !== false
      this._pageData = pageData
      this.setData({
        theme,
        diyThemeClass: dark ? 'theme-dark' : 'theme-light',
        pageTitle: title,
        configHash: String(pageData.config_hash || ''),
        components: components.length
          ? components
          : isHome
            ? FALLBACK_COMPONENTS
            : [],
        hasSubscribeBlock,
        showBack: !isHome && !singlePage,
        shareEnabled
      })
      applyShareMenu(shareEnabled)
      wx.setNavigationBarTitle({ title })
    },

    onSearchInput(event) {
      this.setData({ searchKeyword: (event.detail && event.detail.value) || '' })
    },

    switchDiyTab(event) {
      const dataset = event.currentTarget.dataset || {}
      const blockId = String(dataset.id || '')
      const tabIndex = Number(dataset.index || 0)
      if (!blockId) return
      this.setData({ components: updateActiveTab(this.data.components, blockId, tabIndex) })
    },

    submitSearch() {
      const keyword = String(this.data.searchKeyword || '').trim()
      const query = keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''
      wx.navigateTo({ url: `/pages/search/search${query}` })
    },

    openProfile() {
      wx.switchTab({ url: '/pages/mine/mine' })
    },

    handleService(event) {
      const key = event.currentTarget.dataset.key
      if (key === 'search') {
        wx.navigateTo({ url: '/pages/search/search' })
      } else if (key === 'privacy') {
        if (wx.openPrivacyContract) wx.openPrivacyContract({})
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
      copyPageLinkAction(this.data.pageKey, this.data.pagePath).then(() => {
        this.setData({ copyLinkBusy: false })
      })
    },

    enableNotify() {
      const ids = this.data.subscribeTemplates
      if (!ids.length) {
        wx.showToast({ title: '后台未配置订阅模板', icon: 'none' })
        return
      }
      this.requestSubscribe(ids)
    },

    enableNotifyBlock(event) {
      const dataset = event.currentTarget.dataset || {}
      const buttonKey = String(dataset.buttonKey || dataset.buttonkey || '').trim()
      const raw = dataset.templates || ''
      if (buttonKey) {
        if (this.data.notifyBusy) return
        this.setData({ notifyBusy: true })
        notifyBindings
          .requestFor(buttonKey, this.data.pagePath)
          .then((accepted) => {
            this.setData({ notifyEnabled: accepted, notifyBusy: false })
            wx.showToast({ title: accepted ? '已开启通知' : '未开启通知', icon: 'none' })
          })
          .catch(() => this.setData({ notifyBusy: false }))
        return
      }
      let ids = String(raw).split(',').filter(Boolean)
      if (!ids.length) ids = this.data.subscribeTemplates
      if (!ids.length) {
        wx.showToast({ title: '后台未配置订阅模板', icon: 'none' })
        return
      }
      this.requestSubscribe(ids)
    },

    requestSubscribe(ids) {
      if (this.data.notifyBusy) return Promise.resolve()
      this.setData({ notifyBusy: true })
      return new Promise((resolve) => {
        wx.requestSubscribeMessage({
          tmplIds: ids,
          success: (res) => {
            const items = ids
              .map((id) => ({ template_id: id, status: res[id] }))
              .filter((item) => ['accept', 'reject', 'ban'].includes(item.status))
            const saving = items.length ? subscribe(items, this.data.pagePath) : Promise.resolve()
            saving
              .then(() => {
                this.setData({ notifyEnabled: (res[ids[0]] || '') === 'accept' })
                wx.showToast({ title: items.length ? '已记录通知设置' : '未选择模板', icon: 'none' })
              })
              .catch((error) => {
                wx.showToast({ title: error.message || '设置失败', icon: 'none' })
              })
              .then(() => {
                this.setData({ notifyBusy: false })
                resolve()
              })
          },
          fail: (error) => {
            this.setData({ notifyBusy: false })
            wx.showToast({ title: error.errMsg || '开启失败', icon: 'none' })
            resolve()
          }
        })
      })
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

    handleLink(event) {
      const link = String(event.currentTarget.dataset.link || '').trim()
      if (!link) return
      if (link.indexOf('note:') === 0) {
        const noteId = Number(link.slice(5))
        if (!noteId) return
        wx.navigateTo({ url: `/pages/note/note?id=${noteId}` })
        return
      }
      if (link.indexOf('album:') === 0) {
        const bindingId = Number(link.slice(6))
        if (!bindingId) return
        const album = this.data.albums.find((item) => Number(item.id) === bindingId)
        if (album && !album.unlocked) {
          wx.navigateTo({
            url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${encodeURIComponent(album.album_name || '')}`
          })
          return
        }
        this.enterAlbum(bindingId)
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

    onShareAppMessage() {
      const isHome = this.data.pageKey === 'home'
      return {
        title: this.data.pageTitle || '相册',
        path: isHome ? '/pages/index/index' : `/pages/diy/diy?pageKey=${this.data.pageKey}`
      }
    },

    onShareTimeline() {
      const isHome = this.data.pageKey === 'home'
      return {
        title: this.data.pageTitle || '相册',
        query: isHome ? '' : `pageKey=${this.data.pageKey}`
      }
    },

    enterAlbum(bindingId) {
      if (this._entering) return
      this._entering = true
      prefetch.fetchAccess(bindingId)
        .then((data) => {
          if (data.open_mode === 'browser') {
            wx.setClipboardData({
              data: data.url,
              success: () => {
                wx.showModal({
                  title: '已解锁',
                  content: '相册链接已复制，请粘贴到手机浏览器打开。',
                  showCancel: false,
                  confirmText: '知道了'
                })
              }
            })
            return
          }
          prefetch
            .prefetchAlbumFirstPage(bindingId, getApp().globalData.entryScene)
            .catch(() => null)
          wx.navigateTo({
            url: `/pages/album/album?bindingId=${bindingId}`
          })
        })
        .catch((error) => {
          wx.showToast({ title: error.message || '打开失败', icon: 'none' })
        })
        .then(() => {
          this._entering = false
        })
    }
  }
}

const DIY_STAT_KEY = 'diy_stat_v1'

function trackDiyEvent(pageKey, eventType, componentType) {
  try {
    const raw = wx.getStorageSync(DIY_STAT_KEY)
    const stats = raw ? JSON.parse(raw) : { events: [], pageVersions: {} }
    stats.events.push({ pageKey, eventType, componentType: componentType || '', ts: Date.now() })
    if (stats.events.length > 200) stats.events = stats.events.slice(-200)
    wx.setStorageSync(DIY_STAT_KEY, JSON.stringify(stats))
  } catch (e) { /* noop */ }
}

function getDiyStats() {
  try {
    const raw = wx.getStorageSync(DIY_STAT_KEY)
    return raw ? JSON.parse(raw) : { events: [], pageVersions: {} }
  } catch (e) { return { events: [], pageVersions: {} } }
}

module.exports = {
  createDiyPage,
  fetchPageVersion,
  DEFAULT_THEME,
  SERVICE_ITEMS,
  normalizeComponents,
  attachBlockAlbums,
  decorateAlbums,
  resolveTheme,
  updateActiveTab,
  hasBlockType,
  trackDiyEvent,
  getDiyStats
}
