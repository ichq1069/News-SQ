const uiTheme = require('../../utils/ui-theme')

Component({
  properties: {
    text: { type: String, value: '加载中' },
    showText: { type: Boolean, value: true }
  },

  data: {
    style: 'cube',
    image: ''
  },

  lifetimes: {
    attached() {
      this.sync()
      uiTheme.ensure()
        .then(() => this.sync())
        .catch(() => {})
    }
  },

  pageLifetimes: {
    show() {
      this.sync()
    }
  },

  methods: {
    sync() {
      const config = uiTheme.currentLoading()
      if (config.style !== this.data.style || config.image !== this.data.image) {
        this.setData(config)
      }
    }
  }
})
