const theme = require('../utils/theme')

const DEFAULT_TABS = [
  { type: 'home', page_path: 'pages/index/index', text: '首页', icon: 'home', visible: true },
  { type: 'mine', page_path: 'pages/mine/mine', text: '我的', icon: 'user', visible: true }
]

Component({
  data: {
    list: DEFAULT_TABS,
    selected: 0,
    theme: 'light'
  },
  attached() {
    this.setData({ theme: theme.resolve(theme.readMode()) })
    this.syncTabs()
    this.syncSelected()
    if (typeof wx !== 'undefined' && wx.nextTick) {
      wx.nextTick(() => this.syncSelected())
    }
  },
  pageLifetimes: {
    show() {
      this.setData({ theme: theme.resolve(theme.readMode()) })
      this.syncTabs()
      this.syncSelected()
    }
  },
  methods: {
    syncTabs() {
      const app = getApp()
      const tabs = (app && app.globalData && app.globalData.tabBarTabs) || null
      if (Array.isArray(tabs) && tabs.length >= 2) {
        const visible = tabs.filter((tab) => tab && tab.visible !== false)
        if (visible.length >= 2) {
          this.setData({ list: visible })
          return
        }
      }
      this.setData({ list: DEFAULT_TABS })
    },
    syncSelected() {
      const pages = getCurrentPages()
      if (!pages.length) return
      const route = pages[pages.length - 1].route
      const list = this.data.list
      let index = list.findIndex((tab) => tab.page_path === route)
      if (index < 0) {
        index = list.findIndex((tab) => {
          const path = String(tab.page_path || '')
          return path && route.indexOf(path) === 0
        })
      }
      if (index >= 0 && index !== this.data.selected) {
        this.setData({ selected: index })
      }
    },
    onTap(e) {
      const index = Number(e.currentTarget.dataset.index)
      const tab = this.data.list[index]
      if (!tab || index === this.data.selected) return
      this.setData({ selected: index })
      wx.switchTab({ url: '/' + tab.page_path })
    }
  }
})
