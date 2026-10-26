const { request, subscribe } = require('../../utils/api')

Page({
  data: {
    loading: true,
    albums: [],
    error: '',
    subscribeTemplates: [],
    notifyEnabled: false,
    notifyBusy: false
  },

  onShow() {
    this.load()
  },

  onPullDownRefresh() {
    this.load().finally(() => wx.stopPullDownRefresh())
  },

  async load() {
    this.setData({ loading: true, error: '' })
    try {
      const loginResult = await getApp().whenReady()
      if (!loginResult) {
        throw new Error(getApp().globalData.loginError || '登录失败')
      }
      const templates = (loginResult.subscribe_template_ids || []).slice(0, 3)
      this.setData({ subscribeTemplates: templates })
      const data = await request('/albums')
      this.setData({ albums: data.albums || [] })
    } catch (error) {
      this.setData({ error: error.message || '加载失败' })
    } finally {
      this.setData({ loading: false })
    }
  },

  async enableNotify() {
    const ids = this.data.subscribeTemplates
    if (!ids.length || this.data.notifyBusy) return
    this.setData({ notifyBusy: true })
    wx.requestSubscribeMessage({
      tmplIds: ids,
      success: async (res) => {
        const items = ids
          .map((id) => ({ template_id: id, status: res[id] }))
          .filter((item) => ['accept', 'reject', 'ban'].includes(item.status))
        try {
          if (items.length) {
            await subscribe(items, 'pages/index/index')
          }
          this.setData({ notifyEnabled: (res[ids[0]] || '') === 'accept' })
          wx.showToast({ title: items.length ? '已记录通知设置' : '未选择模板', icon: 'none' })
        } catch (error) {
          wx.showToast({ title: error.message || '设置失败', icon: 'none' })
        } finally {
          this.setData({ notifyBusy: false })
        }
      },
      fail: (error) => {
        this.setData({ notifyBusy: false })
        wx.showToast({ title: error.errMsg || '开启失败', icon: 'none' })
      }
    })
  },

  handleTap(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    if (item.unlocked) {
      this.enterAlbum(item.id)
      return
    }
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${item.id}&name=${encodeURIComponent(item.album_name || '')}`
    })
  },

  async enterAlbum(bindingId) {
    wx.showLoading({ title: '打开中' })
    try {
      const data = await request(`/access/${bindingId}`)
      wx.navigateTo({
        url: `/pages/webview/webview?url=${encodeURIComponent(data.url)}`
      })
    } catch (error) {
      wx.showToast({ title: error.message || '打开失败', icon: 'none' })
    } finally {
      wx.hideLoading()
    }
  }
})
