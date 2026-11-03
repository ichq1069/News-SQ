const { request, switchUserGroup, fetchPointState } = require('../../utils/api')
const theme = require('../../utils/theme')

Page({
  data: {
    themeClass: theme.initialClass(),
    loading: true,
    error: '',
    nickname: '',
    avatarUrl: '',
    avatarText: '微',
    uid: '',
    groups: [],
    activeGroup: null,
    privileges: {},
    features: [],
    balance: 0,
    betterGroup: null,
    entitlements: [],
    redemptions: []
  },

  onLoad() {
    this.setData({ themeClass: theme.initialClass() })
  },

  onShow() {
    theme.apply(theme.readMode())
    this.load()
  },

  load() {
    if (this._loading) return
    this._loading = true
    this.setData({ loading: !this.data.groups.length, error: '' })
    const cached = getApp().globalData.profile || {}
    if (cached.nickname) {
      this.applyProfile(cached)
    }
    Promise.all([
      request('/status').then((data) => {
        if (data && data.profile) this.applyProfile(data.profile)
      }),
      fetchPointState()
        .then((state) => this.applyPointState(state || {}))
        .catch(() => null)
    ])
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
      .then(() => {
        this.setData({ loading: false })
        this._loading = false
      })
  },

  applyProfile(profile) {
    if (!profile) return
    const groups = Array.isArray(profile.groups) ? profile.groups : []
    const privileges = profile.privileges || {}
    const nickname = profile.nickname || ''
    const activeGroup = groups.find((group) => group.active) || null
    const betterGroup =
      groups.find(
        (group) =>
          !group.active &&
          (group.skip_ad ||
            Number(group.daily_extra || 0) > 0 ||
            Number(group.point_multiplier || 1) > 1)
      ) || null
    const features = []
    if (privileges.skip_ad) {
      features.push({ key: 'skip_ad', title: '免广告解锁', desc: '无需观看激励视频，且不限解锁次数' })
    }
    if (!privileges.skip_ad && Number(privileges.daily_extra || 0) > 0) {
      features.push({
        key: 'daily_extra',
        title: `每日额外 ${Number(privileges.daily_extra)} 次`,
        desc: '每天可额外直解的次数'
      })
    }
    if (Number(privileges.point_multiplier || 1) > 1) {
      features.push({
        key: 'point_multiplier',
        title: `积分 ×${Number(privileges.point_multiplier)}`,
        desc: '签到、任务与上传积分加成'
      })
    }
    this.setData({
      nickname,
      avatarUrl: profile.avatar_url || '',
      avatarText: nickname ? nickname.slice(0, 1) : '微',
      uid: profile.uid || '',
      groups,
      activeGroup,
      betterGroup,
      privileges,
      features
    })
    getApp().globalData.profile = Object.assign({}, getApp().globalData.profile || {}, profile)
  },

  applyPointState(state) {
    const entitlements = []
    const cards = Number(state.makeup_cards || 0)
    if (cards > 0) {
      entitlements.push({
        key: 'makeup',
        title: '补签卡 ×' + cards,
        desc: '可在签到页补签最近漏签的日期',
        action: '去补签'
      })
    }
    const extra = Number(state.extra_unlock_today || 0)
    if (extra > 0) {
      entitlements.push({
        key: 'unlock',
        title: '今日解锁次数 ×' + extra,
        desc: '相册解锁页可直接使用，无需观看广告，次日重置',
        action: '去相册'
      })
    }
    const redemptions = (state.logs || [])
      .filter((log) => String(log.reason || '').indexOf('兑换') >= 0)
      .slice(0, 5)
      .map((log) => ({
        id: String(log.id),
        reason: log.reason,
        delta: log.delta,
        date: String(log.created_at || '').slice(0, 10)
      }))
    this.setData({
      entitlements,
      redemptions,
      balance: Number(state.balance || 0)
    })
  },

  goTasks() {
    wx.navigateTo({ url: '/pages/tasks/tasks' })
  },

  goEntitlement(event) {
    const key = event.currentTarget.dataset.key
    if (key === 'makeup') {
      wx.navigateTo({ url: '/pages/checkin/checkin' })
      return
    }
    wx.switchTab({ url: '/pages/index/index' })
  },

  switchGroup(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    if (!id || this._switching) return
    this._switching = true
    switchUserGroup(id)
      .then(() => {
        wx.showToast({ title: '已切换用户组', icon: 'success' })
        this.load()
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '切换失败', icon: 'none' })
      })
      .then(() => {
        this._switching = false
      })
  },

  copyUid() {
    if (!this.data.uid) return
    wx.setClipboardData({ data: this.data.uid })
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
  },

  goPointShop() {
    wx.navigateTo({ url: '/pages/point-shop/point-shop' })
  }
})
