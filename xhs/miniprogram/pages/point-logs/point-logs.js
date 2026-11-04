const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

function formatPointTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function decoratePointLogs(logs) {
  if (!Array.isArray(logs)) return []
  return logs.map((item) =>
    Object.assign({}, item, {
      display_delta: `${Number(item.delta) > 0 ? '+' : ''}${Number(item.delta) || 0}`,
      display_time: formatPointTime(item.created_at)
    })
  )
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    points: 0,
    pointStreak: 0,
    pointTotal: 0,
    pointLogs: [],
    todayChecked: false
  },

  onShow() {
    this.load()
  },

  onPullDownRefresh() {
    this.load().then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  load() {
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request('/points')
      })
      .then((points) => {
        this.setData({
          loading: false,
          points: points.balance || 0,
          pointStreak: points.streak || 0,
          pointTotal: points.total_earned || 0,
          todayChecked: Boolean(points.today_checked),
          pointLogs: decoratePointLogs(points.logs)
        })
      })
      .catch((error) => {
        this.setData({
          loading: false,
          error: error.message || '积分记录加载失败'
        })
      })
  },

  onShareAppMessage() {
    return { title: '我的相册', path: '/pages/index/index' }
  }
})
