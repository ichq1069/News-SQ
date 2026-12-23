const { request } = require('../../utils/api')
const reviewer = require('../../utils/reviewer')
const theme = require('../../utils/theme')

const DATE_MODE_OPTIONS = [
  { value: 'before_today_keep', label: '今天之前可看（24 小时）' },
  { value: 'before_today_expire', label: '今天之前可看（次日失效）' },
  { value: 'before_issue_keep', label: '发行时刻之前可看' },
  { value: 'same_day_only', label: '仅看当天上传' }
]

const LINK_MODE_LABELS = {
  per_user_daily: '每人每天一条',
  daily_public: '每天一条公共链接',
  per_user_permanent: '每人一条长期链接'
}

const PERMISSION_OPTIONS = [
  { value: 'public', label: '公开' },
  { value: 'private', label: '私有' },
  { value: 'restricted', label: '私域' }
]

const UNLOCK_OPTIONS = [
  { value: 'miniapp', label: '小程序内网页' },
  { value: 'browser', label: '复制链接到浏览器' },
  { value: 'both', label: '小程序 + 浏览器均可' }
]

function indexOf(options, value) {
  let found = 0
  options.forEach((item, i) => {
    if (item.value === value) found = i
  })
  return found
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.initialClass(),
    mode: 'list',
    loading: true,
    error: '',
    keyword: '',
    items: [],
    detail: null,
    saving: false,
    form: {
      albumName: '',
      keyword: '',
      dateMode: 'before_today_keep',
      linkMode: '',
      enabled: true,
      searchable: true,
      searchVisible: true,
      inWechatBrowsing: true,
      unlockOpenMode: 'miniapp',
      shareEnabled: true,
      permission: 'public',
      accessPassword: '',
      allowTouristUpload: false,
      domainSlug: ''
    },
    dateModeLabels: DATE_MODE_OPTIONS.map((item) => item.label),
    dateModeIndex: 0,
    permissionLabels: PERMISSION_OPTIONS.map((item) => item.label),
    permissionIndex: 0,
    unlockLabels: UNLOCK_OPTIONS.map((item) => item.label),
    unlockIndex: 0,
    linkModeLabel: '',
    dateModeLabel: DATE_MODE_OPTIONS[0].label,
    permissionLabel: PERMISSION_OPTIONS[0].label,
    unlockLabel: UNLOCK_OPTIONS[0].label
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    if (this.data.mode === 'list') this.loadList()
  },

  onPullDownRefresh() {
    const done = () => wx.stopPullDownRefresh()
    if (this.data.mode === 'detail' && this.data.detail) {
      this.loadDetail(this.data.detail.id).then(done, done)
      return
    }
    this.loadList().then(done, done)
  },

  loadList() {
    this.setData({ loading: true, error: '' })
    return reviewer
      .isReviewer()
      .then((ok) => {
        if (!ok) {
          this.setData({ items: [], loading: false, error: '当前账号无审核权限' })
          return null
        }
        return this.fetchList()
      })
      .catch((error) => {
        this.setData({ items: [], loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  fetchList() {
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) throw new Error(getApp().globalData.loginError || '登录失败')
        const params = {}
        if (this.data.keyword) params.keyword = this.data.keyword
        return request('/admin/bindings', { data: params })
      })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          ...item,
          dateLabel: DATE_MODE_OPTIONS[indexOf(DATE_MODE_OPTIONS, item.date_mode)].label,
          linkLabel: LINK_MODE_LABELS[item.link_mode] || item.link_mode
        }))
        this.setData({ items, loading: false })
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  onKeywordInput(event) {
    this.setData({ keyword: event.detail.value })
  },

  onKeywordConfirm() {
    this.loadList()
  },

  clearKeyword() {
    this.setData({ keyword: '' })
    this.loadList()
  },

  openDetail(event) {
    const id = Number(event.currentTarget.dataset.id || 0)
    if (!id) return
    this.setData({ mode: 'detail', loading: true, error: '' })
    this.loadDetail(id)
  },

  backToList() {
    this.setData({ mode: 'list', detail: null })
    this.loadList()
  },

  loadDetail(id) {
    this.setData({ loading: true, error: '' })
    return request(`/admin/bindings/${id}`)
      .then((data) => this.applyDetail(data))
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  applyDetail(data) {
    const album = data.album || {}
    const dateIndex = indexOf(DATE_MODE_OPTIONS, data.date_mode)
    const permissionIndex = indexOf(PERMISSION_OPTIONS, album.permission)
    const unlockIndex = indexOf(UNLOCK_OPTIONS, data.unlock_open_mode)
    this.setData({
      loading: false,
      detail: {
        id: data.id,
        album_id: data.album_id,
        album_name: data.album_name,
        cover_url: album.cover_url || '',
        image_count: album.image_count || 0,
        share_url: data.share_url || ''
      },
      form: {
        albumName: album.name || data.album_name || '',
        keyword: data.keyword || '',
        dateMode: data.date_mode,
        linkMode: data.link_mode,
        enabled: !!data.enabled,
        searchable: !!data.searchable,
        searchVisible: !!data.search_visible,
        inWechatBrowsing: !!data.in_wechat_browsing,
        unlockOpenMode: data.unlock_open_mode || 'miniapp',
        shareEnabled: data.share_enabled !== false,
        permission: album.permission || 'public',
        accessPassword: '',
        allowTouristUpload: !!album.allow_tourist_upload,
        domainSlug: album.domain_slug || ''
      },
      dateModeIndex: dateIndex,
      dateModeLabel: DATE_MODE_OPTIONS[dateIndex].label,
      permissionIndex,
      permissionLabel: PERMISSION_OPTIONS[permissionIndex].label,
      unlockIndex,
      unlockLabel: UNLOCK_OPTIONS[unlockIndex].label,
      linkModeLabel: LINK_MODE_LABELS[data.link_mode] || data.link_mode
    })
  },

  onFormInput(event) {
    const field = event.currentTarget.dataset.field
    if (!field) return
    this.setData({ [`form.${field}`]: event.detail.value })
  },

  onSwitch(event) {
    const field = event.currentTarget.dataset.field
    if (!field) return
    this.setData({ [`form.${field}`]: !!event.detail.value })
  },

  onDateModeChange(event) {
    const index = Number(event.detail.value || 0)
    this.setData({
      dateModeIndex: index,
      dateModeLabel: DATE_MODE_OPTIONS[index].label,
      'form.dateMode': DATE_MODE_OPTIONS[index].value
    })
  },

  onPermissionChange(event) {
    const index = Number(event.detail.value || 0)
    this.setData({
      permissionIndex: index,
      permissionLabel: PERMISSION_OPTIONS[index].label,
      'form.permission': PERMISSION_OPTIONS[index].value
    })
  },

  onUnlockChange(event) {
    const index = Number(event.detail.value || 0)
    this.setData({
      unlockIndex: index,
      unlockLabel: UNLOCK_OPTIONS[index].label,
      'form.unlockOpenMode': UNLOCK_OPTIONS[index].value
    })
  },

  copyShareUrl() {
    const url = (this.data.detail && this.data.detail.share_url) || ''
    if (!url) return
    wx.setClipboardData({ data: url })
  },

  save() {
    const detail = this.data.detail
    if (!detail || this.data.saving) return
    const form = this.data.form
    if (!form.albumName.trim()) {
      wx.showToast({ title: '相册名称不能为空', icon: 'none' })
      return
    }
    this.setData({ saving: true })
    const bindingPayload = {
      keyword: form.keyword,
      date_mode: form.dateMode,
      enabled: form.enabled,
      searchable: form.searchable,
      search_visible: form.searchVisible,
      in_wechat_browsing: form.inWechatBrowsing,
      unlock_open_mode: form.unlockOpenMode,
      share_enabled: form.shareEnabled !== false
    }
    const albumPayload = {
      name: form.albumName.trim(),
      permission: form.permission,
      allow_tourist_upload: form.allowTouristUpload,
      domain_slug: form.domainSlug
    }
    if (form.accessPassword) albumPayload.access_password = form.accessPassword
    request(`/admin/bindings/${detail.id}`, { method: 'PUT', data: bindingPayload })
      .then(() => request(`/admin/bindings/${detail.id}/album`, { method: 'PUT', data: albumPayload }))
      .then((data) => {
        wx.showToast({ title: '已保存', icon: 'success' })
        this.loadDetail(detail.id)
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '保存失败', icon: 'none' })
      })
      .then(() => this.setData({ saving: false }))
  }
})
