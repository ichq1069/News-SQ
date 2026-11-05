const uiTheme = require('../../utils/ui-theme')

Component({
  properties: {
    text: { type: String, value: '加载中' },
    showText: { type: Boolean, value: true }
  },

  data: {
    style: 'spinner'
  },

  lifetimes: {
    attached() {
      this.sync(true)
    }
  },

  pageLifetimes: {
    show() {
      this.sync(false)
    }
  },

  methods: {
    sync(force) {
      uiTheme.ensure(force)
        .then(() => {
          const config = uiTheme.currentLoading()
          if (config.style !== this.data.style) {
            this.setData({ style: config.style })
          }
        })
        .catch(() => {})
    }
  }
})
