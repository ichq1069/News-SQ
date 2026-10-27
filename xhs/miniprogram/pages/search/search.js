const { request } = require('../../utils/api')

Page({
  data: {
    keyword: '',
    loading: true,
    error: '',
    albums: [],
    results: []
  },

  onLoad() {
    this.load()
  },

  load() {
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request('/status')
      })
      .then((data) => {
        const albums = data.albums || []
        this.setData({ albums, loading: false })
        this.applyFilter(this.data.keyword, albums)
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '加载失败' })
      })
  },

  onInput(event) {
    const keyword = event.detail.value || ''
    this.setData({ keyword })
    this.applyFilter(keyword, this.data.albums)
  },

  applyFilter(keyword, albums) {
    const query = String(keyword || '').trim().toLowerCase()
    const results = query
      ? albums.filter((item) => {
          const text = `${item.album_name || ''} ${item.account_name || ''} ${item.keyword || ''}`.toLowerCase()
          return text.indexOf(query) >= 0
        })
      : albums
    this.setData({ results })
  },

  openAlbum(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    const name = encodeURIComponent(item.album_name || '')
    if (item.unlocked) {
      wx.navigateTo({ url: `/pages/album/album?bindingId=${item.id}&name=${name}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${item.id}&name=${name}` })
  }
})
