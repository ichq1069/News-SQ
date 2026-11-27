const { request, updateProfile, updateProfileFields, updateProfileCredentials, uploadProfileAvatar } = require('../../utils/api')
const theme = require('../../utils/theme')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

function followState(follows) {
  const list = Array.isArray(follows) ? follows : []
  const subscribed = list.some((item) => item && item.subscribed)
  const unsubscribed = list.some((item) => item && item.subscribed === false)
  if (subscribed) return { label: '已关联', tone: 'is-on' }
  if (unsubscribed) return { label: '已取消关注', tone: 'is-off' }
  return { label: '未关联', tone: '' }
}

Page({
  behaviors: [uiThemeBehavior],

  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    saving: false,
    dirty: false,
    nickname: '',
    avatarUrl: '',
    avatarPreview: '',
    avatarPath: '',
    avatarText: '微',
    uid: '',
    birthDays: 0,
    createdAt: '',
    groups: [],
    activeGroupName: '',
    officialFollow: [],
    loginLabel: '未关联',
    loginTone: '',
    customFields: [],
    fieldValues: {},
    profileComplete: false,
    qq: '',
    passwordInput: '',
    oldPasswordInput: '',
    hasPassword: false
  },

  onLoad() {
    this.loadProfile()
  },

  onShow() {
    const themeClass = theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light'
    if (themeClass !== this.data.themeClass) {
      this.setData({ themeClass })
    }
  },

  onUnload() {
    this.alertOnLeave(false)
  },

  loadProfile() {
    this.setData({ loading: true })
    return request('/profile')
      .then((data) => {
        this.applyProfile(data || {})
        this.setData({ loading: false })
      })
      .catch((error) => {
        this.setData({ loading: false })
        wx.showToast({ title: (error && error.message) || '资料加载失败', icon: 'none' })
      })
  },

  applyProfile(profile) {
    const groups = profile.groups || []
    const activeGroup = profile.active_group || groups.find((group) => group.active) || null
    const fields = (profile.custom_fields || []).map((field, index) => ({
      ...field,
      index,
      selectedIndex: Math.max(0, (field.options || []).indexOf(field.value)),
      value: field.value || ''
    }))
    const values = {}
    fields.forEach((field) => {
      values[field.key] = field.value
    })
    const nickname = profile.nickname || ''
    const follow = followState(profile.official_follow)
    this.setData({
      nickname,
      avatarUrl: profile.avatar_url || '',
      avatarPreview: '',
      avatarPath: '',
      avatarText: nickname ? nickname.slice(0, 1) : '微',
      uid: profile.uid || '',
      birthDays: Number(profile.birth_days || 0),
      createdAt: profile.created_at || '',
      groups,
      activeGroupName: activeGroup ? (activeGroup.name || '') : '',
      officialFollow: profile.official_follow || [],
      loginLabel: follow.label,
      loginTone: follow.tone,
      customFields: fields,
      fieldValues: values,
      profileComplete: !!profile.profile_complete,
      qq: profile.qq || '',
      hasPassword: !!profile.has_password,
      passwordInput: '',
      oldPasswordInput: '',
      dirty: false
    })
    this.alertOnLeave(false)
  },

  setDirty(dirty) {
    this.setData({ dirty })
    this.alertOnLeave(dirty)
  },

  alertOnLeave(enable) {
    try {
      if (enable) {
        if (wx.enableAlertBeforeUnload) {
          wx.enableAlertBeforeUnload({ message: '资料还没有保存，确定离开吗？' })
        }
      } else if (wx.disableAlertBeforeUnload) {
        wx.disableAlertBeforeUnload()
      }
    } catch (error) {
      // 低版本基础库不支持离开确认，忽略即可
    }
  },

  onChooseAvatar(event) {
    const filePath = event.detail && event.detail.avatarUrl
    if (!filePath) return
    wx.navigateTo({
      url: `/pages/image-crop/image-crop?type=avatar&path=${encodeURIComponent(filePath)}`,
      events: {
        done: (cropped) => {
          if (!cropped) return
          this.setData({ avatarPath: cropped, avatarPreview: cropped })
          this.setDirty(true)
        }
      }
    })
  },

  onNicknameInput(event) {
    const nickname = (event.detail && event.detail.value) || ''
    this.setData({ nickname, avatarText: nickname ? nickname.slice(0, 1) : '微' })
    this.setDirty(true)
  },

  onQqInput(event) {
    this.setData({ qq: (event.detail && event.detail.value) || '' })
    this.setDirty(true)
  },

  onPasswordInput(event) {
    this.setData({ passwordInput: (event.detail && event.detail.value) || '' })
    this.setDirty(true)
  },

  onOldPasswordInput(event) {
    this.setData({ oldPasswordInput: (event.detail && event.detail.value) || '' })
    this.setDirty(true)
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
    this.setDirty(true)
  },

  onFieldPick(event) {
    const key = event.currentTarget.dataset.key
    const index = Number(event.detail.value)
    const fields = this.data.customFields.map((field) => {
      if (field.key !== key) return field
      const options = field.options || []
      return Object.assign({}, field, { selectedIndex: index, value: options[index] || '' })
    })
    const values = Object.assign({}, this.data.fieldValues)
    values[key] = fields.find((field) => field.key === key).value
    this.setData({ fieldValues: values, customFields: fields })
    this.setDirty(true)
  },

  onFieldDate(event) {
    const key = event.currentTarget.dataset.key
    const value = (event.detail && event.detail.value) || ''
    const fields = this.data.customFields.map((field) =>
      field.key === key ? Object.assign({}, field, { value }) : field
    )
    const values = Object.assign({}, this.data.fieldValues)
    values[key] = value
    this.setData({ fieldValues: values, customFields: fields })
    this.setDirty(true)
  },

  save() {
    if (this.data.saving || !this.data.dirty) return
    const nickname = String(this.data.nickname || '').trim()
    if (!nickname) {
      wx.showToast({ title: '请填写昵称', icon: 'none' })
      return
    }
    const missing = this.data.customFields.find(
      (field) => field.required && !String(field.value || '').trim()
    )
    if (missing) {
      wx.showToast({ title: `请填写${missing.label}`, icon: 'none' })
      return
    }
    const values = {}
    this.data.customFields.forEach((field) => {
      values[field.key] = field.value
    })
    const avatarPath = this.data.avatarPath
    const qq = String(this.data.qq || '').trim()
    const passwordInput = String(this.data.passwordInput || '')
    const oldPasswordInput = String(this.data.oldPasswordInput || '')
    if (qq && !/^\d{5,20}$/.test(qq)) {
      wx.showToast({ title: 'QQ 号须为 5-20 位数字', icon: 'none' })
      return
    }
    if (passwordInput && passwordInput.length < 6) {
      wx.showToast({ title: '密码至少 6 位', icon: 'none' })
      return
    }
    if (passwordInput && this.data.hasPassword && !oldPasswordInput) {
      wx.showToast({ title: '请填写原密码', icon: 'none' })
      return
    }
    const credentials = {}
    if (qq) credentials.qq = qq
    if (passwordInput) {
      credentials.password = passwordInput
      if (oldPasswordInput) credentials.old_password = oldPasswordInput
    }
    this.setData({ saving: true })

    const avatarTask = avatarPath ? uploadProfileAvatar(avatarPath) : Promise.resolve(null)
    avatarTask
      .then((avatar) => {
        const avatarUrl = (avatar && avatar.avatar_url) || this.data.avatarUrl
        return updateProfile(nickname).then((profile) => ({ profile, avatarUrl }))
      })
      .then((state) => {
        if (!this.data.customFields.length) return state
        return updateProfileFields(values).then((profile) => ({
          profile: profile || state.profile,
          avatarUrl: state.avatarUrl
        }))
      })
      .then((state) => {
        const hasCred = Object.keys(credentials).length > 0
        if (!hasCred) return state
        return updateProfileCredentials(credentials).then((profile) => ({
          profile: profile || state.profile,
          avatarUrl: state.avatarUrl
        }))
      })
      .then(({ profile, avatarUrl }) => {
        const merged = Object.assign({}, profile, { nickname, avatar_url: avatarUrl, qq })
        this.applyProfile(merged)
        const globalData = getApp().globalData
        globalData.profile = Object.assign({}, globalData.profile || {}, {
          nickname: merged.nickname,
          avatar_url: merged.avatar_url,
          uid: merged.uid || ''
        })
        this.setData({ saving: false })
        wx.showToast({ title: '资料已保存', icon: 'success' })
        setTimeout(() => {
          if (getCurrentPages().length > 1) {
            wx.navigateBack()
          }
        }, 600)
      })
      .catch((error) => {
        this.setData({ saving: false })
        wx.showToast({ title: (error && error.message) || '保存失败', icon: 'none' })
      })
  }
})
