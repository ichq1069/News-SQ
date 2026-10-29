const { login, claimInvite } = require('./utils/api')
const prefetch = require('./utils/prefetch')
const theme = require('./utils/theme')

App({
  globalData: {
    loginResult: null,
    loginError: '',
    profile: { nickname: '', avatar_url: '' },
    entryScene: ''
  },
  onLaunch(options) {
    this.setupUpdateManager()
    const query = (options && options.query) || {}
    this.globalData.entryScene = String(query.scene || (options && options.scene) || '')
    const inviter = String(query.inviter || '').trim()
    if (inviter) wx.setStorageSync('pending_inviter', inviter)
    theme.apply(theme.readMode())
    this.ready = login()
      .then((result) => {
        this.globalData.loginResult = result
        if (result && result.profile) this.globalData.profile = result.profile
        this.claimPendingInvite()
        prefetch.prefetchAlbums()
        return result
      })
      .catch((error) => {
        this.globalData.loginError = error.message || '登录失败'
        return null
      })
  },
  setupUpdateManager() {
    if (!wx.getUpdateManager) return
    const manager = wx.getUpdateManager()
    manager.onCheckForUpdate((res) => {
      this.globalData.updateAvailable = !!(res && res.hasUpdate)
    })
    manager.onUpdateReady(() => {
      wx.showModal({
        title: '发现新版本',
        content: '新版本已下载完成，重启后自动生效。',
        confirmText: '立即重启',
        cancelText: '稍后',
        success: (res) => {
          if (res.confirm) manager.applyUpdate()
        }
      })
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
  },
  onShow(options) {
    const query = (options && options.query) || {}
    const inviter = String(query.inviter || '').trim()
    if (inviter) wx.setStorageSync('pending_inviter', inviter)
  },
  whenReady() {
    return this.ready || Promise.resolve(this.globalData.loginResult)
  }
})
