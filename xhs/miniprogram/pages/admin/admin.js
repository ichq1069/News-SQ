const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const TABS = ['overview', 'users', 'codes', 'logs']

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function formatDay(value) {
  if (!value) return ''
  return value
}

Page({
  data: {
    themeClass: 'theme-light',
    tab: 'overview',
    denied: false,
    overviewLoading: false,
    overviewError: '',
    overviewStats: [],
    users: [],
    usersPage: 1,
    usersTotal: 0,
    usersLoading: false,
    usersError: '',
    usersKeyword: '',
    codes: [],
    codesPage: 1,
    codesTotal: 0,
    codesLoading: false,
    codesError: '',
    logs: [],
    logsPage: 1,
    logsTotal: 0,
    logsLoading: false,
    logsError: '',
    logsKeyword: '',
    logsDateFrom: '',
    logsDateTo: '',
    logsFilterOpen: false
  },

  onLoad() {
    getApp()
      .whenReady()
      .then((result) => {
        const isReviewer = !!(result && result.is_reviewer)
        if (!isReviewer) {
          this.setData({ denied: true })
          wx.showToast({ title: '仅管理员可用', icon: 'none' })
          return
        }
        this.loadOverview()
      })
      .catch(() => this.setData({ denied: true }))
  },

  onShow() {
    this.setData({
      themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
    })
  },

  onPullDownRefresh() {
    const done = () => wx.stopPullDownRefresh()
    this.reload(this.data.tab).then(done, done)
  },

  onReachBottom() {
    this.loadMore(this.data.tab)
  },

  reload(tab) {
    if (tab === 'overview') return this.loadOverview()
    if (tab === 'users') return this.loadUsers(true)
    if (tab === 'codes') return this.loadCodes(true)
    if (tab === 'logs') return this.loadLogs(true)
    return Promise.resolve()
  },

  loadMore(tab) {
    if (this.data.denied) return
    if (tab === 'users' && this.data.users.length < this.data.usersTotal) return this.loadUsers(false)
    if (tab === 'codes' && this.data.codes.length < this.data.codesTotal) return this.loadCodes(false)
    if (tab === 'logs' && this.data.logs.length < this.data.logsTotal) return this.loadLogs(false)
    return Promise.resolve()
  },

  switchTab(event) {
    const tab = String(event.currentTarget.dataset.tab || '')
    if (TABS.indexOf(tab) < 0 || tab === this.data.tab) return
    this.setData({ tab })
    const loaded =
      (tab === 'overview' && this.data.overviewStats.length) ||
      (tab === 'users' && this.data.users.length) ||
      (tab === 'codes' && this.data.codes.length) ||
      (tab === 'logs' && this.data.logs.length)
    if (!loaded) this.reload(tab)
  },

  loadOverview() {
    if (this.data.overviewLoading) return Promise.resolve()
    this.setData({ overviewLoading: true, overviewError: '' })
    return request('/admin/overview')
      .then((data) => {
        this.setData({
          overviewStats: (data.stats || []).map((item) => ({
            name: item.name || '',
            value: item.value === undefined || item.value === null ? '' : String(item.value)
          })),
          overviewLoading: false
        })
      })
      .catch((error) => {
        this.setData({ overviewLoading: false, overviewError: error.message || '加载失败' })
      })
  },

  onUsersKeyword(event) {
    this.setData({ usersKeyword: event.detail.value })
  },

  searchUsers() {
    this.loadUsers(true)
  },

  loadUsers(reset) {
    if (this.data.usersLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.usersPage + 1
    this.setData({ usersLoading: true, usersError: '' })
    return request('/admin/users', {
      data: { page, limit: 20, keyword: this.data.usersKeyword }
    })
      .then((data) => {
        const rows = (data.items || []).map((item) => ({
          id: item.id || item.username,
          username: item.username || '-',
          email: item.email || '',
          role: item.role || 'user',
          status: item.status || '',
          created_text: formatTime(item.created_at)
        }))
        this.setData({
          users: reset ? rows : this.data.users.concat(rows),
          usersPage: Number(data.page || page),
          usersTotal: Number(data.total || 0),
          usersLoading: false
        })
      })
      .catch((error) => {
        this.setData({ usersLoading: false, usersError: error.message || '加载失败' })
      })
  },

  loadCodes(reset) {
    if (this.data.codesLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.codesPage + 1
    this.setData({ codesLoading: true, codesError: '' })
    return request('/admin/invite-codes', { data: { page, limit: 20 } })
      .then((data) => {
        const rows = (data.items || []).map((item) => ({
          id: item.id || item.code,
          code: item.code || '',
          used: !!item.used,
          used_by: item.used_by || '',
          created_text: formatTime(item.created_at)
        }))
        this.setData({
          codes: reset ? rows : this.data.codes.concat(rows),
          codesPage: Number(data.page || page),
          codesTotal: Number(data.total || 0),
          codesLoading: false
        })
      })
      .catch((error) => {
        this.setData({ codesLoading: false, codesError: error.message || '加载失败' })
      })
  },

  onLogsKeyword(event) {
    this.setData({ logsKeyword: event.detail.value })
  },

  toggleLogsFilter() {
    this.setData({ logsFilterOpen: !this.data.logsFilterOpen })
  },

  onLogsDateFrom(event) {
    this.setData({ logsDateFrom: formatDay(event.detail.value) })
  },

  onLogsDateTo(event) {
    this.setData({ logsDateTo: formatDay(event.detail.value) })
  },

  resetLogsFilter() {
    this.setData({ logsKeyword: '', logsDateFrom: '', logsDateTo: '', logsFilterOpen: false })
    this.loadLogs(true)
  },

  searchLogs() {
    this.loadLogs(true)
  },

  loadLogs(reset) {
    if (this.data.logsLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.logsPage + 1
    const params = { page, limit: 20 }
    if (this.data.logsKeyword) params.keyword = this.data.logsKeyword
    if (this.data.logsDateFrom) params.date_from = this.data.logsDateFrom
    if (this.data.logsDateTo) params.date_to = this.data.logsDateTo
    this.setData({ logsLoading: true, logsError: '' })
    return request('/admin/logs', { data: params })
      .then((data) => {
        const rows = (data.items || []).map((item) => ({
          id: item.id,
          username: item.username || '-',
          ip: item.ip || '',
          file_name: item.file_name || '未命名',
          created_text: formatTime(item.created_at)
        }))
        this.setData({
          logs: reset ? rows : this.data.logs.concat(rows),
          logsPage: Number(data.page || page),
          logsTotal: Number(data.total || 0),
          logsLoading: false
        })
      })
      .catch((error) => {
        this.setData({ logsLoading: false, logsError: error.message || '加载失败' })
      })
  }
})
