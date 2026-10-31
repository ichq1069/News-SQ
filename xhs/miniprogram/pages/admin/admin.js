const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const TABS = ['overview', 'users', 'channels', 'points', 'logs']

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function text(value) {
  return value === undefined || value === null ? '' : String(value)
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
    channels: [],
    channelsTotal: 0,
    channelsLoading: false,
    channelsError: '',
    points: [],
    pointsPage: 1,
    pointsTotal: 0,
    pointsLoading: false,
    pointsError: '',
    pointsKeyword: '',
    logs: [],
    logsPage: 1,
    logsTotal: 0,
    logsLoading: false,
    logsError: '',
    logsKeyword: '',
    editing: null,
    editDelta: '',
    editReason: '',
    saving: false
  },

  noop() {},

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
    if (tab === 'channels') return this.loadChannels()
    if (tab === 'points') return this.loadPoints(true)
    if (tab === 'logs') return this.loadLogs(true)
    return Promise.resolve()
  },

  loadMore(tab) {
    if (this.data.denied) return
    if (tab === 'users' && this.data.users.length < this.data.usersTotal) return this.loadUsers(false)
    if (tab === 'points' && this.data.points.length < this.data.pointsTotal) return this.loadPoints(false)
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
      (tab === 'channels' && this.data.channels.length) ||
      (tab === 'points' && this.data.points.length) ||
      (tab === 'logs' && this.data.logs.length)
    if (!loaded) this.reload(tab)
  },

  loadOverview() {
    if (this.data.overviewLoading) return Promise.resolve()
    this.setData({ overviewLoading: true, overviewError: '' })
    return request('/admin/sq/overview')
      .then((data) => {
        this.setData({
          overviewStats: (data.stats || []).map((item) => ({
            name: item.name || '',
            value: text(item.value)
          })),
          overviewLoading: false
        })
      })
      .catch((error) => {
        this.setData({ overviewLoading: false, overviewError: error.message || '加载失败' })
      })
  },

  readValue(event) {
    const detail = event && event.detail
    if (detail && typeof detail === 'object' && detail.value !== undefined) return detail.value
    return detail === undefined || detail === null ? '' : detail
  },

  onUsersKeyword(event) {
    this.setData({ usersKeyword: this.readValue(event) })
  },

  searchUsers() {
    this.loadUsers(true)
  },

  loadUsers(reset) {
    if (this.data.usersLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.usersPage + 1
    this.setData({ usersLoading: true, usersError: '' })
    return request('/admin/sq/users', {
      data: { page, limit: 20, keyword: this.data.usersKeyword }
    })
      .then((data) => {
        const rows = (data.users || []).map((item) => ({
          id: item.id,
          uid: item.uid || '-',
          nickname: item.nickname || '',
          balance: Number(item.balance || 0),
          total_earned: Number(item.totalEarned || 0),
          login_count: Number(item.loginCount || 0),
          reviewer: !!item.isReviewer,
          created_text: formatTime(item.createdAt),
          login_text: formatTime(item.lastLoginAt)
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

  loadChannels() {
    if (this.data.channelsLoading) return Promise.resolve()
    this.setData({ channelsLoading: true, channelsError: '' })
    return request('/admin/sq/qrcodes')
      .then((data) => {
        const rows = (data.qrcodes || []).map((item) => ({
          id: item.id,
          name: item.name || '-',
          channel: item.channel || '',
          account_name: item.accountName || '',
          enabled: !!item.enabled,
          scan_count: Number(item.scanCount || 0),
          subscribe_count: Number(item.subscribeCount || 0),
          today_scan: Number(item.todayScan || 0),
          created_text: formatTime(item.createdAt)
        }))
        this.setData({
          channels: rows,
          channelsTotal: Number(data.total || rows.length),
          channelsLoading: false
        })
      })
      .catch((error) => {
        this.setData({ channelsLoading: false, channelsError: error.message || '加载失败' })
      })
  },

  onPointsKeyword(event) {
    this.setData({ pointsKeyword: this.readValue(event) })
  },

  searchPoints() {
    this.loadPoints(true)
  },

  loadPoints(reset) {
    if (this.data.pointsLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.pointsPage + 1
    this.setData({ pointsLoading: true, pointsError: '' })
    return request('/admin/sq/points', {
      data: { page, limit: 20, keyword: this.data.pointsKeyword }
    })
      .then((data) => {
        const rows = (data.points || []).map((item) => ({
          id: item.id,
          user_id: item.userId,
          uid: item.uid || '-',
          nickname: item.nickname || '',
          balance: Number(item.balance || 0),
          total_earned: Number(item.totalEarned || 0),
          updated_text: formatTime(item.updatedAt)
        }))
        this.setData({
          points: reset ? rows : this.data.points.concat(rows),
          pointsPage: Number(data.page || page),
          pointsTotal: Number(data.total || 0),
          pointsLoading: false
        })
      })
      .catch((error) => {
        this.setData({ pointsLoading: false, pointsError: error.message || '加载失败' })
      })
  },

  openAdjust(event) {
    const id = Number(event.currentTarget.dataset.id)
    const row = this.data.points.find((item) => item.id === id)
    if (!row) return
    this.setData({ editing: row, editDelta: '', editReason: '', saving: false })
  },

  closeAdjust() {
    if (this.data.saving) return
    this.setData({ editing: null, editDelta: '', editReason: '' })
  },

  onDeltaInput(event) {
    this.setData({ editDelta: this.readValue(event) })
  },

  onReasonInput(event) {
    this.setData({ editReason: this.readValue(event) })
  },

  submitAdjust() {
    const editing = this.data.editing
    const delta = parseInt(this.data.editDelta, 10)
    if (!editing) return
    if (!delta || Number.isNaN(delta)) {
      wx.showToast({ title: '请输入非零积分', icon: 'none' })
      return
    }
    this.setData({ saving: true })
    return request('/admin/sq/points/' + editing.user_id + '/adjust', {
      method: 'POST',
      data: { delta, reason: this.data.editReason || '管理员调整' }
    })
      .then(() => {
        wx.showToast({ title: '已调整', icon: 'success' })
        this.setData({ saving: false, editing: null, editDelta: '', editReason: '' })
        this.loadPoints(true)
        this.loadOverview()
      })
      .catch((error) => {
        this.setData({ saving: false })
        wx.showToast({ title: error.message || '调整失败', icon: 'none' })
      })
  },

  onLogsKeyword(event) {
    this.setData({ logsKeyword: this.readValue(event) })
  },

  searchLogs() {
    this.loadLogs(true)
  },

  loadLogs(reset) {
    if (this.data.logsLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.logsPage + 1
    this.setData({ logsLoading: true, logsError: '' })
    const params = { page, limit: 20 }
    if (this.data.logsKeyword) params.keyword = this.data.logsKeyword
    return request('/admin/sq/point-logs', { data: params })
      .then((data) => {
        const rows = (data.logs || []).map((item) => ({
          id: item.id,
          uid: item.uid || '-',
          nickname: item.nickname || '',
          delta: Number(item.delta || 0),
          delta_text: item.delta > 0 ? '+' + item.delta : String(item.delta),
          balance_after: Number(item.balanceAfter || 0),
          reason: item.reason || '',
          created_text: formatTime(item.createdAt)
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
