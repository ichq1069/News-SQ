const { fetchComebackSubscribe, subscribe } = require('../../utils/api')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    loading: true,
    error: '',
    title: '订阅到货提醒',
    miniTemplateId: '',
    officialUrl: '',
    officialHint: '',
    miniAccepted: false,
    busy: false
  },

  onLoad() {
    this.loadInfo()
  },

  loadInfo() {
    this.setData({ loading: true, error: '' })
    fetchComebackSubscribe()
      .then((data) => {
        const title = String((data && data.title) || '').trim() || '订阅到货提醒'
        if (wx.setNavigationBarTitle) wx.setNavigationBarTitle({ title })
        this.setData({
          loading: false,
          title,
          miniTemplateId: (data && data.mini_template_id) || '',
          officialUrl: (data && data.official_url) || '',
          officialHint: (data && data.official_hint) || ''
        })
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  subscribeMini() {
    const id = this.data.miniTemplateId
    if (!id) {
      wx.showToast({ title: '暂未配置小程序提醒', icon: 'none' })
      return
    }
    if (this.data.busy) return
    this.setData({ busy: true })
    wx.requestSubscribeMessage({
      tmplIds: [id],
      success: (res) => {
        const status = res[id]
        if (!['accept', 'reject', 'ban'].includes(status)) {
          this.setData({ busy: false })
          return
        }
        subscribe([{ template_id: id, status }], 'pages/comeback/comeback', 'comeback')
          .then(() => {
            this.setData({ miniAccepted: status === 'accept', busy: false })
            wx.showToast({
              title: status === 'accept' ? '订阅成功' : '未开启提醒',
              icon: 'none'
            })
          })
          .catch((error) => {
            this.setData({ busy: false })
            wx.showToast({ title: (error && error.message) || '订阅失败', icon: 'none' })
          })
      },
      fail: () => {
        this.setData({ busy: false })
        wx.showToast({ title: '订阅失败，请稍后重试', icon: 'none' })
      }
    })
  },

  subscribeOfficial() {
    const url = this.data.officialUrl
    if (!url) return
    wx.navigateTo({
      url: `/pages/webview/webview?url=${encodeURIComponent(url)}`
    })
  }
})
