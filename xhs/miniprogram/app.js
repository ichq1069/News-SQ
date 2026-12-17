const { ensureAuthLogin, claimInvite, request, reportTask, confirmAppLogin, createAppLoginQrcode } = require('./utils/api')
const prefetch = require('./utils/prefetch')
const feedback = require('./utils/feedback')
const theme = require('./utils/theme')
const secureCapture = require('./utils/secure-capture')
const pageDebug = require('./utils/page-debug')
const { appId, version } = require('./config')

function isAloginScene(scene) {
  return String(scene || '').trim().toLowerCase().indexOf('alogin:') === 0
}

App({
  globalData: {
    loginResult: null,
    loginError: '',
    profile: { nickname: '', avatar_url: '' },
    entryScene: '',
    launchScene: '',
    pendingAloginScene: '',
    tabBarTabs: null,
    appVersion: version || '',
    launchDebug: null
  },
  onLaunch(options) {
    feedback.init()
    this.setupUpdateManager()
    secureCapture.enable()
    this.globalData.launchDebug = pageDebug.snapshotLaunch(options)
    this.globalData.appVersion = version || ''
    const query = (options && options.query) || {}
    // 小程序码进入时 query.scene 是 URL 编码的（如 alogin%3Axxx），需先解码才能识别 alogin 场景
    let scene = String(query.scene || (options && options.scene) || '')
    try {
      scene = decodeURIComponent(scene)
    } catch (e) { /* noop */ }
    this.globalData.launchScene = String((options && options.scene) || '')
    const alogin = isAloginScene(scene)
    this.globalData.entryScene =
      alogin || /^\d+\.[A-Za-z0-9_-]{16,}$/.test(scene) ? '' : scene
    if (alogin) this.globalData.pendingAloginScene = scene
    if (scene) this.redirectPathMapScene(scene)
    const inviter = String(query.inviter || '').trim()
    if (inviter) wx.setStorageSync('pending_inviter', inviter)
    theme.apply(theme.readMode())
    this.setupDataPrefetch()
    this.ready = ensureAuthLogin()
      .then((result) => {
        this.globalData.loginResult = result
        if (result && result.profile) this.globalData.profile = result.profile
        this.claimPendingInvite()
        prefetch.prefetchAlbums()
        this.fetchTabBarConfig()
        this.fetchReviewPopup()
        this.setBackgroundFetchToken()
        this.reportEntryScene()
        this.confirmPendingAlogin()
        secureCapture.refresh()
        feedback.flushMaintenanceHits(true)
        return result
      })
      .catch((error) => {
        this.globalData.loginError = error.message || '登录失败'
        feedback.report('login_error', this.globalData.loginError, feedback.errorDetail(error))
        this.reportEntryScene()
        this.confirmPendingAlogin()
        return null
      })
  },

  onShow() {
    secureCapture.refresh()
    feedback.flushMaintenanceHits(true)
  },

  confirmPendingAlogin() {
    const scene = String(this.globalData.pendingAloginScene || '').trim()
    if (!isAloginScene(scene)) return
    this.confirmAloginScene(scene)
  },

  confirmAloginScene(scene) {
    const value = String(scene || '').trim()
    if (!isAloginScene(value) || this._aloginConfirming) return
    this._aloginConfirming = true
    wx.showModal({
      title: '确认登录',
      content: '检测到社群相册 App 的登录请求，是否确认登录？',
      confirmText: '确认登录',
      success: (res) => {
        if (!res.confirm) {
          this._aloginConfirming = false
          this.globalData.pendingAloginScene = ''
          return
        }
        confirmAppLogin(value)
          .then(() => {
            this.globalData.pendingAloginScene = ''
            this._aloginConfirming = false
            wx.showToast({ title: '已确认，可在 App 继续登录', icon: 'none' })
          })
          .catch((error) => {
            this._aloginConfirming = false
            wx.showModal({
              title: '确认失败',
              content: (error && error.message) || '请稍后重试',
              showCancel: false
            })
          })
      },
      fail: () => {
        this._aloginConfirming = false
      }
    })
  },

  // 方向 B：小程序出已确认登录码，供 App 粘贴/扫码 complete
  createAppLoginCode() {
    return createAppLoginQrcode()
  },

  reportEntryScene() {
    const scene = String(this.globalData.entryScene || '').trim()
    if (!scene || this._sceneReported) return
    this._sceneReported = true
    request('/scene-scan', { method: 'POST', data: { scene }, auth: true })
      .then((data) => {
        try {
          console.log('[scene-scan]', scene, data)
        } catch (e) { /* noop */ }
        this.redirectPathMapScene(scene)
      })
      .catch(() => {
        this.redirectPathMapScene(scene)
      })
  },

  redirectPathMapScene(scene) {
    const value = String(scene || '').trim()
    if (!value || this._pathMapRedirected) return
    const normalized = value.toLowerCase().indexOf('qrscene_') === 0 ? value.slice(8) : value
    if (!/^pm[0-9a-f]{6,24}$/i.test(normalized)) return
    this._pathMapRedirected = true
    request('/path-map', { data: { scene: normalized }, auth: false })
      .then((data) => {
        if (!data || !data.ok || !data.path) return
        this.navigateToMappedPath(data.path)
      })
      .catch(() => null)
  },

  navigateToMappedPath(path) {
    const raw = String(path || '').trim()
    if (!raw) return
    const withSlash = raw.charAt(0) === '/' ? raw : `/${raw}`
    const qIndex = withSlash.indexOf('?')
    const pathOnly = qIndex >= 0 ? withSlash.slice(0, qIndex) : withSlash
    const queryStr = qIndex >= 0 ? withSlash.slice(qIndex + 1) : ''
    const query = {}
    if (queryStr) {
      queryStr.split('&').forEach((pair) => {
        if (!pair) return
        const eq = pair.indexOf('=')
        const key = eq >= 0 ? pair.slice(0, eq) : pair
        const value = eq >= 0 ? pair.slice(eq + 1) : ''
        try {
          query[decodeURIComponent(key)] = decodeURIComponent(value)
        } catch (e) {
          query[key] = value
        }
      })
    }
    const tabPaths = [
      '/pages/index/index',
      '/pages/tab-slot/tab-slot',
      '/pages/tab-slot/tab-slot2',
      '/pages/tab-slot/tab-slot3',
      '/pages/mine/mine'
    ]
    try {
      if (tabPaths.indexOf(pathOnly) >= 0) {
        wx.switchTab({ url: pathOnly })
        return
      }
      const current = getCurrentPages()
      const top = current && current.length ? current[current.length - 1] : null
      if (top && top.route === pathOnly.replace(/^\//, '')) {
        wx.redirectTo({ url: withSlash })
        return
      }
      wx.redirectTo({ url: withSlash })
    } catch (error) {
      try {
        wx.navigateTo({ url: withSlash })
      } catch (e) { /* noop */ }
    }
  },

  fetchReviewPopup() {
    if (this._reviewPopupShown) return
    this._reviewPopupShown = true
    request('/page', {
      data: { page_key: 'home', app_id: appId, client_version: version }
    })
      .then((data) => {
        const popup = data && data.review_popup
        if (!popup || !popup.title) return
        wx.showModal({
          title: popup.title,
          content: popup.content || '',
          showCancel: false,
          confirmText: '我知道了'
        })
      })
      .catch(() => {})
  },

  setupDataPrefetch() {
    if (!wx.getBackgroundFetchData) return
    wx.getBackgroundFetchData({
      fetchType: 'pre',
      success: (res) => {
        if (!res || !res.fetchedData) return
        try {
          const data = JSON.parse(res.fetchedData)
          if (data && Array.isArray(data.albums)) {
            prefetch.cacheAlbums(data)
          }
        } catch (e) { /* noop */ }
      },
      fail: () => {}
    })
  },

  setBackgroundFetchToken() {
    if (!wx.setBackgroundFetchToken) return
    const token = wx.getStorageSync('mini_token')
    if (!token) return
    wx.setBackgroundFetchToken({ token })
  },
  fetchTabBarConfig() {
    const cached = wx.getStorageSync('tabbar_config_v1')
    if (cached && cached.tabs && cached.tabs.length >= 2) {
      this.globalData.tabBarTabs = cached.tabs
      if (typeof wx !== 'undefined' && wx.nextTick) {
        wx.nextTick(() => this.notifyTabBarChanged())
      }
    }
    request('/tabbar', { data: { app_id: appId, client_version: version } })
      .then((data) => {
        const tabs = (data && data.tabs) || []
        if (tabs.length >= 2) {
          this.globalData.tabBarTabs = tabs
          try {
            wx.setStorageSync('tabbar_config_v1', { tabs: tabs, ts: Date.now() })
          } catch (error) {
            // 缓存失败不影响
          }
          this.notifyTabBarChanged()
        }
      })
      .catch(() => {})
  },
  notifyTabBarChanged() {
    const pages = getCurrentPages()
    for (let i = 0; i < pages.length; i += 1) {
      const page = pages[i]
      if (typeof page.getTabBar === 'function') {
        const tabBar = page.getTabBar()
        if (tabBar && typeof tabBar.syncTabs === 'function') tabBar.syncTabs()
      }
    }
  },
  setupUpdateManager() {
    if (!wx.getUpdateManager) return
    const manager = wx.getUpdateManager()
    this._updateManager = manager
    manager.onCheckForUpdate((res) => {
      this.globalData.updateAvailable = !!(res && res.hasUpdate)
    })
    manager.onUpdateReady(() => {
      // 有新版本下载完成后立即强制重启应用，避免用户继续停留在旧版本。
      wx.showToast({ title: '正在更新到最新版本', icon: 'none', duration: 1200 })
      manager.applyUpdate()
    })
    manager.onUpdateFailed(() => {
      wx.showModal({
        title: '更新失败',
        content: '新版本下载失败，请删除当前小程序后重新打开。',
        showCancel: false
      })
    })
  },

  claimPendingInvite() {
    const inviter = String(wx.getStorageSync('pending_inviter') || '').trim()
    if (!inviter) return
    wx.removeStorageSync('pending_inviter')
    claimInvite(inviter)
      .then((data) => {
        if (data && data.awarded) {
          wx.showToast({ title: '邀请已登记', icon: 'none' })
        }
      })
      .catch(() => wx.setStorageSync('pending_inviter', inviter))
  },

  onError(error) {
    // 兜底记录未捕获异常，避免基础库错误上报桥缺失时抛
    // "__debuggerMessager__?.sendCustomMessage is not a function"
    try {
      console.error('[app:error]', error)
    } catch (err) {
      // ignore
    }
    feedback.report(
      'js_error',
      (error && (error.message || error.errMsg)) || String(error || '未知异常'),
      feedback.errorDetail(error)
    )
  },
  onUnhandledRejection(res) {
    const reason = res && res.reason
    const message = (reason && (reason.message || reason.errMsg)) || String(reason || '未处理的 Promise 异常')
    feedback.report('unhandled_rejection', message, feedback.errorDetail(reason))
  },
  onPageNotFound(res) {
    feedback.report('page_not_found', '页面不存在：' + String((res && res.path) || ''), {
      path: (res && res.path) || '',
      query: (res && res.query) || {}
    })
  },
  onShow(options) {
    if (this._updateManager) {
      try {
        this._updateManager.checkForUpdate()
      } catch (error) {
        // ignore
      }
    }
    const query = (options && options.query) || {}
    const inviter = String(query.inviter || '').trim()
    if (inviter) wx.setStorageSync('pending_inviter', inviter)
    let scene = String(query.scene || (options && options.scene) || '')
    try {
      scene = decodeURIComponent(scene)
    } catch (e) { /* noop */ }
    this.globalData.launchScene = String((options && options.scene) || this.globalData.launchScene || '')
    if (isAloginScene(scene)) {
      this.globalData.pendingAloginScene = scene
      if (this.ready) {
        this.ready.then(() => this.confirmPendingAlogin())
      } else {
        this.confirmPendingAlogin()
      }
    }
    this._appStartedAt = Date.now()
    this.sendHeartbeat()
  },

  onHide() {
    this.flushAppDuration()
  },

  sendHeartbeat() {
    request('/heartbeat', { method: 'POST', data: {} })
      .catch(() => null)
    if (this._heartbeatTimer) return
    this._heartbeatTimer = setInterval(() => {
      request('/heartbeat', { method: 'POST', data: {} }).catch(() => null)
    }, 60000)
  },

  flushAppDuration() {
    if (!this._appStartedAt) return
    const seconds = Math.floor((Date.now() - this._appStartedAt) / 1000)
    this._appStartedAt = Date.now()
    if (seconds < 5) return
    reportTask('app_duration', { value: Math.min(seconds, 3600) }).catch(() => null)
  },
  whenReady() {
    return this.ready || Promise.resolve(this.globalData.loginResult)
  }
})
