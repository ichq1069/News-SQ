const { request, subscribe } = require('../../utils/api')
const {
  readHistory,
  clearHistory,
  readFavorites
} = require('../../utils/library')

Page({
  data: {
    loading: true,
    error: '',
    unionidBound: false,
    albums: [],
    unlockedCount: 0,
    favorites: [],
    history: [],
    templates: [],
    notifyEnabled: false,
    notifyBusy: false
  },

  onShow() {
    this.refreshLocal()
    this.load()
  },

  onPullDownRefresh() {
    this.load().then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  refreshLocal() {
    this.setData({
      favorites: readFavorites(),
      history: readHistory()
    })
  },

  load() {
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        this.setData({
          templates: (loginResult.subscribe_template_ids || []).slice(0, 3),
          unionidBound: Boolean(loginResult.unionid_bound)
        })
        return request('/status')
      })
      .then((data) => {
        const albums = data.albums || []
        this.setData({
          albums,
          unlockedCount: albums.filter((item) => item.unlocked).length,
          unionidBound: Boolean(data.unionid_bound),
          loading: false
        })
      })
      .catch((error) => {
        this.setData({
          loading: false,
          error: error.message || '加载失败'
        })
      })
  },

  enableNotify() {
    const ids = this.data.templates
    if (!ids.length) {
      wx.showToast({ title: '后台未配置订阅模板', icon: 'none' })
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
          .then(() => {
            const accepted = ids.some((id) => res[id] === 'accept')
            this.setData({ notifyEnabled: accepted })
            wx.showToast({ title: accepted ? '已开启通知' : '未开启通知', icon: 'none' })
          })
          .catch((error) => {
            wx.showToast({ title: error.message || '设置失败', icon: 'none' })
          })
          .then(() => this.setData({ notifyBusy: false }))
      },
      fail: (error) => {
        this.setData({ notifyBusy: false })
        wx.showToast({ title: error.errMsg || '开启失败', icon: 'none' })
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
    const name = encodeURIComponent((album && album.album_name) || item.albumName || '')
    if (album && album.unlocked) {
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

  goSearch() {
    wx.navigateTo({ url: '/pages/search/search' })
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
    return { title: '我的相册', path: '/pages/index/index' }
  },

  onShareTimeline() {
    return { title: '我的相册' }
  }
})
