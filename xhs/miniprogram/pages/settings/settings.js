const config = require('../../config')
const theme = require('../../utils/theme')

Page({
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    version: config.version || ''
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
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

  copyHomePath() {
    wx.setClipboardData({
      data: '/pages/index/index',
      success: () => wx.showToast({ title: '路径已复制', icon: 'none' })
    })
  },

  goAbout() {
    wx.navigateTo({ url: '/pages/about/about' })
  },

  onShareAppMessage() {
    return { title: '我的相册', path: '/pages/index/index' }
  }
})
