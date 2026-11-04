const { createDiyPage } = require('../../utils/diy-page')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const pageOptions = createDiyPage('')
pageOptions.behaviors = [uiThemeBehavior]
Page(pageOptions)
