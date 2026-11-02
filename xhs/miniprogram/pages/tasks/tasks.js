const { fetchTasks, reportTask, request, makeupCheckin } = require('../../utils/api')
const rewarded = require('../../utils/rewarded-ad')
const theme = require('../../utils/theme')
Page({
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    balance: 0,
    totalEarned: 0,
    streak: 0,
    todayChecked: false,
    adDouble: false,
    adUnitId: '',
    adUnits: [],
    adNonce: '',
    makeupCards: 0,
    makeupDays: 7,
    makeupDates: [],
    tasks: [],
    busyId: '',
    highlight: ''
  },

  onLoad() {
    this.load()
  },

  onShow() {
    this.load(true)
  },

  onPullDownRefresh() {
    this.load(true).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  load(silent) {
    if (!silent) this.setData({ loading: true, error: '' })
    return fetchTasks()
      .then((data) => {
        const units = (data.ad_units || []).filter(Boolean)
        this.setData({
          loading: false,
          error: '',
          balance: data.balance || 0,
          totalEarned: data.total_earned || 0,
          streak: data.streak || 0,
          todayChecked: !!data.today_checked,
          adDouble: !!data.ad_double,
          adUnitId: String(data.ad_unit_id || ''),
          adUnits: units,
          adNonce: String(data.ad_nonce || ''),
          makeupCards: Number(data.makeup_cards || 0),
          makeupDays: Number(data.makeup_days || 7),
          makeupDates: data.makeup_dates || [],
          tasks: data.tasks || []
        })
      })
      .catch((error) => {
        if (silent) return
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  onTapTask(event) {
    const id = event.currentTarget.dataset.id
    const task = this.findTask(id)
    if (!task) return
    if (task.done) {
      wx.showToast({ title: '今日已完成', icon: 'none' })
      return
    }
    if (task.kind === 'checkin') {
      this.doCheckin()
      return
    }
    if (task.kind === 'manual') {
      if (!task.reached) {
        if (task.route) {
          wx.navigateTo({ url: task.route })
        } else {
          wx.showToast({ title: '完成对应任务后可领取', icon: 'none' })
        }
        return
      }
      if (this.data.busyId) return
      this.setData({ busyId: task.id })
      reportTask(task.id, {})
        .then((data) => {
          this.setData({
            busyId: '',
            balance: data.balance || this.data.balance,
            totalEarned: data.total_earned || this.data.totalEarned,
            tasks: data.tasks || this.data.tasks
          })
          wx.showToast({ title: '领取成功', icon: 'none' })
        })
        .catch((error) => {
          this.setData({ busyId: '' })
          wx.showToast({ title: (error && error.message) || '领取失败', icon: 'none' })
        })
      return
    }
    if (task.id === 'share') {
      this.setData({ highlight: 'share' })
      wx.showShareMenu({ menus: ['shareAppMessage'] })
      wx.showToast({ title: '点击右上角"···"转发给好友', icon: 'none' })
      return
    }
    if (task.route) wx.navigateTo({ url: task.route })
  },

  doCheckin() {
    if (this.data.busyId) return
    const task = this.findTask('checkin')
    const base = Number((task && task.points) || 0)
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
    if (this.data.busyId) return
    this.setData({ busyId: 'checkin' })
    this.showRewardedAd()
      .then((ended) => {
        if (ended) return this.submitCheckin(true)
        this.setData({ busyId: '' })
        wx.showToast({ title: '看完视频才能双倍签到', icon: 'none' })
        return null
      })
      .catch(() => {
        this.setData({ busyId: '' })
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

  onMakeupDate(event) {
    if (this.data.busyId) return
    const index = Number(event.currentTarget.dataset.index || 0)
    const target = (this.data.makeupDates || [])[index]
    if (target) this.chooseMakeupSource(target)
  },

  chooseMakeupSource(target) {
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
    if (this.data.busyId) return
    this.setData({ busyId: 'makeup' })
    this.showRewardedAd()
      .then((ended) => {
        if (ended) return this.submitMakeup(target.date, 'ad', target.ad_nonce)
        this.setData({ busyId: '' })
        wx.showToast({ title: '看完视频才能补签', icon: 'none' })
        return null
      })
      .catch(() => {
        this.setData({ busyId: '' })
        wx.showToast({ title: '广告加载失败，请稍后再试', icon: 'none' })
      })
  },

  submitMakeup(date, source, adNonce) {
    if (this.data.busyId === 'makeup-submitting') return
    this.setData({ busyId: 'makeup-submitting' })
    makeupCheckin(date, source, adNonce)
      .then((result) => {
        this.setData({ busyId: '' })
        wx.showToast({
          title: '补签成功 +' + Number(result.makeup_awarded || 0),
          icon: 'none'
        })
        this.load(true)
      })
      .catch((error) => {
        this.setData({ busyId: '' })
        wx.showToast({ title: (error && error.message) || '补签失败', icon: 'none' })
        this.load(true)
      })
  },

  submitCheckin(double) {
    if (this.data.busyId === 'submitting') return
    this.setData({ busyId: 'submitting' })
    const data = double ? { double: true, ad_nonce: this.data.adNonce } : {}
    request('/points/checkin', { method: 'POST', data })
      .then((result) => {
        this.setData({ busyId: '' })
        const awarded = Number(result.checkin_awarded || result.checkin_points || 1)
        wx.showToast({
          title: (result.doubled ? '双倍签到 +' : '签到成功 +') + awarded,
          icon: 'none'
        })
        this.load(true)
      })
      .catch((error) => {
        this.setData({ busyId: '' })
        wx.showToast({ title: (error && error.message) || '签到失败', icon: 'none' })
        this.load(true)
      })
  },

  showRewardedAd() {
    return new Promise((resolve, reject) => {
      if (!rewarded.supported()) {
        reject(new Error('当前微信版本不支持激励视频'))
        return
      }
      const units = (this.data.adUnits.length ? this.data.adUnits : [this.data.adUnitId])
        .map((item) => String(item || '').trim())
        .filter(Boolean)
      if (!units.length) {
        reject(new Error('广告加载失败'))
        return
      }
      let index = 0
      const open = (unit) => {
        // 同一广告位复用同一个实例，onError/onClose 只绑定一次
        const entry = rewarded.bind(unit)
        if (!entry) {
          fail(new Error('广告加载失败'))
          return
        }
        let settled = false
        const finish = () => {
          settled = true
          rewarded.release(entry)
        }
        const fail = (error) => {
          if (settled) return
          finish()
          if (index + 1 < units.length) {
            index += 1
            open(units[index])
            return
          }
          reject(error || new Error('广告加载失败'))
        }
        entry.onError = () => fail(new Error('广告加载失败'))
        entry.onClose = (result) => {
          if (settled) return
          finish()
          resolve(!!(result && result.isEnded))
        }
        entry.ad
          .load()
          .then(() => entry.ad.show())
          .catch(() => {
            if (settled) return
            entry.ad.load().then(() => entry.ad.show()).catch(() => fail(new Error('广告加载失败')))
          })
      }
      open(units[0])
    })
  },

  findTask(id) {
    const list = this.data.tasks || []
    for (let i = 0; i < list.length; i += 1) {
      if (list[i].id === id) return list[i]
    }
    return null
  },

  reportShare() {
    reportTask('share', {})
      .then((state) => {
        this.applyState(state)
        const share = this.findTask('share')
        if (share && share.done) wx.showToast({ title: '分享奖励已到账', icon: 'none' })
      })
      .catch(() => null)
  },

  applyState(state) {
    if (!state) return
    const units = (state.ad_units || []).filter(Boolean)
    this.setData({
      balance: state.balance || 0,
      totalEarned: state.total_earned || 0,
      streak: state.streak || 0,
      todayChecked: !!state.today_checked,
      adUnitId: String(state.ad_unit_id || ''),
      adUnits: units,
      adNonce: String(state.ad_nonce || ''),
      tasks: state.tasks || []
    })
  },

  goPointLogs() {
    wx.navigateTo({ url: '/pages/point-logs/point-logs' })
  },

  goPointShop() {
    wx.navigateTo({ url: '/pages/point-shop/point-shop' })
  },

  onShareAppMessage() {
    this.reportShare()
    return {
      title: '海量素材相册，签到就能解锁',
      path: '/pages/index/index'
    }
  }
})
