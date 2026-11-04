const { createDiyPage } = require('../../utils/diy-page')

const page = createDiyPage('home')
const originalOnShow = page.onShow

page.onShow = function onShow() {
  if (typeof this.getTabBar === 'function') {
    const tabBar = this.getTabBar()
    if (tabBar) {
      const list = tabBar.data.list || []
      let index = -1
      for (let i = 0; i < list.length; i += 1) {
        if (list[i].type === 'home' || String(list[i].page_path || '').indexOf('pages/index') === 0) {
          index = i
          break
        }
      }
      if (index < 0) index = 0
      tabBar.setData({ selected: index })
    }
  }
  if (originalOnShow) originalOnShow.call(this)
}

page.behaviors = [require('../../utils/ui-theme-behavior')]
Page(page)
