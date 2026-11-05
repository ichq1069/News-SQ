const config = require('../../config')
const { request, updateProfileFields } = require('../../utils/api')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    version: config.version || '',
    officialBound: false,
    officialAccounts: [],
    officialAccountsLabel: '',
    bindOpen: false,
    bindLoading: false,
    bindQr: '',
    bindQrs: [],
    bindFallback: '',
    bindServiceName: '',
    bindHint: '',
    bindUnsubscribed: false,
    bindHasUnsubscribed: false,
    customFields: [],
    profileLoading: false,
    profileSaving: false,
    fieldValues: {}
  },

  onLoad(options) {
    this._autoBind = Boolean(options && options.bind)
  },

  onShow() {
    this.loadProfile()
    if (this._autoBind) {
      this._autoBind = false
      this.openOfficialBind()
    }
  },

  loadProfile() {
    this.setData({ profileLoading: true })
    return request('/profile')
      .then((data) => {
        const fields = (data.custom_fields || []).map((field, index) => ({
          ...field,
          index,
          selectedIndex: Math.max(0, (field.options || []).indexOf(field.value)),
          value: field.value || ''
        }))
        const values = {}
        fields.forEach((field) => {
          values[field.key] = field.value
        })
        this.setData({ profileLoading: false, customFields: fields, fieldValues: values })
      })
      .catch(() => {
        this.setData({ profileLoading: false })
      })
  },

  onFieldInput(event) {
    const key = event.currentTarget.dataset.key
    const value = event.detail.value
    const values = Object.assign({}, this.data.fieldValues)
    values[key] = value
    const fields = this.data.customFields.map((field) =>
      field.key === key ? Object.assign({}, field, { value }) : field
    )
    this.setData({ fieldValues: values, customFields: fields })
  },

  onFieldPick(event) {
    const key = event.currentTarget.dataset.key
    const index = Number(event.detail.value)
    const fields = this.data.customFields.map((field) => {
      if (field.key !== key) return field
      const options = field.options || []
      const value = options[index] || ''
      return Object.assign({}, field, { selectedIndex: index, value })
    })
    const values = Object.assign({}, this.data.fieldValues)
    values[key] = fields.find((field) => field.key === key).value
    this.setData({ fieldValues: values, customFields: fields })
  },

  saveProfileFields() {
    if (this.data.profileSaving) return
    const payload = {}
    this.data.customFields.forEach((field) => {
      payload[field.key] = field.value
    })
    const missing = this.data.customFields.find(
      (field) => field.required && !String(field.value || '').trim()
    )
    if (missing) {
      wx.showToast({ title: this.data.customFields.length ? '请填写' + missing.label : '', icon: 'none' })
      return
    }
    this.setData({ profileSaving: true })
    updateProfileFields(payload)
      .then(() => {
        this.setData({ profileSaving: false })
        wx.showToast({ title: '资料已保存', icon: 'success' })
        this.loadProfile()
      })
      .catch((error) => {
        this.setData({ profileSaving: false })
        wx.showToast({ title: (error && error.message) || '保存失败', icon: 'none' })
      })
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
  },

  openOfficialBind() {
    this.setData({ bindOpen: true })
    this.refreshOfficialBind()
  },

  closeOfficialBind() {
    this.setData({ bindOpen: false })
  },

  refreshOfficialBind() {
    if (this.data.bindLoading) return Promise.resolve()
    this.setData({ bindLoading: true })
    return request('/bind/official')
      .then((data) => {
        const accounts = data.accounts || []
        const bound = Boolean(data.bound)
        const follows = data.follows || []
        const unsubscribedNames = follows
          .filter((item) => item && item.subscribed === false && item.name)
          .map((item) => item.name)
        const hasUnsubscribed = unsubscribedNames.length > 0
        const rawQrs = data.qrs || []
        const qrs = rawQrs.length
          ? rawQrs
          : (data.qr_url ? [{ id: 0, name: '', type: 'service', qr_url: data.qr_url, direct: true }] : [])
        const qrsView = qrs.map((item) => Object.assign({}, item, {
          typeLabel: item.type === 'subscription' ? '订阅号' : '服务号'
        }))
        const hasSubscription = qrsView.some((item) => item.type === 'subscription')
        let fallback = ''
        if (!bound) {
          fallback = hasSubscription
            ? '订阅号会回复 6 位绑定码，直接回复该码即可完成关联；未收到可在订阅号发送「绑定」。'
            : '未自动关联时，在订阅号发送「绑定」获取 6 位绑定码，再到服务号发送该码即可完成绑定。'
        }
        let hint = '扫码关注后自动关联，无需来回切换'
        if (bound && hasUnsubscribed) hint = unsubscribedNames[0] + ' 已取关，重新关注可恢复关联'
        else if (bound) hint = '已关联，无需来回切换'
        else if (hasUnsubscribed) hint = '公众号已取消关注，重新关注后自动恢复关联'
        this.setData({
          bindLoading: false,
          officialBound: bound,
          bindUnsubscribed: hasUnsubscribed,
          bindHasUnsubscribed: hasUnsubscribed,
          officialAccounts: accounts,
          officialAccountsLabel: accounts.map((item) => item.name).join(' · ') || (bound ? '已关联公众号' : ''),
          bindQr: qrsView.length ? qrsView[0].qr_url : '',
          bindQrs: qrsView,
          bindFallback: fallback,
          bindServiceName: (qrsView[0] && qrsView[0].name) || (data.service && data.service.name) || '公众号',
          bindHint: hint
        })
      })
      .catch((error) => {
        this.setData({ bindLoading: false, bindHint: error.message || '加载失败' })
      })
  },

  noop() {},

  openPrivacy() {
    if (!wx.openPrivacyContract) {
      wx.showToast({ title: '当前微信版本不支持', icon: 'none' })
      return
    }
    wx.openPrivacyContract({
      fail: () => wx.showToast({ title: '隐私协议打开失败', icon: 'none' })
    })
  },

  copyHomePath() {
    wx.setClipboardData({
      data: '/pages/index/index',
      success: () => wx.showToast({ title: '路径已复制', icon: 'none' })
    })
  },

  goAbout() {
    wx.navigateTo({ url: '/pages/about/about' })
  },

  onShareAppMessage() {
    return { title: '我的相册', path: '/pages/index/index' }
  }
})
