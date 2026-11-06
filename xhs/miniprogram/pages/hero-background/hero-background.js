const theme = require('../../utils/theme')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')
const heroBackground = require('../../utils/hero-background')
const { uploadProfileBackground, clearProfileBackground } = require('../../utils/api')

Page({
  behaviors: [uiThemeBehavior],

  data: {
    themeClass: theme.initialClass(),
    gradients: [],
    selectedId: heroBackground.DEFAULT_ID,
    previewStyle: '',
    previewDark: false
  },

  onLoad() {
    this.applyTheme()
  },

  onShow() {
    this.applyTheme()
  },

  applyTheme() {
    const dark = theme.apply(theme.readMode()) === 'dark'
    this.setData({
      themeClass: dark ? 'theme-dark' : 'theme-light',
      previewDark: dark
    })
    this.syncSelection(dark)
  },

  syncSelection(dark) {
    const stored = heroBackground.getSelectedId()
    const selectedId = stored || heroBackground.DEFAULT_ID
    const css = heroBackground.resolveGradient(selectedId, dark)
    const gradients = heroBackground.list().map((item) => ({
      id: item.id,
      name: item.name,
      swatch: dark && item.dark ? item.dark : item.light
    }))
    this.setData({
      gradients,
      selectedId,
      previewStyle: css ? `background: ${css};` : ''
    })
  },

  selectGradient(event) {
    const id = event.currentTarget.dataset.id
    if (!id) return
    heroBackground.setSelectedId(id)
    this.clearImageBackground()
    const css = heroBackground.resolveGradient(id, this.data.previewDark)
    this.setData({
      selectedId: id,
      previewStyle: css ? `background: ${css};` : ''
    })
    wx.showToast({ title: '已应用', icon: 'none', duration: 800 })
  },

  clearImageBackground() {
    const app = getApp()
    const profile = (app.globalData && app.globalData.profile) || null
    if (!profile || !profile.background_url) return
    profile.background_url = ''
    clearProfileBackground().catch(() => null)
  },

  pickImage() {
    const upload = (filePath) => {
      if (!filePath) return
      wx.showLoading({ title: '上传中', mask: true })
      uploadProfileBackground(filePath)
        .then((res) => {
          wx.hideLoading()
          const url = (res && res.background_url) || ''
          if (!url) {
            wx.showToast({ title: '上传失败', icon: 'none' })
            return
          }
          heroBackground.clearSelected()
          const app = getApp()
          app.globalData = app.globalData || {}
          app.globalData.profile = app.globalData.profile || {}
          app.globalData.profile.background_url = url
          wx.navigateBack()
        })
        .catch((error) => {
          wx.hideLoading()
          wx.showToast({ title: (error && error.message) || '上传失败', icon: 'none' })
        })
    }
    const crop = (filePath) => {
      wx.navigateTo({
        url: `/pages/image-crop/image-crop?type=background&path=${encodeURIComponent(filePath)}`,
        events: {
          done: upload
        }
      })
    }
    if (wx.chooseMedia) {
      wx.chooseMedia({
        count: 1,
        mediaType: ['image'],
        sizeType: ['compressed'],
        success: (res) => {
          const file = res.tempFiles && res.tempFiles[0]
          if (file && file.tempFilePath) crop(file.tempFilePath)
        }
      })
      return
    }
    wx.chooseImage({
      count: 1,
      sizeType: ['compressed'],
      success: (res) => {
        const filePath = res.tempFilePaths && res.tempFilePaths[0]
        if (filePath) crop(filePath)
      }
    })
  },

  resetAll() {
    wx.showLoading({ title: '恢复中', mask: true })
    clearProfileBackground()
      .then(() => {
        heroBackground.clearSelected()
        const app = getApp()
        if (app.globalData && app.globalData.profile) {
          app.globalData.profile.background_url = ''
        }
        wx.hideLoading()
        wx.navigateBack()
      })
      .catch((error) => {
        wx.hideLoading()
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
      })
  }
})
