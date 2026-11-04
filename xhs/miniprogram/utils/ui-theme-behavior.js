const uiTheme = require('./ui-theme')

module.exports = Behavior({
  data: { uiStyle: '' },
  lifetimes: {
    attached() {
      this.setData({ uiStyle: uiTheme.currentStyle() })
      uiTheme.ensure().then((style) => {
        if (style !== this.data.uiStyle) this.setData({ uiStyle: style })
      }).catch(() => {})
    }
  },
  pageLifetimes: {
    show() {
      const style = uiTheme.currentStyle()
      if (style !== this.data.uiStyle) this.setData({ uiStyle: style })
    }
  }
})
