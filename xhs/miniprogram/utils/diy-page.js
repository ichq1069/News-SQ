const { request, subscribe } = require('./api')
const { appId } = require('../config')

const DEFAULT_THEME = {
  background: '#111111',
  card: '#1c1c1e',
  text: '#f5f5f5',
  muted: '#8e8e93',
  primary: '#ff2d55'
}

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

function normalizeComponent(item, index, theme) {
  if (!item || typeof item !== 'object') return null
  const type = String(item.type || '')
  const props = item.props && typeof item.props === 'object' ? item.props : {}
  const base = { id: String(item.id || `block-${index + 1}`), type }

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
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx;`,
      imageStyle: `width:100%;border-radius:${numberValue(props.radius, 16)}rpx;${height > 0 ? `height:${height}rpx;` : ''}`
    })
  }

  if (type === 'text') {
    const content = String(props.content || props.text || '').trim()
    if (!content) return null
    const size = numberValue(props.size, 30)
    return Object.assign(base, {
      content,
      wrapStyle: `padding:${numberValue(props.padding, 20)}rpx 24rpx;`,
      textStyle: `font-size:${size}rpx;color:${props.color || theme.text};text-align:${props.align || 'left'};font-weight:${props.weight || '400'};line-height:1.65;white-space:pre-wrap;`
    })
  }

  if (type === 'notice') {
    const text = String(props.text || props.content || '').trim()
    if (!text) return null
    return Object.assign(base, {
      text,
      wrapStyle: `margin:0 24rpx 24rpx;padding:22rpx 28rpx;border-radius:16rpx;background:${props.background || 'rgba(255,45,85,0.12)'};`,
      textStyle: `font-size:${numberValue(props.size, 26)}rpx;color:${props.color || '#ff8fa3'};line-height:1.6;white-space:pre-wrap;`
    })
  }

  if (type === 'button') {
    const text = String(props.text || props.content || '').trim()
    if (!text) return null
    return Object.assign(base, {
      text,
      link: String(props.link || '').trim(),
      wrapStyle: `padding:${numberValue(props.padding, 16)}rpx 24rpx;`,
      buttonStyle: `background:${props.background || theme.primary};color:${props.color || '#ffffff'};border-radius:${numberValue(props.radius, 999)}rpx;font-size:${numberValue(props.size, 30)}rpx;`
    })
  }

  if (type === 'albums') {
    const title = String(props.title || '').trim()
    return Object.assign(base, {
      title,
      titleStyle: `padding:24rpx 24rpx 0;font-size:${numberValue(props.titleSize, 34)}rpx;font-weight:600;color:${props.titleColor || theme.text};`
    })
  }

  if (type === 'grid') {
    const images = normalizeImages(props.images)
    if (!images.length) return null
    const columns = Math.min(4, Math.max(2, numberValue(props.columns, 3)))
    const gap = numberValue(props.gap, 8)
    const height = numberValue(props.height, 220)
    return Object.assign(base, {
      images,
      wrapStyle: `padding:${numberValue(props.padding, 16)}rpx;`,
      cellStyle: `width:${(100 / columns).toFixed(4)}%;padding:${gap / 2}rpx;box-sizing:border-box;`,
      imageStyle: `width:100%;height:${height}rpx;border-radius:${numberValue(props.radius, 12)}rpx;`
    })
  }

  if (type === 'divider') {
    return Object.assign(base, {
      wrapStyle: `padding:${numberValue(props.margin, 20)}rpx 24rpx;`,
      lineStyle: `height:${Math.max(1, numberValue(props.height, 1))}rpx;background:${props.color || 'rgba(255,255,255,0.12)'};`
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
    return Object.assign(base, {
      src,
      poster: String(props.poster || '').trim(),
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx;`,
      videoStyle: `width:100%;height:${numberValue(props.height, 420)}rpx;border-radius:${numberValue(props.radius, 16)}rpx;`
    })
  }

  if (type === 'ad') {
    const unitId = String(props.adUnitId || props.unitId || '').trim()
    if (!unitId) return null
    return Object.assign(base, {
      unitId,
      adType: String(props.adType || 'banner'),
      adTheme: String(props.adTheme || ''),
      adIntervals: numberValue(props.adIntervals, 0),
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx;`
    })
  }

  if (type === 'rich_text') {
    const html = String(props.html || props.content || '').trim()
    if (!html) return null
    return Object.assign(base, {
      html,
      wrapStyle: `padding:${numberValue(props.padding, 24)}rpx;color:${props.color || theme.text};font-size:${numberValue(props.size, 28)}rpx;line-height:1.75;`
    })
  }

  if (type === 'subscribe') {
    const templates = Array.isArray(props.templateIds) ? props.templateIds.filter(Boolean) : []
    return Object.assign(base, {
      title: String(props.title || '开启更新提醒').trim(),
      description: String(props.description || '相册更新与访问提醒可第一时间收到').trim(),
      buttonText: String(props.buttonText || '开启通知').trim(),
      templates,
      templatesCsv: templates.join(','),
      wrapStyle: `margin:24rpx;padding:28rpx;border-radius:16rpx;background:${theme.card};`,
      titleStyle: `font-size:30rpx;color:${theme.text};`,
      descStyle: `margin-top:8rpx;font-size:24rpx;line-height:1.6;color:${theme.muted};`,
      buttonStyle: `margin-top:20rpx;background:${theme.primary};color:#ffffff;border-radius:999rpx;font-size:28rpx;`
    })
  }

  return null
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
      components: [],
      theme: DEFAULT_THEME,
      pageTitle: '相册',
      subscribeTemplates: [],
      hasSubscribeBlock: false,
      notifyEnabled: false,
      notifyBusy: false
    },

    onLoad(query) {
      if (this.data.pageKey) return
      const key = String((query && query.pageKey) || 'home')
      this.setData({
        pageKey: key,
        pagePath: key === 'home' ? 'pages/index/index' : `pages/diy/diy?pageKey=${key}`
      })
    },

    onShow() {
      this.load()
    },

    onPullDownRefresh() {
      this.load().then(
        () => wx.stopPullDownRefresh(),
        () => wx.stopPullDownRefresh()
      )
    },

    load() {
      this.setData({ loading: true, error: '', forbidden: false, forbiddenMessage: '' })
      return getApp()
        .whenReady()
        .then((loginResult) => {
          if (!loginResult) {
            throw new Error(getApp().globalData.loginError || '登录失败')
          }
          const templates = (loginResult.subscribe_template_ids || []).slice(0, 3)
          this.setData({ subscribeTemplates: templates })
          return request('/page/access', {
            data: { page_key: this.data.pageKey, app_id: appId }
          })
        })
        .then((state) => {
          if (!state.allowed) {
            this.setData({
              forbidden: true,
              forbiddenMessage: state.reason || '该页面需要授权访问'
            })
            return null
          }
          return Promise.all([
            request('/page', { data: { page_key: this.data.pageKey, app_id: appId } }),
            request('/albums')
          ])
        })
        .then((result) => {
          if (!result) return
          this.applyPage(result[0])
          this.setData({ albums: result[1].albums || [] })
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
          this.setData({ loading: false })
        })
    },

    applyPage(pageData) {
      const config = pageData && pageData.config ? pageData.config : {}
      const theme = Object.assign({}, DEFAULT_THEME, config.theme || {})
      const source = Array.isArray(config.components) ? config.components : []
      const components = source.map((item, index) => normalizeComponent(item, index, theme)).filter(Boolean)
      const title = config.title || (pageData && pageData.title) || (this.data.pageKey === 'home' ? '相册' : '页面')
      const hasSubscribeBlock = components.some((item) => item.type === 'subscribe')
      this.setData({
        theme,
        pageTitle: title,
        components: components.length
          ? components
          : this.data.pageKey === 'home'
            ? FALLBACK_COMPONENTS
            : [],
        hasSubscribeBlock
      })
      wx.setNavigationBarTitle({ title })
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
      const raw = event.currentTarget.dataset.templates || ''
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
      const query = this.data.pageKey === 'home' ? '' : `?pageKey=${this.data.pageKey}`
      return {
        title: this.data.pageTitle || '相册',
        path: `/pages/diy/diy${query}`
      }
    },

    onShareTimeline() {
      const query = this.data.pageKey === 'home' ? '' : `?pageKey=${this.data.pageKey}`
      return {
        title: this.data.pageTitle || '相册',
        query
      }
    },

    enterAlbum(bindingId) {
      wx.showLoading({ title: '打开中' })
      request(`/access/${bindingId}`)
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
          wx.navigateTo({
            url: `/pages/album/album?bindingId=${bindingId}`
          })
        })
        .catch((error) => {
          wx.showToast({ title: error.message || '打开失败', icon: 'none' })
        })
        .then(() => {
          wx.hideLoading()
        })
    }
  }
}

module.exports = { createDiyPage }
