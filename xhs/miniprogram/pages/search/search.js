const { request } = require('../../utils/api')
const prefetch = require('../../utils/prefetch')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    keyword: '',
    loading: true,
    error: '',
    albums: [],
    allAlbums: [],
    results: []
  },

  onLoad(query) {
    const keyword = (query && query.keyword) || ''
    if (keyword) this.setData({ keyword })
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
        const all = (data.albums || []).filter((item) => item.searchable !== false)
        const albums = all.filter((item) => item.search_visible !== false)
        this.setData({ albums, allAlbums: all, loading: false })
        this.applyFilter(this.data.keyword, all, albums)
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '加载失败' })
      })
  },

  onInput(event) {
    const keyword = event.detail.value || ''
    this.setData({ keyword })
    if (this._searchTimer) clearTimeout(this._searchTimer)
    this._searchTimer = setTimeout(() => {
      this.applyFilter(keyword, this.data.allAlbums, this.data.albums)
    }, 200)
  },

  applyFilter(keyword, searchableAlbums, visibleAlbums) {
    const query = String(keyword || '').trim().toLowerCase()
    const pool = query ? searchableAlbums || [] : visibleAlbums || []
    const results = query
      ? pool.filter((item) => {
          const text = `${item.album_name || ''} ${item.account_name || ''} ${item.keyword || ''}`.toLowerCase()
          return text.indexOf(query) >= 0
        })
      : pool
    this.setData({
      results: results.map((item, index) =>
        Object.assign({}, item, {
          no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
        })
      )
    })
  },

  openAlbum(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    const name = encodeURIComponent(item.album_name || '')
    if (item.unlocked) {
      const scene = (getApp().globalData && getApp().globalData.entryScene) || ''
      prefetch.prefetchAccess(item.id).catch(() => null)
      prefetch.prefetchAlbumFirstPage(item.id, scene).catch(() => null)
      wx.navigateTo({ url: `/pages/album/album?bindingId=${item.id}&name=${name}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${item.id}&name=${name}` })
  },

  onShareAppMessage() {
    const keyword = String(this.data.keyword || '').trim()
    const query = keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''
    return { title: keyword ? `搜索：${keyword}` : '搜索相册', path: `/pages/search/search${query}` }
  },

  onShareTimeline() {
    const keyword = String(this.data.keyword || '').trim()
    return { title: keyword ? `搜索：${keyword}` : '搜索相册', query: keyword ? `keyword=${encodeURIComponent(keyword)}` : '' }
  }
})
