const { request } = require('../../utils/api')
const config = require('../../config')
const theme = require('../../utils/theme')
const rewardedAd = require('../../utils/rewarded-ad')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const SUPPORTED_OPEN_EXTS = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx']

function formatSize(bytes) {
  const value = Number(bytes || 0)
  if (!value) return ''
  if (value >= 1024 * 1024) return (value / 1024 / 1024).toFixed(1) + ' MB'
  if (value >= 1024) return Math.round(value / 1024) + ' KB'
  return value + ' B'
}

function formatDateTime(value) {
  if (!value) return ''
  const text = String(value).replace('T', ' ')
  return text.length >= 16 ? text.slice(5, 16) : text
}

function decorate(item) {
  const src = item || {}
  const deliveryType = String(src.delivery_type || 'file')
  const requiresCode = !!src.requires_code || src.is_public === false
  const methods = Array.isArray(src.methods) ? src.methods : []
  const pointsCost = Number(src.points_cost || 0)
  const validHours = Number(src.valid_hours || 0)
  const category = String(src.category || '').trim()
  const expiresAt = String(src.expires_at || '')
  const unlockExpiresAt = String(src.unlock_expires_at || '')
  const summaryTags = [requiresCode ? '取件码' : '公开']
  if (methods.indexOf('ad') >= 0) summaryTags.push('看视频')
  if (methods.indexOf('points') >= 0) summaryTags.push(pointsCost + '积分')
  if (methods.indexOf('free') >= 0) summaryTags.push('免费')
  const baseHint = validHours > 0
    ? '取件后 ' + validHours + ' 小时内有效，超时需重新取件。'
    : '取件后本账号可长期查看和下载。'
  let ruleHint = ''
  if (methods.indexOf('ad') >= 0) {
    ruleHint = methods.indexOf('points') >= 0
      ? '观看视频需完整播放、不可跳过；使用积分兑换可跳过视频。'
      : '观看视频需完整播放、不可跳过。'
  }
  const unlockHint = ruleHint ? ruleHint + baseHint : baseHint
  let unlockExpiresText = ''
  if (src.unlocked) {
    unlockExpiresText = unlockExpiresAt
      ? '本次取件有效期至 ' + formatDateTime(unlockExpiresAt)
      : '已解锁，可长期查看和下载。'
  }
  return Object.assign({}, src, {
    category,
    requiresCode,
    codeVerified: !!src.code_verified,
    methods,
    summaryTags,
    sizeText: formatSize(src.file_size),
    deliveryLabel: deliveryType === 'file' ? '文件' : deliveryType === 'link' ? '链接' : '提取码',
    canAd: methods.indexOf('ad') >= 0,
    canPoints: methods.indexOf('points') >= 0 && pointsCost > 0,
    canFree: methods.indexOf('free') >= 0,
    validBadge: validHours > 0 ? '限时' + validHours + '小时' : '',
    expiresText: expiresAt ? '限时截止 ' + formatDateTime(expiresAt) : '',
    unlockExpiresText,
    unlockHint
  })
}

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    loading: true,
    error: '',
    items: [],
    categories: [],
    categoryTabs: [],
    showTabs: false,
    activeCategory: '',
    balance: 0,
    detailOpen: false,
    detailLoading: false,
    active: null,
    codeInput: '',
    codeVerifying: false,
    codeVerified: false,
    unlocking: false,
    downloading: false
  },

  onLoad(options) {
    this._codeTokens = {}
    const deepId = this.parseDeepLinkId(options)
    this._pendingDetailId = deepId
    const loading = this.load()
    if (!deepId) return loading
    return loading.then(() => {
      if (this._pendingDetailId === deepId) this.openDetailById(deepId)
    })
  },

  parseDeepLinkId(options) {
    const opts = options || {}
    let raw = ''
    if (opts.id) raw = opts.id
    else if (opts.item_id) raw = opts.item_id
    else if (opts.scene) {
      raw = String(opts.scene)
      try {
        raw = decodeURIComponent(raw)
      } catch (e) {}
    }
    const text = String(raw || '').trim()
    const match = text.match(/^(?:p|pickup[_-]?)?(\d+)$/i)
    return match ? Number(match[1]) : 0
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    if (!this._loadedOnce) return
    this.load({ silent: true })
  },

  onPullDownRefresh() {
    this.load({ silent: true }).then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  adUnits() {
    const loginResult = (getApp().globalData && getApp().globalData.loginResult) || {}
    const units = (loginResult.ad_units || [])
      .map((item) => String(item && item.ad_unit_id ? item.ad_unit_id : item || ''))
      .filter(Boolean)
    if (!units.length) {
      const fallback = String(loginResult.ad_unit_id || config.adUnitId || '').trim()
      if (fallback) units.push(fallback)
    }
    return units
  },

  getCodeToken(itemId) {
    const map = this._codeTokens || {}
    const record = map[String(itemId)]
    if (!record) return ''
    if (record.expiresAt && record.expiresAt <= Date.now()) {
      delete map[String(itemId)]
      return ''
    }
    return record.token
  },

  saveCodeToken(itemId, token, expiresIn) {
    if (!token) return
    if (!this._codeTokens) this._codeTokens = {}
    const seconds = Number(expiresIn || 1800)
    this._codeTokens[String(itemId)] = {
      token: String(token),
      expiresAt: Date.now() + seconds * 1000
    }
  },

  tokenPayload() {
    const active = this.data.active
    const token = active && active.requiresCode ? this.getCodeToken(active.id) : ''
    return token ? { code_token: token } : {}
  },

  load(options) {
    const opts = options || {}
    const category = typeof opts.category === 'string' ? opts.category : this.data.activeCategory
    if (!opts.silent) this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) throw new Error((getApp().globalData && getApp().globalData.loginError) || '登录失败')
        const units = this.adUnits()
        rewardedAd.preload(units, this)
        const query = category ? '?category=' + encodeURIComponent(category) : ''
        return request('/pickup' + query)
      })
      .then((data) => {
        this._loadedOnce = true
        const items = ((data && data.items) || []).map(decorate)
        const cats = Array.isArray(data && data.categories) ? data.categories : []
        let total = 0
        cats.forEach((cat) => {
          total += Number((cat && cat.count) || 0)
        })
        const categoryTabs = [{ name: '', label: '全部', count: total }].concat(
          cats.map((cat) => ({
            name: String((cat && cat.name) || ''),
            label: String((cat && cat.name) || ''),
            count: Number((cat && cat.count) || 0)
          }))
        )
        const showTabs = cats.length > 1 || (cats.length === 1 && String(cats[0].name || '') !== '未分类')
        this.setData({
          items,
          categories: cats,
          categoryTabs,
          showTabs,
          activeCategory: category,
          balance: Number((data && data.balance) || 0),
          loading: false,
          error: ''
        })
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  retry() {
    this.load()
  },

  tapCategory(event) {
    const name = String(event.currentTarget.dataset.name || '')
    if (name === this.data.activeCategory) return
    this.setData({ activeCategory: name })
    this.load({ category: name, silent: true })
  },

  fetchDetail(id, options) {
    const opts = options || {}
    const token = this.getCodeToken(id)
    const query = token ? '?code_token=' + encodeURIComponent(token) : ''
    if (!opts.silent) this.setData({ detailLoading: true })
    return request('/pickup/' + id + query).then((data) => {
      const active = decorate(data)
      this.setData({
        active,
        detailLoading: false,
        codeVerified: !!(data && data.code_verified)
      })
      return active
    })
  },

  openDetail(event) {
    return this.openDetailById(Number(event.currentTarget.dataset.id || 0))
  },

  openDetailById(id) {
    const itemId = Number(id || 0)
    if (!itemId) return Promise.resolve()
    this.setData({
      detailOpen: true,
      detailLoading: true,
      active: null,
      codeInput: '',
      codeVerifying: false,
      codeVerified: false
    })
    return this.fetchDetail(itemId).catch((error) => {
      this.setData({ detailOpen: false, detailLoading: false })
      wx.showToast({ title: (error && error.message) || '加载失败', icon: 'none' })
    })
  },

  closeDetail() {
    if (this.data.unlocking || this.data.codeVerifying) return
    this.setData({ detailOpen: false })
  },

  stopTap() {},

  onCodeInput(event) {
    this.setData({ codeInput: (event && event.detail && event.detail.value) || '' })
  },

  verifyCode() {
    const active = this.data.active
    if (!active || this.data.codeVerifying) return Promise.resolve()
    const code = String(this.data.codeInput || '').trim()
    if (!code) {
      wx.showToast({ title: '请输入取件码', icon: 'none' })
      return Promise.resolve()
    }
    this.setData({ codeVerifying: true })
    return request('/pickup/' + active.id + '/verify', { method: 'POST', data: { code } })
      .then((data) => {
        this.saveCodeToken(active.id, data && data.code_token, data && data.code_expires_in)
        const cleaned = Object.assign({}, data)
        delete cleaned.code_token
        this.refreshActive(cleaned)
        this.setData({ codeInput: '', codeVerifying: false, codeVerified: true })
        const reward = Number((data && data.pickup_reward_points) || 0)
        wx.showToast({
          title: data && data.unlocked ? (reward > 0 ? '取件成功，积分 +' + reward : '取件成功') : '取件码已验证',
          icon: data && data.unlocked ? 'success' : 'none'
        })
      })
      .catch((error) => {
        this.setData({ codeVerifying: false })
        wx.showToast({ title: (error && error.message) || '取件码校验失败', icon: 'none' })
      })
  },

  refreshActive(data) {
    const active = decorate(data)
    const items = this.data.items.map((item) => {
      if (Number(item.id) !== Number(active.id)) return item
      return decorate(Object.assign({}, item, {
        unlocked: active.unlocked,
        unlock_method: active.unlock_method,
        unlocked_at: active.unlocked_at,
        unlock_expires_at: active.unlock_expires_at,
        unlock_expires_text: active.unlock_expires_text,
        locked: active.locked,
        code_verified: active.code_verified,
        methods: active.methods,
        ad_enabled: active.ad_enabled,
        points_cost: active.points_cost,
        free: active.free
      }))
    })
    this.setData({
      active,
      items,
      balance: typeof data.balance === 'number' ? data.balance : this.data.balance,
      codeVerified: !!active.code_verified
    })
  },

  unlockByFree() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    return this.submitUnlock(Object.assign({ method: 'free' }, this.tokenPayload()))
  },

  unlockByPoints() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    const cost = Number(active.points_cost || 0)
    if (cost <= 0) return
    wx.showModal({
      title: '积分取件',
      content: '使用 ' + cost + ' 积分兑换「' + active.title + '」？',
      confirmText: '兑换',
      success: (res) => {
        if (!res.confirm) return
        this.submitUnlock(Object.assign({ method: 'points' }, this.tokenPayload()))
      }
    })
  },

  unlockByAd() {
    const active = this.data.active
    if (!active || this.data.unlocking) return
    if (active.requiresCode && !active.codeVerified) {
      wx.showToast({ title: '请先验证取件码', icon: 'none' })
      return
    }
    const units = this.adUnits()
    if (!units.length) {
      wx.showToast({ title: '暂无可用激励视频', icon: 'none' })
      return
    }
    const codePayload = this.tokenPayload()
    this.setData({ unlocking: true })
    request('/pickup/' + active.id + '/nonce', { method: 'POST', data: codePayload })
      .then((nonceData) => {
        if (nonceData && nonceData.already) {
          return this.fetchDetail(active.id, { silent: true }).then(() => null)
        }
        const nonce = String((nonceData && nonceData.nonce) || '')
        if (!nonce) throw new Error('获取广告凭证失败')
        return rewardedAd.show(units, this).then((isEnded) => {
          if (!isEnded) throw new Error('需要完整观看视频才能取件')
          return this.sendUnlock(Object.assign({ method: 'ad', nonce }, codePayload))
        })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '取件失败', icon: 'none' })
      })
      .then(() => this.setData({ unlocking: false }))
  },

  sendUnlock(payload) {
    const active = this.data.active
    if (!active) return Promise.resolve()
    return request('/pickup/' + active.id + '/unlock', {
      method: 'POST',
      data: payload
    })
      .then((data) => {
        this.refreshActive(data)
        const reward = Number((data && data.pickup_reward_points) || 0)
        wx.showToast({ title: reward > 0 ? '取件成功，积分 +' + reward : '取件成功', icon: 'success' })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '取件失败', icon: 'none' })
      })
  },

  submitUnlock(payload) {
    if (this.data.unlocking) return Promise.resolve()
    this.setData({ unlocking: true })
    return this.sendUnlock(payload).then(() => this.setData({ unlocking: false }))
  },

  copyText(event) {
    const value = String(event.currentTarget.dataset.value || '').trim()
    if (!value) return
    wx.setClipboardData({
      data: value,
      success: () => wx.showToast({ title: '已复制', icon: 'none' })
    })
  },

  openFile() {
    const active = this.data.active
    const url = String((active && active.file_url) || '').trim()
    if (!url || this.data.downloading) return
    const fileName = String(active.file_name || '')
    const ext = fileName.indexOf('.') >= 0 ? fileName.split('.').pop().toLowerCase() : ''
    if (SUPPORTED_OPEN_EXTS.indexOf(ext) < 0) {
      this.copyText({ currentTarget: { dataset: { value: url } } })
      return
    }
    this.setData({ downloading: true })
    wx.showLoading({ title: '下载中' })
    wx.downloadFile({
      url,
      success: (res) => {
        wx.hideLoading()
        if (res.statusCode !== 200 || !res.tempFilePath) {
          wx.showToast({ title: '下载失败', icon: 'none' })
          return
        }
        wx.openDocument({
          filePath: res.tempFilePath,
          fileType: ext,
          showMenu: true,
          fail: () => wx.showToast({ title: '打开失败，请复制链接', icon: 'none' })
        })
      },
      fail: () => {
        wx.hideLoading()
        wx.showToast({ title: '下载失败，请复制链接', icon: 'none' })
      },
      complete: () => this.setData({ downloading: false })
    })
  }
})
