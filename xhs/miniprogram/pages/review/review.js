const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const STATUS_TEXT = {
  pending: '待审核',
  approved: '已通过',
  rejected: '未通过'
}

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

Page({
  data: {
    loading: true,
    error: '',
    items: [],
    pending: 0,
    admin: false,
    adminLoading: false,
    adminError: '',
    adminItems: [],
    adminStatus: 'pending',
    adminTotal: 0,
    reviewing: '',
    busyKey: '',
    themeClass: 'theme-light'
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    this.loadMine()
    this.loadAdmin()
  },

  onPullDownRefresh() {
    const done = () => wx.stopPullDownRefresh()
    Promise.all([this.loadMine(), this.loadAdmin()]).then(done, done)
  },

  loadMine() {
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request('/uploads', { data: { limit: 50 } })
      })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          id: item.id,
          key: `${item.album_id || ''}${item.image_id || item.id || ''}`,
          album_name: item.album_name || item.album_id || '相册',
          filename: item.filename || '图片',
          thumb: item.thumb || '',
          statusText: STATUS_TEXT[item.status] || item.status,
          status: item.status,
          reason: item.reason || '',
          created_text: formatTime(item.created_at),
          reviewed_text: formatTime(item.reviewed_at)
        }))
        this.setData({
          items,
          pending: Number(data.pending || 0),
          loading: false
        })
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '加载失败' })
      })
  },

  loadAdmin() {
    this.setData({ adminLoading: true, adminError: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request('/admin/reviews', { data: { status: this.data.adminStatus, limit: 20 } })
      })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          ...item,
          key: `${item.album_id || ''}/${item.image_id || ''}`
        }))
        this.setData({
          admin: true,
          adminItems: items,
          adminTotal: Number(data.total || items.length),
          adminLoading: false
        })
      })
      .catch((error) => {
        const message = (error && error.message) || '审核队列加载失败'
        const denied = message.indexOf('权限') >= 0
        this.setData({
          admin: denied ? false : this.data.admin,
          adminItems: denied ? [] : this.data.adminItems,
          adminLoading: false,
          adminError: message
        })
      })
  },

  switchAdminStatus(event) {
    const status = event.currentTarget.dataset.status
    if (!status || status === this.data.adminStatus) return
    this.setData({ adminStatus: status })
    this.loadAdmin()
  },

  previewMine(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const urls = this.data.items.map((item) => item.thumb).filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
  },

  previewAdmin(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const urls = this.data.adminItems.map((item) => item.url || item.thumb).filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
  },

  approve(event) {
    const item = event.currentTarget.dataset.item
    if (!item || this.data.reviewing) return
    wx.showModal({
      title: '通过审核',
      content: `确认通过「${item.name || '该图片'}」？`,
      success: (res) => {
        if (res.confirm) this.submitReview(item, 'approve', '')
      }
    })
  },

  reject(event) {
    const item = event.currentTarget.dataset.item
    if (!item || this.data.reviewing) return
    wx.showModal({
      title: '拒绝原因',
      editable: true,
      placeholderText: '可填写拒绝原因（选填）',
      success: (res) => {
        if (res.confirm) this.submitReview(item, 'reject', res.content || '')
      }
    })
  },

  submitReview(item, action, reason) {
    const key = `${item.album_id}/${item.image_id}`
    this.setData({ reviewing: key, busyKey: key })
    request(`/admin/reviews/${item.album_id}/${item.image_id}`, {
      method: 'POST',
      data: { action, reason }
    })
      .then(() => {
        wx.showToast({ title: action === 'approve' ? '已通过' : '已拒绝', icon: 'none' })
        if (this.data.adminStatus === 'pending') {
          const items = this.data.adminItems.filter((row) => {
            return !(row.album_id === item.album_id && row.image_id === item.image_id)
          })
          this.setData({
            adminItems: items,
            adminTotal: Math.max(0, this.data.adminTotal - 1)
          })
        }
        this.loadAdmin()
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
      })
      .then(() => this.setData({ reviewing: '', busyKey: '' }))
  }
})
