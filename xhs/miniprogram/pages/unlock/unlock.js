const { request } = require('../../utils/api')
const config = require('../../config')

Page({
  data: {
    bindingId: 0,
    albumName: '',
    adUnitId: '',
    adUnits: [],
    adIndex: 0,
    nonce: '',
    loading: true,
    unlocking: false,
    clicked: false,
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

  prepare() {
    this.setData({ loading: true, error: '', clicked: false })
    getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const units = (loginResult.ad_units || [])
          .map((item) => String(item && item.ad_unit_id ? item.ad_unit_id : ''))
          .filter(Boolean)
        if (!units.length) {
          const fallback = loginResult.ad_unit_id || config.adUnitId || ''
          if (fallback) units.push(fallback)
        }
        const adUnitId = units[0] || ''
        return request(`/access/${this.data.bindingId}`)
          .then((data) => ({ opened: data }))
          .catch(() => null)
          .then((opened) => {
            if (opened) {
              this.openAlbum(opened.opened)
              return null
            }
            return request('/unlock/nonce', {
              method: 'POST',
              data: { binding_id: this.data.bindingId }
            }).then((nonce) => ({ adUnitId, units, nonce }))
          })
      })
      .then((result) => {
        if (!result) return
        this.adFailed = {}
        this.setData({
          adUnitId: result.adUnitId,
          adUnits: result.units || [],
          adIndex: 0,
          nonce: result.nonce.nonce,
          loading: false
        })
        if (result.adUnitId) {
          this.initAd(result.adUnitId, 0)
        } else {
          this.setData({ error: '未配置广告位，暂时无法解锁' })
        }
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '准备解锁失败' })
      })
  },

  openAlbum(data) {
    this.setData({ loading: false, unlocking: false })
    if (data.open_mode === 'browser') {
      wx.setClipboardData({
        data: data.url,
        success: () => {
          wx.showModal({
            title: '已解锁',
            content: '相册链接已复制，请粘贴到手机浏览器打开。',
            showCancel: false,
            confirmText: '知道了',
            success: () => {
              wx.navigateBack({ delta: 1 })
            }
          })
        }
      })
      return
    }
    wx.redirectTo({
      url: `/pages/album/album?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}`
    })
  },

  rotateAd(fromIndex) {
    const units = this.data.adUnits || []
    if (units.length < 2) {
      this.setData({ error: '广告加载失败，请稍后重试' })
      return
    }
    this.adFailed = this.adFailed || {}
    this.adFailed[fromIndex] = true
    let next = -1
    for (let offset = 1; offset <= units.length; offset += 1) {
      const index = (fromIndex + offset) % units.length
      if (!this.adFailed[index]) {
        next = index
        break
      }
    }
    if (next < 0) {
      this.setData({ error: '广告暂不可用，请稍后重试' })
      return
    }
    this.setData({ adUnitId: units[next], adIndex: next, error: '' })
    this.initAd(units[next], next)
  },

  initAd(adUnitId, index) {
    if (!wx.createRewardedVideoAd) {
      this.setData({ error: '当前微信版本不支持激励视频' })
      return
    }
    if (this.ad) this.ad.destroy()
    this.ad = wx.createRewardedVideoAd({ adUnitId })
    this.ad.onError((error) => {
      this.ad = null
      this.rotateAd(index)
      if (!this.data.error) {
        this.setData({ error: error.errMsg || '广告加载失败' })
      }
    })
    this.ad.onClose((result) => {
      if (result && result.isEnded) {
        this.confirmUnlock()
        return
      }
      wx.showToast({ title: '需看完广告才能解锁', icon: 'none' })
    })
    this.ad.load().catch(() => {
      this.ad = null
      this.rotateAd(index)
    })
  },

  markClick() {
    if (this.data.clicked) return Promise.resolve()
    return request('/unlock/click', {
      method: 'POST',
      data: {
        binding_id: this.data.bindingId,
        nonce: this.data.nonce
      }
    }).then(() => {
      this.setData({ clicked: true })
    })
  },

  watchAd() {
    if (!this.ad) {
      this.adFailed = {}
      this.rotateAd(-1)
      return
    }
    this.setData({ error: '' })
    this.markClick()
      .then(() => {
        return this.ad.show().catch(() => {
          return this.ad.load().then(() => this.ad.show())
        })
      })
      .catch((error) => {
        this.setData({ error: error.message || '广告加载失败，请稍后重试' })
      })
  },

  confirmUnlock() {
    if (this.data.unlocking) return
    this.setData({ unlocking: true, error: '' })
    request('/unlock', {
      method: 'POST',
      data: {
        binding_id: this.data.bindingId,
        nonce: this.data.nonce,
        ad_unit_id: this.data.adUnitId
      }
    })
      .then((data) => {
        this.openAlbum(data)
      })
      .catch((error) => {
        this.setData({ unlocking: false, error: error.message || '解锁失败' })
        this.prepare()
      })
  }
})
