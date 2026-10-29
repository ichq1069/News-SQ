const { createDiyPage } = require('../../utils/diy-page')

const page = createDiyPage('home')
const originalOnShow = page.onShow

page.onShow = function onShow() {
  if (typeof this.getTabBar === 'function') {
    const tabBar = this.getTabBar()
    if (tabBar) tabBar.setData({ selected: 0 })
  }
  if (originalOnShow) originalOnShow.call(this)
}

Page(page)
