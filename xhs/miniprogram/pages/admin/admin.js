const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const TABS = ['overview', 'users', 'channels', 'points', 'logs', 'feedbacks']

const CHANNEL_PAGES = [
  { value: 'pages/index/index', label: '首页' },
  { value: 'pages/albums/albums', label: '相册列表' },
  { value: 'pages/point-shop/point-shop', label: '积分商城' },
  { value: 'pages/tasks/tasks', label: '任务中心' },
  { value: 'pages/mine/mine', label: '我的' }
]

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function text(value) {
  return value === undefined || value === null ? '' : String(value)
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.initialClass(),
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
    feedbacks: [],
    feedbacksPage: 1,
    feedbacksTotal: 0,
    feedbacksLoading: false,
    feedbacksError: '',
    feedbacksKeyword: '',
    editing: null,
    editDelta: '',
    editReason: '',
    saving: false,
    userOpen: false,
    userLoading: false,
    userSaving: false,
    userId: 0,
    userDetail: {},
    userNickname: '',
    userReviewer: false,
    channelOpen: false,
    channelSaving: false,
    channelId: 0,
    channelName: '',
    channelCode: '',
    channelQrUrl: '',
    channelEnabled: true,
    channelType: 'auto',
    channelPage: '',
    channelPages: CHANNEL_PAGES,
    channelBindings: [],
    channelBindingId: 0,
    channelBindingIndex: 0,
    channelBindingLabel: ''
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
    if (tab === 'feedbacks') return this.loadFeedbacks(true)
    return Promise.resolve()
  },

  loadMore(tab) {
    if (this.data.denied) return
    if (tab === 'users' && this.data.users.length < this.data.usersTotal) return this.loadUsers(false)
    if (tab === 'points' && this.data.points.length < this.data.pointsTotal) return this.loadPoints(false)
    if (tab === 'logs' && this.data.logs.length < this.data.logsTotal) return this.loadLogs(false)
    if (tab === 'feedbacks' && this.data.feedbacks.length < this.data.feedbacksTotal) return this.loadFeedbacks(false)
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
      (tab === 'logs' && this.data.logs.length) ||
      (tab === 'feedbacks' && this.data.feedbacks.length)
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
          qr_url: item.qrUrl || '',
          code_type: item.codeType || 'official',
          page: item.page || '',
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
    const raw = String(this.readValue(event) || '').replace(/[^0-9]/g, '')
    this.setData({ editDelta: raw })
  },

  onReasonInput(event) {
    this.setData({ editReason: this.readValue(event) })
  },

  submitAdjust() {
    const editing = this.data.editing
    const delta = parseInt(this.data.editDelta, 10)
    if (!editing) return
    if (!delta || Number.isNaN(delta) || delta <= 0) {
      wx.showToast({ title: '请输入正整数积分', icon: 'none' })
      return
    }
    if (delta > 10000) {
      wx.showToast({ title: '单次最多 10000 积分', icon: 'none' })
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

  mapUserDetail(data) {
    const user = (data && data.user) || {}
    return {
      id: Number(user.id || 0),
      uid: user.uid || '-',
      nickname: user.nickname || '',
      avatarUrl: user.avatarUrl || '',
      balance: Number(user.balance || 0),
      total_earned: Number(user.totalEarned || 0),
      login_count: Number(user.loginCount || 0),
      upload_count: Number(user.uploadCount || 0),
      unlock_count: Number(user.unlockCount || 0),
      ad_unlock_count: Number(user.adUnlockCount || 0),
      reviewer: !!user.isReviewer,
      created_text: formatTime(user.createdAt),
      last_login_text: formatTime(user.lastLoginAt)
    }
  },

  openUserDetail(event) {
    const id = Number(event.currentTarget.dataset.id)
    if (!id) return
    this.setData({
      userOpen: true,
      userLoading: true,
      userId: id,
      userDetail: {},
      userNickname: '',
      userReviewer: false,
      userSaving: false
    })
    return request('/admin/sq/users/' + id)
      .then((data) => {
        const detail = this.mapUserDetail(data)
        this.setData({
          userLoading: false,
          userDetail: detail,
          userNickname: detail.nickname,
          userReviewer: detail.reviewer
        })
      })
      .catch((error) => {
        this.setData({ userLoading: false })
        wx.showToast({ title: error.message || '加载失败', icon: 'none' })
      })
  },

  closeUserDetail() {
    if (this.data.userSaving) return
    this.setData({ userOpen: false })
  },

  onUserNickname(event) {
    this.setData({ userNickname: this.readValue(event) })
  },

  onUserReviewer(event) {
    this.setData({ userReviewer: !!(event.detail && event.detail.value) })
  },

  submitUser() {
    const id = this.data.userId
    if (!id || this.data.userSaving) return
    this.setData({ userSaving: true })
    return request('/admin/sq/users/' + id, {
      method: 'PUT',
      data: {
        nickname: this.data.userNickname || '',
        is_reviewer: this.data.userReviewer
      }
    })
      .then((data) => {
        const detail = this.mapUserDetail(data)
        this.setData({
          userSaving: false,
          userOpen: false,
          userDetail: detail,
          userNickname: detail.nickname,
          userReviewer: detail.reviewer
        })
        wx.showToast({ title: '已保存', icon: 'success' })
        this.loadUsers(true)
      })
      .catch((error) => {
        this.setData({ userSaving: false })
        wx.showToast({ title: error.message || '保存失败', icon: 'none' })
      })
  },

  openChannelCreate() {
    this.setData({
      channelOpen: true,
      channelId: 0,
      channelName: '',
      channelCode: '',
      channelQrUrl: '',
      channelEnabled: true,
      channelType: 'auto',
      channelPage: '',
      channelBindingId: 0,
      channelBindingIndex: 0,
      channelBindingLabel: '',
      channelSaving: false
    })
    this.loadChannelBindings().then(() => this.syncChannelBinding())
  },

  openChannelEdit(event) {
    const id = Number(event.currentTarget.dataset.id)
    const row = this.data.channels.find((item) => item.id === id)
    if (!row) return
    this.setData({
      channelOpen: true,
      channelId: row.id,
      channelName: row.name,
      channelCode: row.channel,
      channelQrUrl: row.qr_url,
      channelEnabled: row.enabled,
      channelType: row.code_type === 'miniprogram' ? 'miniprogram' : (row.code_type === 'official' ? 'official' : 'auto'),
      channelPage: row.page || '',
      channelBindingId: Number(row.bindingId) || 0,
      channelBindingIndex: 0,
      channelBindingLabel: row.bindingName || '',
      channelSaving: false
    })
    this.loadChannelBindings().then(() => this.syncChannelBinding())
  },

  loadChannelBindings() {
    if (this.data.channelBindings.length) return Promise.resolve()
    return request('/admin/bindings')
      .then((data) => {
        const options = [{ id: 0, label: '不关联相册' }]
        const items = (data && data.items) || []
        for (let i = 0; i < items.length; i += 1) {
          const item = items[i] || {}
          const name = item.album_name || item.album_id || '未命名相册'
          options.push({ id: Number(item.id) || 0, label: name + ' #' + item.id })
        }
        this.setData({ channelBindings: options })
        this.syncChannelBinding()
      })
      .catch(() => {})
  },

  syncChannelBinding() {
    const options = this.data.channelBindings || []
    let index = 0
    for (let i = 0; i < options.length; i += 1) {
      if (Number(options[i].id) === Number(this.data.channelBindingId)) {
        index = i
        break
      }
    }
    const current = options[index]
    this.setData({
      channelBindingIndex: index,
      channelBindingId: current ? Number(current.id) || 0 : 0,
      channelBindingLabel: current ? current.label : ''
    })
  },

  onChannelBinding(event) {
    const index = Number(event.detail.value) || 0
    const current = (this.data.channelBindings || [])[index]
    if (!current) return
    this.setData({
      channelBindingIndex: index,
      channelBindingId: Number(current.id) || 0,
      channelBindingLabel: current.label
    })
  },

  closeChannel() {
    if (this.data.channelSaving) return
    this.setData({ channelOpen: false })
  },

  onChannelName(event) {
    this.setData({ channelName: this.readValue(event) })
  },

  onChannelCode(event) {
    this.setData({ channelCode: this.readValue(event) })
  },

  onChannelQrUrl(event) {
    this.setData({ channelQrUrl: this.readValue(event) })
  },

  onChannelEnabled(event) {
    this.setData({ channelEnabled: !!(event.detail && event.detail.value) })
  },

  onChannelType(event) {
    this.setData({ channelType: String(event.currentTarget.dataset.type || 'auto') })
  },

  onChannelPage(event) {
    this.setData({ channelPage: this.readValue(event) })
  },

  onChannelPagePick(event) {
    const page = String(event.currentTarget.dataset.page || '')
    this.setData({ channelPage: this.data.channelPage === page ? '' : page })
  },

  submitChannel() {
    if (this.data.channelSaving) return
    const name = (this.data.channelName || '').trim()
    const channelId = this.data.channelId
    if (!name) {
      wx.showToast({ title: '请填写渠道名称', icon: 'none' })
      return
    }
    this.setData({ channelSaving: true })
    const done = (message) => {
      wx.showToast({ title: message, icon: 'success' })
      this.setData({ channelSaving: false, channelOpen: false })
      this.loadChannels()
      this.loadOverview()
    }
    const fail = (error) => {
      this.setData({ channelSaving: false })
      wx.showToast({ title: error.message || '保存失败', icon: 'none' })
    }
    if (channelId) {
      return request('/admin/sq/qrcodes/' + channelId, {
        method: 'PUT',
        data: {
          name,
          enabled: this.data.channelEnabled,
          qr_url: (this.data.channelQrUrl || '').trim(),
          binding_id: this.data.channelBindingId || 0
        }
      }).then(() => done('已保存'), fail)
    }
    const code = (this.data.channelCode || '').trim()
    if (!code) {
      this.setData({ channelSaving: false })
      wx.showToast({ title: '请填写渠道标识', icon: 'none' })
      return Promise.resolve()
    }
    return request('/admin/sq/qrcodes', {
      method: 'POST',
      data: {
        name,
        channel: code,
        qr_url: (this.data.channelQrUrl || '').trim(),
        code_type: this.data.channelType || 'auto',
        page: (this.data.channelPage || '').trim(),
        binding_id: this.data.channelBindingId || 0
      }
    }).then(() => done('已创建'), fail)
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
  },
  onFeedbacksKeyword(event) {
    this.setData({ feedbacksKeyword: this.readValue(event) })
  },

  searchFeedbacks() {
    this.loadFeedbacks(true)
  },

  loadFeedbacks(reset) {
    if (this.data.feedbacksLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.feedbacksPage + 1
    this.setData({ feedbacksLoading: true, feedbacksError: '' })
    const params = { page, limit: 20 }
    if (this.data.feedbacksKeyword) params.keyword = this.data.feedbacksKeyword
    return request('/admin/feedbacks', { data: params })
      .then((data) => {
        const rows = (data.items || []).map((item) => ({
          id: item.id,
          uid: item.uid || (item.user_id ? String(item.user_id) : '-'),
          nickname: item.nickname || '',
          type: item.type || 'error',
          message: item.message || '',
          page: item.page || '',
          app_version: item.app_version || '',
          network: item.network || '',
          created_text: formatTime(item.created_at),
          detail: item
        }))
        this.setData({
          feedbacks: reset ? rows : this.data.feedbacks.concat(rows),
          feedbacksPage: Number(data.page || page),
          feedbacksTotal: Number(data.total || 0),
          feedbacksLoading: false
        })
      })
      .catch((error) => {
        this.setData({ feedbacksLoading: false, feedbacksError: error.message || '加载失败' })
      })
  },

  showFeedbackDetail(event) {
    const index = Number(event.currentTarget.dataset.index)
    const item = (this.data.feedbacks || [])[index]
    if (!item) return
    const detail = item.detail || {}
    const lines = []
    try {
      const query = detail.query && typeof detail.query === 'object' && Object.keys(detail.query).length ? JSON.stringify(detail.query) : (typeof detail.query === 'string' ? detail.query : '')
      const state = detail.state && typeof detail.state === 'object' && Object.keys(detail.state).length ? JSON.stringify(detail.state) : (typeof detail.state === 'string' ? detail.state : '')
      const errDetail = detail.detail ? (typeof detail.detail === 'string' ? detail.detail : JSON.stringify(detail.detail)) : ''
      if (query) lines.push('参数: ' + query)
      if (state) lines.push('页面状态: ' + state)
      if (errDetail) lines.push('详情: ' + errDetail)
      if (detail.system) lines.push('设备: ' + detail.system)
      if (detail.launch_scene || detail.scene) lines.push('场景: ' + (detail.scene || '-') + ' / ' + (detail.launch_scene || '-'))
    } catch (e) {
      // ignore
    }
    const content = [
      ('#' + item.id + ' ' + item.uid + (item.nickname ? ' ' + item.nickname : '')).trim(),
      '页面: ' + (item.page || '-'),
      '版本: ' + (item.app_version || '-') + ' · 网络 ' + (item.network || '-'),
      '类型: ' + item.type,
      '错误: ' + (item.message || '-'),
      '时间: ' + item.created_text,
      lines.join('\n')
    ].filter(Boolean).join('\n').slice(0, 1200)
    wx.showModal({ title: '反馈详情', content, showCancel: false, confirmText: '知道了' })
  }

})
