const { fetchSpendItems, spendPoints } = require('../../utils/api')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    balance: 0,
    items: [],
    busy: false
  },

  onLoad() {
    this.loadItems()
  },

  onShow() {
    if (!this.data.loading) this.loadItems()
  },

  loadItems() {
    this.setData({ loading: true, error: '' })
    fetchSpendItems()
      .then((data) => {
        this.setData({
          loading: false,
          balance: data.balance || 0,
          items: data.items || []
        })
      })
      .catch((error) => {
        this.setData({
          loading: false,
          error: (error && error.message) || '加载失败'
        })
      })
  },

  retry() {
    this.loadItems()
  },

  handleSpend(event) {
    if (this.data.busy) return
    const itemId = event.currentTarget.dataset.id
    const item = this.data.items.find((s) => s.id === itemId)
    if (!item || !item.affordable) return
    wx.showModal({
      title: '确认兑换',
      content: `使用 ${item.cost} 积分兑换「${item.name}」？`,
      success: (res) => {
        if (!res.confirm) return
        this.setData({ busy: true })
        spendPoints(itemId, 1)
          .then((data) => {
            this.setData({
              busy: false,
              balance: data.balance || 0,
              items: (data.spend_items && data.spend_items.items) || this.data.items.map((s) => ({
                ...s,
                affordable: (data.balance || 0) >= s.cost
              }))
            })
            wx.showToast({ title: '兑换成功', icon: 'success' })
            this.loadItems()
          })
          .catch((error) => {
            this.setData({ busy: false })
            wx.showToast({ title: (error && error.message) || '兑换失败', icon: 'none' })
          })
      }
    })
  },

  onShareAppMessage() {
    return { title: '积分兑换', path: '/pages/point-shop/point-shop' }
  },

  onShareTimeline() {
    return { title: '积分兑换', query: '' }
  }
})
