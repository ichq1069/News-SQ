const { request } = require('../../utils/api')
const { recordHistory, isFavorite, toggleFavorite } = require('../../utils/library')

const PAGE_SIZE = 30

Page({
  data: {
    bindingId: 0,
    albumName: '',
    images: [],
    left: [],
    right: [],
    page: 1,
    total: 0,
    loading: true,
    loadingMore: false,
    hasMore: false,
    error: '',
    favorite: false
  },

  onLoad(query) {
    const bindingId = Number(query.bindingId || 0)
    const albumName = decodeURIComponent(query.name || '')
    this.setData({ bindingId, albumName })
    if (albumName) {
      wx.setNavigationBarTitle({ title: albumName })
    }
    recordHistory({ bindingId, albumName })
    this.setData({ favorite: isFavorite(bindingId) })
    this.load(true)
  },

  onShow() {
    if (this.data.bindingId) {
      this.setData({ favorite: isFavorite(this.data.bindingId) })
    }
  },

  onPullDownRefresh() {
    this.load(true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  onReachBottom() {
    if (this.data.hasMore && !this.data.loadingMore) {
      this.load(false)
    }
  },

  splitColumns(images) {
    const left = []
    const right = []
    images.forEach((item, index) => {
      if (index % 2 === 0) left.push(item)
      else right.push(item)
    })
    return { left, right }
  },

  load(reset) {
    const page = reset ? 1 : this.data.page + 1
    this.setData(reset ? { loading: true, error: '' } : { loadingMore: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request(`/albums/${this.data.bindingId}/images`, {
          data: { page, page_size: PAGE_SIZE }
        })
      })
      .then((data) => {
        const images = reset
          ? data.items || []
          : this.data.images.concat(data.items || [])
        const columns = this.splitColumns(images)
        const total = Number(data.total || images.length)
        this.setData({
          images,
          left: columns.left,
          right: columns.right,
          total,
          page,
          hasMore: images.length < total && (data.items || []).length > 0,
          loading: false,
          loadingMore: false
        })
        if (data.album_name && data.album_name !== this.data.albumName) {
          this.setData({ albumName: data.album_name })
          wx.setNavigationBarTitle({ title: data.album_name })
          recordHistory({ bindingId: this.data.bindingId, albumName: data.album_name })
        }
      })
      .catch((error) => {
        this.setData({
          loading: false,
          loadingMore: false,
          error: error.message || '相册加载失败'
        })
      })
  },

  preview(event) {
    const url = event.currentTarget.dataset.url
    const urls = this.data.images.map((item) => item.url).filter(Boolean)
    if (!urls.length) return
    wx.previewImage({ current: url, urls })
  },

  toggleFavorite() {
    const favorite = toggleFavorite({
      bindingId: this.data.bindingId,
      albumName: this.data.albumName
    })
    this.setData({ favorite })
    wx.showToast({ title: favorite ? '已收藏' : '已取消收藏', icon: 'none' })
  },

  goUnlock() {
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    })
  },

  onShareAppMessage() {
    return {
      title: this.data.albumName || '相册',
      path: `/pages/album/album?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    }
  },

  onShareTimeline() {
    return {
      title: this.data.albumName || '相册',
      query: `bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    }
  }
})
