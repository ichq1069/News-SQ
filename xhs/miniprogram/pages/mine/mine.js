const { request, subscribe, resetSubscribe, updateProfile, uploadProfileAvatar } = require('../../utils/api')
const { appId, version } = require('../../config')
const theme = require('../../utils/theme')
const prefetch = require('../../utils/prefetch')
const {
  decorateAlbums,
  attachBlockAlbums,
  normalizeComponents,
  resolveTheme,
  updateActiveTab,
  fetchPageVersion,
  trackDiyEvent
} = require('../../utils/diy-page')
const {
  readHistory,
  clearHistory,
  readFavorites
} = require('../../utils/library')

function selectNotifyTemplate(result) {
  const templates = (result && result.notification_templates) || {}
  const order = [templates.album, templates.access, templates.review]
  for (let index = 0; index < order.length; index += 1) {
    if (order[index]) return order[index]
  }
  return (result && result.review_template_id) || ''
}

function notifyLabelFor(result) {
  const templates = (result && result.notification_templates) || {}
  if (templates.album) return '相册更新提醒'
  if (templates.access) return '相册访问提醒'
  if (templates.review) return '审核结果通知'
  return '订阅通知'
}

function formatPointTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function decoratePointLogs(logs) {
  if (!Array.isArray(logs)) return []
  return logs.map((item) =>
    Object.assign({}, item, {
      display_delta: `${Number(item.delta) > 0 ? '+' : ''}${Number(item.delta) || 0}`,
      display_time: formatPointTime(item.created_at)
    })
  )
}

function withIndex(items) {
  if (!Array.isArray(items)) return []
  return items.map((item, index) =>
    Object.assign({}, item, {
      no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
    })
  )
}

Page({
  data: {
    loading: true,
    error: '',
    unionidBound: false,
    birthDays: 0,
    createdAt: '',
    groups: [],
    groupLabel: '',
    officialBound: false,
    officialAccounts: [],
    officialAccountsLabel: '',
    bindOpen: false,
    bindLoading: false,
    bindQr: '',
    bindServiceName: '',
    bindHint: '',
    albums: [],
    unlockedCount: 0,
    searchableCount: 0,
    favorites: [],
    history: [],
    templates: [],
    notifyLabel: '订阅通知',
    notifyEnabled: false,
    notifyBusy: false,
    nickname: '',
    avatarUrl: '',
    avatarText: '微',
    profileSaving: false,
    profileEditing: false,
    draftNickname: '',
    draftAvatarUrl: '',
    draftAvatarPath: '',
    points: 0,
    pointStreak: 0,
    pointTotal: 0,
    pointLogs: [],
    todayChecked: false,
    checkinBusy: false,
    profileUid: '',
    themeMode: 'auto',
    themeLabel: '跟随系统',
    themeClass: 'theme-light',
    consentQuota: 0,
    consentCount: 0,
    resetBusy: false,
    searchKeyword: '',
    diyComponents: [],
    diyPageVersion: 0,
    sections: {},
    isReviewer: false,
    brokenTotal: 0,
    brokenItems: [],
    appVersion: version || ''
  },

  onLoad() {
    this.applyTheme()
    this.applyMineCache()
    this.applyDiyCache()
  },

  onShow() {
    this.applyTheme()
    this.syncTabBar()
    this.applyMineCache()
    this.applyDiyCache()
    const hasContent =
      (this.data.albums && this.data.albums.length) ||
      (this.data.pointLogs && this.data.pointLogs.length) ||
      (this.data.diyComponents && this.data.diyComponents.length)
    this.checkDiyVersion()
    if (hasContent && this._lastLoadAt && Date.now() - this._lastLoadAt < 15000) return
    this.load({ silent: !!hasContent })
  },

  onUnload() {},

  startDiyVersionPolling() {},

  stopDiyVersionPolling() {},

  onHide() {
    this.stopDiyVersionPolling()
  },

  onUnload() {
    this.stopDiyVersionPolling()
  },

  startDiyVersionPolling() {
    if (this._diyVersionTimer) return
    this._diyVersionTimer = setInterval(() => this.checkDiyVersion(), 20000)
  },

  stopDiyVersionPolling() {
    if (!this._diyVersionTimer) return
    clearInterval(this._diyVersionTimer)
    this._diyVersionTimer = null
  },

  checkDiyVersion() {
    if (this._diyVersionChecking) return
    if (this._lastDiyVersionCheckAt && Date.now() - this._lastDiyVersionCheckAt < 5000) return
    this._diyVersionChecking = true
    this._lastDiyVersionCheckAt = Date.now()
    fetchPageVersion('mine')
      .then((result) => {
        const remoteVersion = Number((result && result.version) || 0)
        const renderedVersion = Number(this.data.diyPageVersion || 0)
        if (remoteVersion === renderedVersion) return
        trackDiyEvent('mine', 'version_check', '')
        return this.loadDiy()
      })
      .catch(() => {})
      .then(() => {
        this._diyVersionChecking = false
      })
  },

  applyMineCache() {
    let cached = null
    try {
      cached = wx.getStorageSync('mine_snapshot_v1')
    } catch (error) {
      cached = null
    }
    if (!cached) return
    const patch = { loading: false }
    if (cached.profile && !this.data.nickname) {
      this.applyProfile(cached.profile)
    }
    if (Array.isArray(cached.albums)) {
      patch.albums = cached.albums
      patch.unlockedCount = cached.unlockedCount || 0
      patch.searchableCount = cached.searchableCount || 0
    }
    if (cached.points !== undefined) {
      patch.points = cached.points
      patch.pointStreak = cached.pointStreak || 0
      patch.pointTotal = cached.pointTotal || 0
      patch.todayChecked = Boolean(cached.todayChecked)
      patch.pointLogs = cached.pointLogs || []
    }
    if (cached.unionidBound !== undefined) patch.unionidBound = Boolean(cached.unionidBound)
    this.setData(patch)
  },

  saveMineCache() {
    try {
      wx.setStorageSync('mine_snapshot_v1', {
        profile: {
          nickname: this.data.nickname,
          avatar_url: this.data.avatarUrl,
          uid: this.data.profileUid
        },
        albums: this.data.albums || [],
        unlockedCount: this.data.unlockedCount || 0,
        searchableCount: this.data.searchableCount || 0,
        unionidBound: Boolean(this.data.unionidBound),
        points: this.data.points || 0,
        pointStreak: this.data.pointStreak || 0,
        pointTotal: this.data.pointTotal || 0,
        todayChecked: Boolean(this.data.todayChecked),
        pointLogs: this.data.pointLogs || [],
        ts: Date.now()
      })
    } catch (error) {
      // 缓存失败不影响页面
    }
  },

  applyTheme() {
    const mode = theme.readMode()
    const resolved = theme.apply(mode)
    this.setData({
      themeMode: mode,
      themeLabel: theme.label(mode),
      themeClass: resolved === 'dark' ? 'theme-dark' : 'theme-light'
    })
  },

  cycleTheme() {
    const next = theme.nextMode(this.data.themeMode)
    const resolved = theme.setMode(next)
    this.setData({
      themeMode: next,
      themeLabel: theme.label(next),
      themeClass: resolved === 'dark' ? 'theme-dark' : 'theme-light'
    })
    wx.showToast({ title: theme.label(next), icon: 'none' })
  },

  applyConsents(consents) {
    const list = Array.isArray(consents) ? consents : []
    const accepted = list.filter((item) => item && item.status === 'accept')
    const quota = accepted.reduce((sum, item) => sum + Number(item.quota || 0), 0)
    this.setData({ consentQuota: quota, consentCount: accepted.length })
  },

  syncTabBar() {
    if (typeof this.getTabBar !== 'function') return
    const tabBar = this.getTabBar()
    if (!tabBar) return
    const list = tabBar.data.list || []
    let index = -1
    for (let i = 0; i < list.length; i += 1) {
      if (list[i].type === 'mine' || String(list[i].page_path || '').indexOf('pages/mine') === 0) {
        index = i
        break
      }
    }
    if (index < 0) index = 1
    tabBar.setData({ selected: index })
  },

  onPullDownRefresh() {
    this.load().then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  refreshLocal() {
    this.setData({
      favorites: withIndex(readFavorites()),
      history: withIndex(readHistory())
    })
  },

  applyProfile(profile) {
    if (!profile) return
    const nickname = profile.nickname || ''
    const avatarUrl = profile.avatar_url || ''
    getApp().globalData.profile = { nickname, avatar_url: avatarUrl, uid: profile.uid || '' }
    const groups = Array.isArray(profile.groups) ? profile.groups : []
    this.setData({
      nickname,
      avatarUrl,
      avatarText: nickname ? nickname.slice(0, 1) : '微',
      profileUid: profile.uid || this.data.profileUid,
      birthDays: Number(profile.birth_days || 0),
      createdAt: profile.created_at || '',
      groups,
      groupLabel: groups.map((item) => item.name).join(' · ')
    })
  },

  showBirthInfo() {
    const created = this.data.createdAt || '未知'
    const days = this.data.birthDays ? `陪伴 ${this.data.birthDays} 天` : ''
    wx.showModal({
      title: '注册时间',
      content: `${created}${days ? '\n' + days : ''}`,
      showCancel: false,
      confirmText: '知道了'
    })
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
        this.setData({
          bindLoading: false,
          officialBound: bound,
          officialAccounts: accounts,
          officialAccountsLabel: accounts.map((item) => item.name).join(' · ') || (bound ? '已关联公众号' : ''),
          bindQr: data.qr_url || '',
          bindServiceName: (data.service && data.service.name) || '服务号',
          bindHint: bound ? '已关联，无需来回切换' : '扫码关注后自动关联，无需来回切换',
          unionidBound: bound || this.data.unionidBound
        })
      })
      .catch((error) => {
        this.setData({ bindLoading: false, bindHint: error.message || '加载失败' })
      })
  },

  noop() {},

  // 进入编辑态：先复制一份草稿，取消时不改动已保存资料
  startEditProfile() {
    this.setData({
      profileEditing: true,
      draftNickname: this.data.nickname,
      draftAvatarUrl: this.data.avatarUrl,
      draftAvatarPath: ''
    })
  },

  cancelEditProfile() {
    if (this.data.profileSaving) return
    this.setData({
      profileEditing: false,
      draftNickname: '',
      draftAvatarUrl: '',
      draftAvatarPath: ''
    })
  },

  onChooseAvatar(event) {
    const filePath = event.detail && event.detail.avatarUrl
    if (!filePath) return
    this.setData({ draftAvatarPath: filePath, draftAvatarUrl: filePath })
  },

  onNicknameInput(event) {
    const nickname = (event.detail && event.detail.value) || ''
    this.setData({ draftNickname: nickname })
  },

  // 统一在保存时提交：先传头像，再更新昵称
  saveProfileEdit() {
    if (this.data.profileSaving) return
    const nickname = (this.data.draftNickname || '').trim()
    if (!nickname) {
      wx.showToast({ title: '请填写昵称', icon: 'none' })
      return
    }
    const avatarPath = this.data.draftAvatarPath
    this.setData({ profileSaving: true })
    const upload = avatarPath ? uploadProfileAvatar(avatarPath) : Promise.resolve(null)
    upload
      .then((data) => {
        const avatarUrl = (data && data.avatar_url) || this.data.avatarUrl
        const current = (getApp().globalData.profile || {}).nickname || ''
        if (nickname === current && !avatarPath) {
          this.applyProfile({ nickname, avatar_url: avatarUrl })
          return null
        }
        return updateProfile(nickname).then((profile) => {
          this.applyProfile(Object.assign({}, profile, { nickname, avatar_url: avatarUrl }))
        })
      })
      .then(() => {
        this.setData({
          profileEditing: false,
          draftNickname: '',
          draftAvatarUrl: '',
          draftAvatarPath: ''
        })
        wx.showToast({ title: '资料已保存', icon: 'none' })
      })
      .catch((error) => {
        wx.showToast({ title: error.message || '保存失败', icon: 'none' })
      })
      .then(() => this.setData({ profileSaving: false }))
  },

  applyDiyCache() {
    try {
      const cached = wx.getStorageSync('diy_page_v1_mine')
      if (!cached || !cached.config) return
      const diyTheme = resolveTheme(cached.config.theme)
      const components = normalizeComponents(cached.config.components || [], diyTheme, 0)
      const albums = decorateAlbums(this.data.albums || [])
      const sections = Object.assign({}, cached.config.sections || {})
      if (cached.isReview) {
        sections.points = false
        sections.functions = false
      }
      const patch = { sections, diyPageVersion: Number(cached.version || 0) }
      if (components.length && !(this.data.diyComponents && this.data.diyComponents.length)) {
        patch.diyComponents = attachBlockAlbums(components, albums)
      } else if (components.length) {
        patch.diyComponents = attachBlockAlbums(this.data.diyComponents, albums)
      }
      this.setData(patch)
    } catch (error) {
      // 缓存异常时回退到网络加载
    }
  },

  loadDiy() {
    if (this._diyLoading) return Promise.resolve()
    this._diyLoading = true
    return getApp()
      .whenReady()
      .then(() =>
        request('/page', {
          data: { page_key: 'mine', app_id: appId, client_version: version }
        })
      )
      .then((page) => {
        const config = (page && page.config) || {}
        const remoteVersion = Number((page && page.version) || 0)
        const renderedVersion = Number(this.data.diyPageVersion || 0)
        const albums = decorateAlbums(this.data.albums || [])
        const sections = Object.assign({}, config.sections || {})
        if (page && page.is_review) {
          sections.points = false
          sections.functions = false
        }
        const hasContent = !!(this.data.diyComponents && this.data.diyComponents.length)
        const versionChanged = hasContent && remoteVersion !== renderedVersion
        if (!hasContent || versionChanged) {
          const diyTheme = resolveTheme(config.theme)
          const components = normalizeComponents(config.components || [], diyTheme, 0)
          this.setData({
            diyComponents: components.length ? attachBlockAlbums(components, albums) : [],
            diyPageVersion: remoteVersion,
            sections
          })
          if (components.length) prefetch.prefetchAccesses(this.data.albums || [])
        } else {
          this.setData({
            diyComponents: attachBlockAlbums(this.data.diyComponents, albums),
            diyPageVersion: remoteVersion,
            sections
          })
        }
        try {
          wx.setStorageSync('diy_page_v1_mine', {
            config,
            version: remoteVersion,
            isReview: !!(page && page.is_review),
            ts: Date.now()
          })
        } catch (error) {
          // 缓存失败不影响页面
        }
        if (versionChanged) this.showDiyUpdateNotice()
      })
      .catch(() => {
        if (!this.data.diyComponents || !this.data.diyComponents.length) {
          this.setData({ diyComponents: [] })
        }
      })
      .then(() => {
        this._diyLoading = false
      })
  },

  showDiyUpdateNotice() {
    wx.showModal({
      title: '我的页面已更新',
      content: '已同步最新装修内容。若显示异常，可点击「立即刷新」重新加载。',
      confirmText: '立即刷新',
      cancelText: '知道了',
      success: (res) => {
        if (res.confirm) this.loadDiy()
      }
    })
  },

  switchDiyTab(event) {
    const dataset = event.currentTarget.dataset || {}
    const blockId = String(dataset.id || '')
    const tabIndex = Number(dataset.index || 0)
    if (!blockId) return
    this.setData({ diyComponents: updateActiveTab(this.data.diyComponents, blockId, tabIndex) })
  },

  handleLink(event) {
    const link = String(event.currentTarget.dataset.link || '').trim()
    if (!link) return
    if (link.indexOf('album:') === 0) {
      const bindingId = Number(link.slice(6))
      if (!bindingId) return
      const album = this.findAlbum(bindingId)
      if (album && !album.unlocked) {
        wx.navigateTo({
          url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${encodeURIComponent(album.album_name || '')}`
        })
        return
      }
      this.enterAlbum(bindingId)
      return
    }
    if (link.indexOf('note:') === 0) {
      const noteId = Number(link.slice(5))
      if (noteId) wx.navigateTo({ url: `/pages/note/note?id=${noteId}` })
      return
    }
    if (link.indexOf('/pages/') === 0 || link.indexOf('pages/') === 0) {
      wx.navigateTo({ url: link.charAt(0) === '/' ? link : `/${link}` })
      return
    }
    wx.setClipboardData({
      data: link,
      success: () => wx.showToast({ title: '链接已复制', icon: 'none' })
    })
  },

  handleTap(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    if (item.unlocked) {
      this.enterAlbum(item.id)
      return
    }
    wx.navigateTo({
      url: `/pages/unlock/unlock?bindingId=${item.id}&name=${encodeURIComponent(item.album_name || '')}`
    })
  },

  enterAlbum(bindingId) {
    prefetch.prefetchAccess(bindingId).catch(() => null)
    prefetch.prefetchAlbumFirstPage(bindingId, getApp().globalData.entryScene).catch(() => null)
    wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}` })
  },

  handleService(event) {
    const key = event.currentTarget.dataset.key
    if (key === 'search') {
      wx.navigateTo({ url: '/pages/search/search' })
    } else if (key === 'privacy') {
      this.openPrivacy()
    } else if (key === 'about') {
      wx.navigateTo({ url: '/pages/about/about' })
    } else if (key === 'redeem') {
      wx.navigateTo({ url: '/pages/redeem/redeem' })
    }
  },

  onSearchInput(event) {
    this.setData({ searchKeyword: (event.detail && event.detail.value) || '' })
  },

  submitSearch() {
    const keyword = String(this.data.searchKeyword || '').trim()
    wx.navigateTo({ url: `/pages/search/search${keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''}` })
  },

  openProfile() {
    wx.pageScrollTo({ scrollTop: 0, duration: 200 })
  },

  load(options) {
    const opts = options || {}
    if (opts.silent) {
      this.setData({ error: '' })
    } else {
      this.setData({ loading: true, error: '' })
    }
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const notifyTemplate = selectNotifyTemplate(loginResult)
        this.applyProfile(loginResult.profile)
        this.setData({
          templates: notifyTemplate ? [notifyTemplate] : [],
          notifyLabel: notifyLabelFor(loginResult),
          unionidBound: Boolean(loginResult.unionid_bound),
          officialBound: Boolean(loginResult.unionid_bound)
        })
        this.applyConsents(loginResult.subscribe_consents)
        return request('/status')
      })
      .then((data) => {
        const albums = data.albums || []
        const notifyTemplate = selectNotifyTemplate(data)
        if (data.profile) this.applyProfile(data.profile)
        this.setData({
          albums,
          unlockedCount: albums.filter((item) => item.unlocked).length,
          searchableCount: albums.filter((item) => item.searchable !== false).length,
          unionidBound: Boolean(data.unionid_bound),
          officialBound: Boolean(data.unionid_bound) || this.data.officialBound,
          isReviewer: Boolean(data.is_reviewer),
          templates: notifyTemplate ? [notifyTemplate] : [],
          notifyLabel: notifyLabelFor(data),
          loading: false
        })
        this.loadDiy()
        this.loadBroken(Boolean(data.is_reviewer))
        return request('/points').catch(() => null)
      })
      .then((points) => {
        if (!points) return
        this.setData({
          points: points.balance || 0,
          pointStreak: points.streak || 0,
          pointTotal: points.total_earned || 0,
          todayChecked: Boolean(points.today_checked),
          pointLogs: decoratePointLogs(points.logs)
        })
        this.saveMineCache()
      })
      .catch((error) => {
        const hasCache = Boolean(
          (this.data.albums && this.data.albums.length) ||
            this.data.nickname ||
            this.data.profileUid
        )
        if (hasCache) {
          this.setData({ loading: false, error: '' })
          wx.showToast({ title: error.message || '网络波动，已显示缓存', icon: 'none' })
          return
        }
        this.setData({
          loading: false,
          error: error.message || '加载失败'
        })
      })
      .then(() => {
        this._lastLoadAt = Date.now()
        this.saveMineCache()
      })
  },

  resetNotify() {
    if (this.data.resetBusy) return
    this.setData({ resetBusy: true })
    resetSubscribe()
      .then((data) => {
        this.applyConsents(data.items)
        this.setData({ notifyEnabled: false })
        wx.showToast({ title: '已重置授权次数', icon: 'none' })
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '重置失败', icon: 'none' })
      })
      .then(() => this.setData({ resetBusy: false }))
  },

  doCheckin() {
    if (this.data.todayChecked || this.data.checkinBusy) return
    this.setData({ checkinBusy: true })
    request('/points/checkin', { method: 'POST' })
      .then((points) => {
        this.setData({
          points: points.balance || 0,
          pointStreak: points.streak || 0,
          pointTotal: points.total_earned || 0,
          todayChecked: Boolean(points.today_checked),
          pointLogs: decoratePointLogs(points.logs),
          checkinBusy: false
        })
        this.saveMineCache()
        wx.showToast({ title: '签到成功 +' + (points.checkin_points || 1), icon: 'none' })
      })
      .catch((error) => {
        this.setData({ checkinBusy: false })
        wx.showToast({ title: (error && error.message) || '签到失败', icon: 'none' })
      })
  },

  goAlbums() {
    wx.navigateTo({ url: '/pages/albums/albums' })
  },

  goFavorites() {
    wx.navigateTo({ url: '/pages/favorites/favorites' })
  },

  goPointLogs() {
    wx.navigateTo({ url: '/pages/point-logs/point-logs' })
  },

  goPointShop() {
    wx.navigateTo({ url: '/pages/point-shop/point-shop' })
  },

  goTasks() {
    wx.navigateTo({ url: '/pages/tasks/tasks' })
  },

  goSettings() {
    wx.navigateTo({ url: '/pages/settings/settings' })
  },

  goRedeem() {
    wx.navigateTo({ url: '/pages/redeem/redeem' })
  },

  handleImageTap(event) {
    const link = String(event.currentTarget.dataset.link || '').trim()
    const url = String(event.currentTarget.dataset.url || '').trim()
    if (link) {
      this.handleLink(event)
      return
    }
    if (!url) return
    wx.previewImage({ current: url, urls: [url] })
  },

  enableNotify() {
    this.requestNotify(this.data.templates)
  },

  enableNotifyBlock(event) {
    const raw = String((event.currentTarget.dataset || {}).templates || '')
    const ids = raw.split(',').filter(Boolean)
    this.requestNotify(ids.length ? ids : this.data.templates)
  },

  requestNotify(ids) {
    if (!ids || !ids.length) {
      wx.showToast({ title: '后台未配置通知模板', icon: 'none' })
      return
    }
    if (this.data.notifyBusy) return
    this.setData({ notifyBusy: true })
    wx.requestSubscribeMessage({
      tmplIds: ids,
      success: (res) => {
        const items = ids
          .map((id) => ({ template_id: id, status: res[id] }))
          .filter((item) => ['accept', 'reject', 'ban'].includes(item.status))
        const saving = items.length
          ? subscribe(items, 'pages/mine/mine')
          : Promise.resolve()
        saving
          .then((data) => {
            const accepted = ids.some((id) => res[id] === 'accept')
            if (data && data.items) this.applyConsents(data.items)
            this.setData({ notifyEnabled: accepted })
            wx.showToast({ title: accepted ? '已增加一次通知授权' : '未开启通知', icon: 'none' })
          })
          .catch((error) => {
            wx.showToast({ title: error.message || '设置失败', icon: 'none' })
          })
          .then(() => this.setData({ notifyBusy: false }))
      },
      fail: (error) => {
        this.setData({ notifyBusy: false })
        const msg = error.errMsg || ''
        if (msg.includes('main switch') || msg.includes('switch off') || msg.includes('全局开关')) {
          resetSubscribe()
            .then((data) => {
              this.applyConsents(data && data.items)
              this.setData({ consentQuota: 0, consentCount: 0, notifyEnabled: false })
            })
            .catch(() => {})
          wx.showToast({ title: '通知总开关未开启，请在微信设置中开启', icon: 'none' })
          return
        }
        wx.showToast({ title: msg || '开启失败', icon: 'none' })
      }
    })
  },

  findAlbum(bindingId) {
    return this.data.albums.find((item) => Number(item.id) === Number(bindingId))
  },

  openEntry(event) {
    const item = event.currentTarget.dataset.item || {}
    const bindingId = Number(item.bindingId || item.id || 0)
    if (!bindingId) return
    const album = this.findAlbum(bindingId)
    if (!album) {
      wx.showToast({ title: '相册已不可访问', icon: 'none' })
      return
    }
    const name = encodeURIComponent(album.album_name || item.albumName || '')
    if (album.unlocked) {
      const scene = (getApp().globalData && getApp().globalData.entryScene) || ''
      prefetch.prefetchAccess(bindingId).catch(() => null)
      prefetch.prefetchAlbumFirstPage(bindingId, scene).catch(() => null)
      wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}&name=${name}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${bindingId}&name=${name}` })
  },

  clearHistory() {
    clearHistory()
    this.setData({ history: [] })
    wx.showToast({ title: '已清空访问记录', icon: 'none' })
  },

  openPrivacy() {
    if (!wx.openPrivacyContract) {
      wx.showToast({ title: '当前微信版本不支持', icon: 'none' })
      return
    }
    wx.openPrivacyContract({
      fail: () => wx.showToast({ title: '隐私协议打开失败', icon: 'none' })
    })
  },

  goUpload() {
    wx.navigateTo({ url: '/pages/upload/upload' })
  },

  goReview() {
    wx.navigateTo({ url: '/pages/review/review' })
  },

  // 管理员通知中心：汇总各相册失效图片，点进去可直接重新拉取或删除
  loadBroken(isReviewer) {
    if (!isReviewer) {
      this.setData({ brokenTotal: 0, brokenItems: [] })
      return
    }
    request('/admin/broken-images')
      .then((data) => {
        this.setData({
          brokenTotal: Number((data && data.total) || 0),
          brokenItems: (data && data.items) || []
        })
      })
      .catch(() => {})
  },

  goBroken(event) {
    const bindingId = Number(event.currentTarget.dataset.binding || 0)
    if (!bindingId) return
    const name = encodeURIComponent(event.currentTarget.dataset.name || '')
    wx.navigateTo({ url: `/pages/album/album?bindingId=${bindingId}&name=${name}&broken=1` })
  },

  goParse() {
    wx.navigateTo({ url: '/pages/album-parse/album-parse' })
  },

  goAlbumAdmin() {
    wx.navigateTo({ url: '/pages/album-admin/album-admin' })
  },

  goAdmin() {
    wx.navigateTo({ url: '/pages/admin/admin' })
  },

  goSearch() {
    wx.navigateTo({ url: '/pages/search/search' })
  },

  goMockup() {
    wx.navigateTo({ url: '/subpackages/mockup/mockup' })
  },

  goAbout() {
    wx.navigateTo({ url: '/pages/about/about' })
  },

  copyHomePath() {
    wx.setClipboardData({
      data: '/pages/index/index',
      success: () => wx.showToast({ title: '路径已复制', icon: 'none' })
    })
  },

  onShareAppMessage() {
    const uid = this.data.profileUid || ''
    const query = uid ? `?inviter=${encodeURIComponent(uid)}` : ''
    return { title: '我的相册', path: `/pages/index/index${query}` }
  },

  onShareTimeline() {
    const uid = this.data.profileUid || ''
    return { title: '我的相册', query: uid ? `inviter=${encodeURIComponent(uid)}` : '' }
  }
})
