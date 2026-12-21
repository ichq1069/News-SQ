const { fetchNotices, fetchNoticeUnread, readNotice, readAllNotices } = require('../../utils/api')
const theme = require('../../utils/theme')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const PAGE_SIZE = 20

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function decorate(item) {
  return Object.assign({}, item, { timeText: formatTime(item.created_at) })
}

Page({
  behaviors: [uiThemeBehavior],

  data: {
    themeClass: theme.initialClass(),
    items: [],
    unread: 0,
    total: 0,
    page: 1,
    pageSize: PAGE_SIZE,
    hasMore: false,
    loading: false
  },

  onLoad() {
    this.setData({ themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light' })
  },

  onShow() {
    this.setData({ themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light' })
    this.load(true)
    this.loadUnread()
  },

  load(reset) {
    if (this.data.loading) return
    const page = reset ? 1 : this.data.page + 1
    this.setData({ loading: true })
    fetchNotices({ page, page_size: PAGE_SIZE })
      .then((res) => {
        const items = ((res && res.items) || []).map(decorate)
        const merged = reset ? items : this.data.items.concat(items)
        const total = Number((res && res.total) || 0)
        this.setData({
          items: merged,
          total,
          page,
          hasMore: merged.length < total,
          loading: false
        })
      })
      .catch(() => {
        this.setData({ loading: false })
      })
  },

  loadUnread() {
    fetchNoticeUnread()
      .then((res) => this.setData({ unread: Number((res && res.unread) || 0) }))
      .catch(() => {})
  },

  onReachBottom() {
    if (!this.data.hasMore || this.data.loading) return
    this.load(false)
  },

  openNotice(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    const item = this.data.items.find((row) => row.id === id)
    if (!item) return
    if (!item.read) {
      readNotice(id).catch(() => {})
      const items = this.data.items.map((row) => (row.id === id ? Object.assign({}, row, { read: true }) : row))
      this.setData({ items, unread: Math.max(0, this.data.unread - 1) })
    }
    this.jump(item)
  },

  jump(item) {
    const type = item.action_type
    if (type === 'album' && item.action_value) {
      wx.navigateTo({ url: `/pages/album/album?bindingId=${item.action_value}` })
      return
    }
    if (type === 'url' && item.action_value) {
      wx.navigateTo({ url: `/pages/webview/webview?url=${encodeURIComponent(item.action_value)}` })
      return
    }
    if (type === 'privileges') {
      wx.navigateTo({ url: '/pages/privileges/privileges' })
      return
    }
    if (type === 'pickup') {
      wx.navigateTo({ url: '/pages/pickup/pickup' })
      return
    }
    if (!item.read) return
  },

  markAll() {
    if (!this.data.unread) return
    readAllNotices()
      .then(() => {
        const items = this.data.items.map((row) => Object.assign({}, row, { read: true }))
        this.setData({ items, unread: 0 })
        wx.showToast({ title: '已全部标记为已读', icon: 'none' })
      })
      .catch(() => {
        wx.showToast({ title: '操作失败', icon: 'none' })
      })
  },

  onShareAppMessage() {
    return { title: '消息通知', path: '/pages/notices/notices' }
  },

  onShareTimeline() {
    return { title: '消息通知', query: '' }
  }
})
