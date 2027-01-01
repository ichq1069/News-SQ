Component({
  options: {
    multipleSlots: true,
    styleIsolation: 'isolated'
  },
  properties: {
    open: {
      type: Boolean,
      value: false
    },
    side: {
      type: String,
      value: 'left'
    },
    width: {
      type: String,
      value: '78vw'
    },
    title: {
      type: String,
      value: ''
    },
    desc: {
      type: String,
      value: ''
    },
    showClose: {
      type: Boolean,
      value: true
    },
    zIndex: {
      type: Number,
      value: 900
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
    noop() {},
    onClose() {
      this.triggerEvent('close')
    }
  }
})
