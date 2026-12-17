const { request } = require('../../utils/api')
const config = require('../../config')
const theme = require('../../utils/theme')
const rewardedAd = require('../../utils/rewarded-ad')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const SUPPORTED_OPEN_EXTS = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx']

function formatSize(bytes) {
  const value = Number(bytes || 0)
  if (!value) return ''
  if (value >= 1024 * 1024) return (value / 1024 / 1024).toFixed(1) + ' MB'
  if (value >= 1024) return Math.round(value / 1024) + ' KB'
  return value + ' B'
}

function decorate(item) {
  const deliveryType = String((item && item.delivery_type) || 'file')
  return Object.assign({}, item, {
    sizeText: formatSize(item && item.file_size),
    deliveryLabel: deliveryType === 'file' ? '文件' : deliveryType === 'link' ? '链接' : '提取码',
    summaryTags: [
      item && item.ad_enabled ? '看视频' : '',
      item && Number(item.points_cost || 0) > 0 ? Number(item.points_cost) + '积分' : '',
      item && item.free ? '免费' : ''
    ].filter(Boolean)
  })
}

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    items: [],
    balance: 0,
    detailOpen: false,
    detailLoading: false,
    active: null,
    unlocking: false,
    downloading: false
  },

  onLoad() {
    this.load()
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    if (!this._loadedOnce) return
    this.load({ silent: true })
  },

  onPullDownRefresh() {
    this.load({ silent: true }).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  adUnits() {
    const loginResult = (getApp().globalData && getApp().globalData.loginResult) || {}
    const units = (loginResult.ad_units || [])
      .map((item) => String(item && item.ad_unit_id ? item.ad_unit_id : item || ''))
      .filter(Boolean)
    if (!units.length) {
      const fallback = String(loginResult.ad_unit_id || config.adUnitId || '').trim()
      if (fallback) units.push(fallback)
    }
    return units
  },

  load(options) {
    const opts = options || {}
    if (!opts.silent) this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) throw new Error((getApp().globalData && getApp().globalData.loginError) || '登录失败')
        const units = this.adUnits()
        rewardedAd.preload(units)
        return request('/pickup')
      })
      .then((data) => {
        this._loadedOnce = true
        const items = ((data && data.items) || []).map(decorate)
        this.setData({ items, balance: Number((data && data.balance) || 0), loading: false, error: '' })
        if (this.data.active) {
          const next = items.find((item) => Number(item.id) === Number(this.data.active.id))
          if (next) this.setData({ active: Object.assign({}, this.data.active, next) })
        }
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  retry() {
    this.load()
  },

  openDetail(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    if (!id) return
    this.setData({ detailOpen: true, detailLoading: true })
    return request('/pickup/' + id)
      .then((data) => {
        this.setData({ active: decorate(data), detailLoading: false })
      })
      .catch((error) => {
        this.setData({ detailOpen: false, detailLoading: false })
        wx.showToast({ title: (error && error.message) || '加载失败', icon: 'none' })
      })
  },

  closeDetail() {
    if (this.data.unlocking) return
    this.setData({ detailOpen: false })
  },

  stopTap() {},

  refreshActive(data) {
    const active = decorate(data)
    const items = this.data.items.map((item) =>
      Number(item.id) === Number(active.id) ? Object.assign({}, item, active) : item
    )
    this.setData({
      active,
      items,
      balance: typeof data.balance === 'number' ? data.balance : this.data.balance
    })
  },

  unlockByFree() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    return this.submitUnlock({ method: 'free' })
  },

  unlockByPoints() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    const cost = Number(active.points_cost || 0)
    if (cost <= 0) return
    wx.showModal({
      title: '积分取件',
      content: '使用 ' + cost + ' 积分兑换「' + active.title + '」？',
      confirmText: '兑换',
      success: (res) => {
        if (!res.confirm) return
        this.submitUnlock({ method: 'points' })
      }
    })
  },

  unlockByAd() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    const units = this.adUnits()
    if (!units.length) {
      wx.showToast({ title: '暂无可用激励视频', icon: 'none' })
      return
    }
    this.setData({ unlocking: true })
    request('/pickup/' + active.id + '/nonce', { method: 'POST' })
      .then((nonceData) => {
        if (nonceData && nonceData.already) {
          return request('/pickup/' + active.id).then((data) => {
            this.refreshActive(data)
            return null
          })
        }
        const nonce = String((nonceData && nonceData.nonce) || '')
        if (!nonce) throw new Error('获取广告凭证失败')
        return rewardedAd.show(units).then((isEnded) => {
          if (!isEnded) throw new Error('需要完整观看视频才能取件')
          return this.sendUnlock({ method: 'ad', nonce })
        })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '取件失败', icon: 'none' })
      })
      .then(() => this.setData({ unlocking: false }))
  },

  sendUnlock(payload) {
    const active = this.data.active
    if (!active) return Promise.resolve()
    return request('/pickup/' + active.id + '/unlock', {
      method: 'POST',
      data: payload
    })
      .then((data) => {
        this.refreshActive(data)
        wx.showToast({ title: '取件成功', icon: 'success' })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '取件失败', icon: 'none' })
      })
  },

  submitUnlock(payload) {
    if (this.data.unlocking) return Promise.resolve()
    this.setData({ unlocking: true })
    return this.sendUnlock(payload).then(() => this.setData({ unlocking: false }))
  },

  copyText(event) {
    const value = String(event.currentTarget.dataset.value || '').trim()
    if (!value) return
    wx.setClipboardData({
      data: value,
      success: () => wx.showToast({ title: '已复制', icon: 'none' })
    })
  },

  openFile() {
    const active = this.data.active
    const url = String((active && active.file_url) || '').trim()
    if (!url || this.data.downloading) return
    const fileName = String(active.file_name || '')
    const ext = fileName.indexOf('.') >= 0 ? fileName.split('.').pop().toLowerCase() : ''
    if (SUPPORTED_OPEN_EXTS.indexOf(ext) < 0) {
      this.copyText({ currentTarget: { dataset: { value: url } } })
      return
    }
    this.setData({ downloading: true })
    wx.showLoading({ title: '下载中' })
    wx.downloadFile({
      url,
      success: (res) => {
        wx.hideLoading()
        if (res.statusCode !== 200 || !res.tempFilePath) {
          wx.showToast({ title: '下载失败', icon: 'none' })
          return
        }
        wx.openDocument({
          filePath: res.tempFilePath,
          fileType: ext,
          showMenu: true,
          fail: () => wx.showToast({ title: '打开失败，请复制链接', icon: 'none' })
        })
      },
      fail: () => {
        wx.hideLoading()
        wx.showToast({ title: '下载失败，请复制链接', icon: 'none' })
      },
      complete: () => this.setData({ downloading: false })
    })
  }
})
