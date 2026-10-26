const { request } = require('../../utils/api')
const config = require('../../config')

Page({
  data: {
    bindingId: 0,
    albumName: '',
    adUnitId: '',
    nonce: '',
    loading: true,
    unlocking: false,
    error: ''
  },

  onLoad(query) {
    this.setData({
      bindingId: Number(query.bindingId || 0),
      albumName: decodeURIComponent(query.name || '')
    })
    this.prepare()
  },

  onUnload() {
    if (this.ad) {
      this.ad.destroy()
      this.ad = null
    }
  },

  async prepare() {
    this.setData({ loading: true, error: '' })
    try {
      const loginResult = await getApp().whenReady()
      if (!loginResult) {
        throw new Error(getApp().globalData.loginError || '登录失败')
      }
      const adUnitId = loginResult.ad_unit_id || config.adUnitId || ''
      const nonce = await request('/unlock/nonce', {
        method: 'POST',
        data: { binding_id: this.data.bindingId }
      })
      this.setData({ adUnitId, nonce: nonce.nonce, loading: false })
      if (adUnitId) {
        this.initAd(adUnitId)
      } else {
        this.setData({ error: '未配置广告位，暂时无法解锁' })
      }
    } catch (error) {
      this.setData({ loading: false, error: error.message || '准备解锁失败' })
    }
  },

  initAd(adUnitId) {
    if (!wx.createRewardedVideoAd) {
      this.setData({ error: '当前微信版本不支持激励视频' })
      return
    }
    if (this.ad) this.ad.destroy()
    this.ad = wx.createRewardedVideoAd({ adUnitId })
    this.ad.onError((error) => {
      this.setData({ error: error.errMsg || '广告加载失败' })
    })
    this.ad.onClose((result) => {
      if (result && result.isEnded) {
        this.confirmUnlock()
        return
      }
      wx.showToast({ title: '需看完广告才能解锁', icon: 'none' })
    })
    this.ad.load().catch(() => {})
  },

  watchAd() {
    if (!this.ad) {
      this.setData({ error: '广告未就绪，请重试' })
      return
    }
    this.ad.show().catch(() => {
      this.ad.load().then(() => this.ad.show()).catch(() => {
        this.setData({ error: '广告加载失败，请稍后重试' })
      })
    })
  },

  async confirmUnlock() {
    if (this.data.unlocking) return
    this.setData({ unlocking: true, error: '' })
    try {
      const data = await request('/unlock', {
        method: 'POST',
        data: {
          binding_id: this.data.bindingId,
          nonce: this.data.nonce,
          ad_unit_id: this.data.adUnitId
        }
      })
      wx.redirectTo({
        url: `/pages/webview/webview?url=${encodeURIComponent(data.url)}`
      })
    } catch (error) {
      this.setData({ unlocking: false, error: error.message || '解锁失败' })
      this.prepare()
    }
  }
})
