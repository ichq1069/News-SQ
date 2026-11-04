const { readFavorites } = require('../../utils/library')
const prefetch = require('../../utils/prefetch')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    favorites: [],
    themeClass: theme.initialClass()
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    this.loadFavorites()
  },

  loadFavorites() {
    const localFavorites = readFavorites()
    this.setData({ favorites: [] })
    if (!localFavorites.length) return
    prefetch.fetchAlbums().then((result) => {
      const albums = (result && result.albums) || []
      const visibleIds = new Set(albums.map((a) => Number(a.id)))
      const favorites = localFavorites
        .filter((fav) => visibleIds.has(Number(fav.bindingId)))
        .map((fav, index) => {
          const album = albums.find((a) => Number(a.id) === Number(fav.bindingId))
          return {
            ...fav,
            unlocked: album ? album.unlocked : false,
            album_name: album ? album.album_name : fav.albumName,
            no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
          }
        })
      this.setData({ favorites })
    }).catch(() => {
      this.setData({
        favorites: localFavorites.map((item, index) => ({
          ...item,
          no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
        }))
      })
    })
  },

  openFavorite(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    const bindingId = Number(item.bindingId)
    if (!bindingId) return
    const name = encodeURIComponent(item.albumName || item.album_name || '')
    if (item.unlocked) {
      const scene = (getApp().globalData && getApp().globalData.entryScene) || ''
      prefetch.prefetchAccess(bindingId).catch(() => null)
      prefetch.prefetchAlbumFirstPage(bindingId, scene).catch(() => null)
      wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}&name=${name}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${name}` })
  }
})
