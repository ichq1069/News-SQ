const config = require('../../config')
const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

Page({
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    version: config.version || '',
    officialBound: false,
    officialAccounts: [],
    officialAccountsLabel: '',
    bindOpen: false,
    bindLoading: false,
    bindQr: '',
    bindServiceName: '',
    bindHint: ''
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
  },

  openOfficialBind() {
    this.setData({ bindOpen: true })
    this.refreshOfficialBind()
  },

  closeOfficialBind() {
    this.setData({ bindOpen: false })
  },

  refreshOfficialBind() {
    if (this.data.bindLoading) return Promise.resolve()
    this.setData({ bindLoading: true })
    return request('/bind/official')
      .then((data) => {
        const accounts = data.accounts || []
        const bound = Boolean(data.bound)
        this.setData({
          bindLoading: false,
          officialBound: bound,
          officialAccounts: accounts,
          officialAccountsLabel: accounts.map((item) => item.name).join(' · ') || (bound ? '已关联公众号' : ''),
          bindQr: data.qr_url || '',
          bindServiceName: (data.service && data.service.name) || '服务号',
          bindHint: bound ? '已关联，无需来回切换' : '扫码关注后自动关联，无需来回切换'
        })
      })
      .catch((error) => {
        this.setData({ bindLoading: false, bindHint: error.message || '加载失败' })
      })
  },

  noop() {},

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
