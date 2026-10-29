const theme = require('../utils/theme')

const TABS = [
  { pagePath: 'pages/index/index', code: 'INDEX', text: '首页' },
  { pagePath: 'pages/mine/mine', code: 'MINE', text: '我的' }
]

Component({
  data: {
    list: TABS,
    selected: 0,
    theme: 'light'
  },
  attached() {
    this.setData({ theme: theme.resolve(theme.readMode()) })
    this.syncSelected()
    if (typeof wx !== 'undefined' && wx.nextTick) {
      wx.nextTick(() => this.syncSelected())
    }
  },
  pageLifetimes: {
    show() {
      this.setData({ theme: theme.resolve(theme.readMode()) })
      this.syncSelected()
    }
  },
  methods: {
    syncSelected() {
      const pages = getCurrentPages()
      if (!pages.length) return
      const route = pages[pages.length - 1].route
      const index = this.data.list.findIndex((tab) => tab.pagePath === route)
      if (index >= 0 && index !== this.data.selected) {
        this.setData({ selected: index })
      }
    },
    onTap(e) {
      const index = Number(e.currentTarget.dataset.index)
      const tab = this.data.list[index]
      if (!tab || index === this.data.selected) return
      this.setData({ selected: index })
      wx.switchTab({ url: '/' + tab.pagePath })
    }
  }
})
