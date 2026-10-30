const { createDiyPage } = require('../../utils/diy-page')

const page = createDiyPage('')
const originalOnLoad = page.onLoad
const originalOnShow = page.onShow

page.onLoad = function onLoad(query) {
  const app = getApp()
  const tabs = (app.globalData && app.globalData.tabBarTabs) || []
  const tab = tabs[2]
  if (!tab || tab.visible === false || !tab.page_key) {
    wx.reLaunch({ url: '/pages/index/index' })
    return
  }
  this.setData({ pageKey: String(tab.page_key) })
  originalOnLoad.call(this, { pageKey: String(tab.page_key) })
}

page.onShow = function onShow() {
  if (typeof this.getTabBar === 'function') {
    const tabBar = this.getTabBar()
    if (tabBar) tabBar.setData({ selected: 2 })
  }
  if (originalOnShow) originalOnShow.call(this)
}

Page(page)
