const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    url: ''
  },

  onLoad(query) {
    const url = decodeURIComponent(query.url || '')
    this.setData({ url })
    if (!url) {
      wx.showToast({ title: '链接无效', icon: 'none' })
    }
  }
})
