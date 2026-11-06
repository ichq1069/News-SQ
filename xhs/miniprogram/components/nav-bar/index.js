Component({
  properties: {
    title: {
      type: String,
      value: ''
    },
    showBack: {
      type: Boolean,
      value: true
    }
  },

  data: {
    statusBarHeight: 20
  },

  lifetimes: {
    attached() {
      let statusBarHeight = 20
      try {
        const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
        statusBarHeight = (info && info.statusBarHeight) || 20
      } catch (error) {
        statusBarHeight = 20
      }
      this.setData({ statusBarHeight })
    }
  },

  methods: {
    onBack() {
      const pages = getCurrentPages()
      if (pages && pages.length > 1) {
        wx.navigateBack()
        return
      }
      wx.switchTab({ url: '/pages/index/index' })
    }
  }
})
