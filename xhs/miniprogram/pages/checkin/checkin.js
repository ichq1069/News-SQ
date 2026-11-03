const { request, fetchCheckinCalendar, makeupCheckin } = require('../../utils/api')
const rewarded = require('../../utils/rewarded-ad')
const theme = require('../../utils/theme')

function pad2(value) {
  return value < 10 ? '0' + value : String(value)
}

Page({
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    balance: 0,
    totalEarned: 0,
    streak: 0,
    todayChecked: false,
    checkinPoints: 0,
    adDouble: false,
    adUnitId: '',
    adUnits: [],
    adNonce: '',
    makeupCards: 0,
    makeupDays: 7,
    year: 0,
    monthNumber: 0,
    monthKey: '',
    today: '',
    cells: [],
    weekLabels: ['日', '一', '二', '三', '四', '五', '六'],
    canNext: false,
    busy: ''
  },

  onLoad() {
    this.load()
  },

  onShow() {
    if (this._loaded) this.load(this.data.monthKey, true)
  },

  onPullDownRefresh() {
    this.load(this.data.monthKey, true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  load(month, silent) {
    if (!silent) this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) throw new Error(getApp().globalData.loginError || '登录失败')
        return fetchCheckinCalendar(month || '')
      })
      .then((data) => this.applyCalendar(data || {}))
      .catch((error) => {
        if (silent) {
          wx.showToast({ title: (error && error.message) || '加载失败', icon: 'none' })
          return
        }
        this.setData({ loading: false, error: (error && error.message) || '签到日历加载失败' })
      })
      .then(() => {
        this._loaded = true
      })
  },

  applyCalendar(data) {
    const checkinMap = {}
    ;(data.checkins || []).forEach((item) => {
      checkinMap[item.date] = item
    })
    this._makeupMap = {}
    ;(data.makeup_dates || []).forEach((item) => {
      this._makeupMap[item.date] = item
    })
    const year = Number(data.year || 0)
    const monthNumber = Number(data.month_number || 0)
    const days = Number(data.days_in_month || 0)
    const firstWeekday = Number(data.first_weekday || 0)
    const today = String(data.today || '')
    const cells = []
    for (let i = 0; i < firstWeekday; i += 1) {
      cells.push({ key: 'blank-' + i, blank: true })
    }
    for (let day = 1; day <= days; day += 1) {
      const date = year + '-' + pad2(monthNumber) + '-' + pad2(day)
      const record = checkinMap[date]
      const makeup = this._makeupMap[date]
      const isFuture = date > today
      cells.push({
        key: date,
        blank: false,
        day: day,
        date: date,
        checked: Boolean(record),
        makeup: Boolean(record && record.makeup),
        points: Number((record && record.points) || 0),
        canMakeup: Boolean(makeup && !record && !isFuture),
        isFuture: isFuture,
        isToday: date === today
      })
    }
    const monthKey = year + '-' + pad2(monthNumber)
    const todayMonth = today.slice(0, 7)
    this.setData({
      loading: false,
      error: '',
      balance: data.balance || 0,
      totalEarned: data.total_earned || 0,
      streak: data.streak || 0,
      todayChecked: Boolean(data.today_checked),
      checkinPoints: Number(data.checkin_points || 0),
      adDouble: Boolean(data.ad_double),
      adUnitId: String(data.ad_unit_id || ''),
      adUnits: (data.ad_units || []).filter(Boolean),
      adNonce: String(data.ad_nonce || ''),
      makeupCards: Number(data.makeup_cards || 0),
      makeupDays: Number(data.makeup_days || 7),
      year: year,
      monthNumber: monthNumber,
      monthKey: monthKey,
      today: today,
      cells: cells,
      canNext: monthKey < todayMonth
    })
  },

  prevMonth() {
    if (this.data.busy) return
    let year = this.data.year
    let month = this.data.monthNumber - 1
    if (month < 1) {
      month = 12
      year -= 1
    }
    this.load(year + '-' + pad2(month))
  },

  nextMonth() {
    if (this.data.busy) return
    if (!this.data.canNext) {
      wx.showToast({ title: '已经是当前月份', icon: 'none' })
      return
    }
    let year = this.data.year
    let month = this.data.monthNumber + 1
    if (month > 12) {
      month = 1
      year += 1
    }
    this.load(year + '-' + pad2(month))
  },

  onDayTap(event) {
    if (this.data.busy) return
    const index = Number(event.currentTarget.dataset.index || 0)
    const cell = (this.data.cells || [])[index]
    if (!cell || cell.blank) return
    if (cell.checked) {
      wx.showToast({
        title: '已签到 +' + cell.points + (cell.makeup ? '（补签）' : ''),
        icon: 'none'
      })
      return
    }
    if (cell.canMakeup) {
      this.chooseMakeupSource(this._makeupMap[cell.date])
      return
    }
    if (cell.isFuture) {
      wx.showToast({ title: '还没到这一天', icon: 'none' })
      return
    }
    wx.showToast({ title: '只能补签最近 ' + this.data.makeupDays + ' 天', icon: 'none' })
  },

  doCheckin() {
    if (this.data.busy) return
    if (this.data.todayChecked) {
      wx.showToast({ title: '今日已经签到', icon: 'none' })
      return
    }
    const base = Number(this.data.checkinPoints || 0)
    const needAd = this.data.adDouble && !!this.data.adUnitId
    if (!needAd) {
      this.submitCheckin(false)
      return
    }
    wx.showActionSheet({
      itemList: ['普通签到 +' + base, '看视频签到 +' + base * 2 + ' 积分'],
      success: (res) => {
        if (res.tapIndex === 0) {
          this.submitCheckin(false)
          return
        }
        if (res.tapIndex === 1) this.checkinWithAd()
      }
    })
  },

  checkinWithAd() {
    if (this.data.busy) return
    this.setData({ busy: 'checkin' })
    this.showRewardedAd()
      .then((ended) => {
        if (ended) return this.submitCheckin(true)
        this.setData({ busy: '' })
        wx.showToast({ title: '看完视频才能双倍签到', icon: 'none' })
        return null
      })
      .catch(() => {
        this.setData({ busy: '' })
        wx.showModal({
          title: '广告加载失败',
          content: '先按普通签到领取积分？',
          confirmText: '普通签到',
          cancelText: '取消',
          success: (res) => {
            if (res.confirm) this.submitCheckin(false)
          }
        })
      })
  },

  submitCheckin(double) {
    if (this.data.busy === 'submitting') return
    this.setData({ busy: 'submitting' })
    const payload = double ? { double: true, ad_nonce: this.data.adNonce } : {}
    request('/points/checkin', { method: 'POST', data: payload })
      .then((result) => {
        this.setData({ busy: '' })
        const awarded = Number(result.checkin_awarded || result.checkin_points || 0)
        wx.showToast({
          title: (result.doubled ? '双倍签到 +' : '签到成功 +') + awarded,
          icon: 'none'
        })
        this.load(this.data.monthKey, true)
      })
      .catch((error) => {
        this.setData({ busy: '' })
        wx.showToast({ title: (error && error.message) || '签到失败', icon: 'none' })
        this.load(this.data.monthKey, true)
      })
  },

  chooseMakeupSource(target) {
    if (!target || this.data.busy) return
    const cards = Number(this.data.makeupCards || 0)
    const hasAd = this.data.adDouble && !!this.data.adUnitId
    const choices = []
    if (cards > 0) choices.push('使用补签卡（剩余 ' + cards + ' 张）')
    if (hasAd) choices.push('看激励视频补签')
    if (!choices.length) {
      wx.showModal({
        title: '暂无可用的补签方式',
        content: '可到积分兑换购买补签卡，或等广告配置完成后观看视频补签。',
        showCancel: false
      })
      return
    }
    wx.showActionSheet({
      itemList: choices,
      success: (res) => {
        const useCard = choices[res.tapIndex].indexOf('补签卡') >= 0
        if (useCard) {
          this.submitMakeup(target.date, 'card', '')
          return
        }
        this.makeupWithAd(target)
      }
    })
  },

  makeupWithAd(target) {
    if (this.data.busy) return
    this.setData({ busy: 'makeup' })
    this.showRewardedAd()
      .then((ended) => {
        if (ended) return this.submitMakeup(target.date, 'ad', target.ad_nonce)
        this.setData({ busy: '' })
        wx.showToast({ title: '看完视频才能补签', icon: 'none' })
        return null
      })
      .catch(() => {
        this.setData({ busy: '' })
        wx.showToast({ title: '广告加载失败，请稍后再试', icon: 'none' })
      })
  },

  submitMakeup(date, source, adNonce) {
    if (this.data.busy === 'makeup-submitting') return
    this.setData({ busy: 'makeup-submitting' })
    makeupCheckin(date, source, adNonce)
      .then((result) => {
        this.setData({ busy: '' })
        wx.showToast({
          title: '补签成功 +' + Number(result.makeup_awarded || 0),
          icon: 'none'
        })
        this.load(this.data.monthKey, true)
      })
      .catch((error) => {
        this.setData({ busy: '' })
        wx.showToast({ title: (error && error.message) || '补签失败', icon: 'none' })
        this.load(this.data.monthKey, true)
      })
  },

  showRewardedAd() {
    const units = (this.data.adUnits.length ? this.data.adUnits : [this.data.adUnitId])
      .map((item) => String(item || '').trim())
      .filter(Boolean)
    return rewarded.show(units)
  },

  goPointShop() {
    wx.navigateTo({ url: '/pages/point-shop/point-shop' })
  },

  goTasks() {
    wx.navigateTo({ url: '/pages/tasks/tasks' })
  },

  retry() {
    this.load(this.data.monthKey)
  },

  onShareAppMessage() {
    return { title: '我的相册', path: '/pages/index/index' }
  }
})
