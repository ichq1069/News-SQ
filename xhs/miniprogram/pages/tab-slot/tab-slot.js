const { createDiyPage } = require('../../utils/diy-page')

const page = createDiyPage('')
const originalOnLoad = page.onLoad

page.onLoad = function onLoad(query) {
  const app = getApp()
  const tabs = (app.globalData && app.globalData.tabBarTabs) || []
  const pageKey = String(((tabs[0] || {}).page_key) || 'home')
  this.setData({ pageKey: pageKey })
  originalOnLoad.call(this, { pageKey: pageKey })
}

Page(page)
