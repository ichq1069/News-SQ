const { request, spendPoints, redeemAlbumCode } = require('../../utils/api')
const feedback = require('../../utils/feedback')
const prefetch = require('../../utils/prefetch')
const rewarded = require('../../utils/rewarded-ad')
const config = require('../../config')
const theme = require('../../utils/theme')
const secureCapture = require('../../utils/secure-capture')

// 解锁按上海时区自然日有效，展示到期时间到次日 00:00
function untilShanghaiMidnightLabel() {
  const now = new Date()
  const utc = now.getTime() + now.getTimezoneOffset() * 60000
  const sh = new Date(utc + 8 * 3600000)
  const pad = (value) => (value < 10 ? `0${value}` : String(value))
  const month = pad(sh.getMonth() + 1)
  const day = pad(sh.getDate())
  return `${month}-${day} 24:00`
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    bindingId: 0,
    albumName: '',
    adUnitId: '',
    adUnits: [],
    adIndex: 0,
    nonce: '',
    loading: true,
      unlocking: false,
      clicked: false,
      noChannel: false,
      bonus: 0,
      bonusDay: 0,
      bonusPermanent: 0,
      bonusText: '',
      quotaRemaining: 0,
      adReached: false,
      unlockReached: false,
      albumKeyword: '',
      canPointsUnlock: false,
      unlockCost: 0,
      unlockBalance: 0,
      pointsUnlockLabel: '',
      adFailCode: '',
      adFailTtlMin: 30,
      adFailTitle: '广告加载失败，可用解锁码免广告解锁',
      adFailReason: '',
      adFailRequesting: false,
      unlockRetryable: false,
      noticeText: '',
    noticeType: '',
    validUntil: '',
    rules: [
      '每日仅可解锁1次，解锁后当日可反复访问',
      '观看完整激励视频即可解锁全部相册内容',
      '次日访问需要重新解锁'
    ]
  },

  onLoad(query) {
    const { parseScene } = require('../../utils/scene')
    secureCapture.enable()
    this._fromApp = String(query.from || '').trim() === 'app'
    const rawScene = String(query.scene || '')
    const direct = /^(\d+)\.([A-Za-z0-9_-]{16,})$/.exec(rawScene)
    if (direct) {
      this._scene = 'link'
      this._lt = direct[2]
      this._qid = 0
      this.setData({
        bindingId: Number(direct[1] || 0),
        albumName: decodeURIComponent(query.name || '')
      })
      this.prepare()
      return
    }
    const appScene = /^a(\d{1,10})\.(\d{8})$/.exec(rawScene)
    if (appScene) {
      // App 内生成的专属码：a{bindingId}.{YYYYMMDD}，解锁后提示返回 App
      this._fromApp = true
      this._scene = rawScene
      this.setData({
        bindingId: Number(appScene[1] || 0),
        albumName: decodeURIComponent(query.name || '')
      })
      this.prepare()
      return
    }
    const parsed = parseScene(rawScene || getApp().globalData.entryScene || '')
    this._scene = parsed.scene || rawScene || getApp().globalData.entryScene || ''
    this._lt = String(query.lt || '')
    this._qid = Number(query.qid || 0) || 0
    this._entryDay = parsed.day || ''
    this.setData({
      bindingId: Number(query.bindingId || 0) || parsed.bindingId || 0,
      albumName: decodeURIComponent(query.name || '')
    })
    this.prepare()
  },

  onShow() {
    secureCapture.enable()
    if (this.data.adFailCode) {
      this.recheckAfterSend(true)
    }
  },

  onHide() {
    /* 截屏可能先触发 onHide，监听保持 App 级常驻 */
  },

  onUnload() {
    this._unloaded = true
    this._adShowing = false
    if (this.adEntry) rewarded.destroy(this.adEntry)
    this.adEntry = null
    this.ad = null
  },

  setProblem(message) {
    const text = String(message || '解锁准备失败，请稍后重试')
    if (text.indexOf('指定入口') >= 0) {
      this.setData({
        loading: false,
        unlocking: false,
        error: '',
        noticeText: text,
        noticeType: 'scene',
        statusTitle: '当前无法解锁',
        statusHint: '',
        rules: ['该相册仅支持从公众号或对应二维码进入', '请回到原入口后重新打开']
      })
      return
    }
    if (text.indexOf('用户组') >= 0) {
      this.setData({
        loading: false,
        unlocking: false,
        error: '',
        noticeText: `${text}，请联系相册管理员加入用户组`,
        noticeType: 'group',
        statusTitle: '当前无法解锁',
        statusHint: '',
        rules: ['仅限加入指定用户组的成员访问', '请联系相册管理员加入用户组']
      })
      return
    }
    this.setData({
      loading: false,
      unlocking: false,
      error: '',
      noticeText: '',
      noticeType: '',
      statusTitle: '暂时无法解锁',
      statusHint: text
    })
  },

  qrQuery() {
    const parts = []
    if (this._lt) parts.push(`lt=${encodeURIComponent(this._lt)}`)
    if (this._qid) parts.push(`qid=${this._qid}`)
    return parts.length ? `?${parts.join('&')}` : ''
  },

  prepare() {
    this._failCodeRequested = false
    this.adFailed = {}
    this.setData({
      loading: true,
      unlocking: false,
      error: '',
      clicked: false,
      noChannel: false,
      bonus: 0,
      bonusDay: 0,
      bonusPermanent: 0,
      bonusText: '',
      quotaRemaining: 0,
      adReached: false,
      unlockReached: false,
      albumKeyword: '',
      canPointsUnlock: false,
      unlockCost: 0,
      unlockBalance: 0,
      pointsUnlockLabel: '',
      adFailCode: '',
      adFailReason: '',
      adFailTitle: '广告加载失败，可用解锁码免广告解锁',
      adFailRequesting: false,
      unlockRetryable: false,
      noticeText: '',
      noticeType: '',
      statusTitle: '相册内容需要解锁查看',
      statusHint: '',
      rules: [
        '每日仅可解锁1次，解锁后当日可反复访问',
        '观看完整激励视频即可解锁全部相册内容',
        '次日访问需要重新解锁'
      ]
    })
    getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const units = (loginResult.ad_units || [])
          .map((item) => String(item && item.ad_unit_id ? item.ad_unit_id : ''))
          .filter(Boolean)
        if (!units.length) {
          const fallback = loginResult.ad_unit_id || config.adUnitId || ''
          if (fallback) units.push(fallback)
        }
        const adUnitId = units[0] || ''
        return request('/status')
          .catch(() => null)
          .then((status) => {
            const profile =
              (status && status.profile) ||
              getApp().globalData.profile ||
              loginResult.profile ||
              {}
            if (getApp().globalData.loginResult && profile) {
              getApp().globalData.loginResult.profile = profile
            }
            getApp().globalData.profile = profile
            const privileges = profile.privileges || {}
            if (privileges.skip_ad) {
              return this.privilegeUnlock()
                .then(() => null)
                .catch((error) => {
                  this.setProblem((error && error.message) || '免广告解锁失败，请稍后重试')
                  return null
                })
            }
            return this.startAdFlow(adUnitId, units)
          })
      })
      .then((result) => {
        if (!result) return
        this.adFailed = {}
        const quota = (result.nonce && result.nonce.quota) || {}
        const bonus = Number(quota.bonus || 0)
        const bonusDay = Number(quota.bonus_day || 0)
        const bonusPermanent = Number(quota.bonus_permanent || 0)
        const bonusParts = []
        if (bonusPermanent > 0) bonusParts.push(`永久 ${bonusPermanent} 次`)
        if (bonusDay > 0) bonusParts.push(`仅限当日 ${bonusDay} 次`)
        const bonusText = bonus > 0
          ? `可用解锁次数 ${bonus} 次${bonusParts.length ? '（' + bonusParts.join('、') + '）' : ''}`
          : ''
        const adReached = Boolean(quota.ad_reached)
        const unlockReached = Boolean(quota.unlock_reached)
        const freeReached = adReached || unlockReached
        const noChannel = !result.adUnitId && bonus <= 0 && !freeReached
        const sceneName = (result.nonce && result.nonce.album_name) || ''
        const viewLimit = Number(quota.ad_view_limit || 5)
        const unlockLimit = Number(quota.unlock_limit || quota.base_limit || 0)
        this.setData({
          albumName: this.data.albumName || sceneName,
          adUnitId: result.adUnitId,
          adUnits: result.units || [],
          adIndex: 0,
          nonce: result.nonce ? result.nonce.nonce : '',
          loading: false,
          noChannel,
          bonus,
          bonusDay,
          bonusPermanent,
          bonusText,
          adReached,
          unlockReached,
          albumKeyword: String(result.album_keyword || ''),
          quotaRemaining: Number(quota.remaining || 0),
          statusTitle: unlockReached
            ? '今日解锁次数已用完'
            : (adReached ? '今日看广告次数已用完' : (noChannel ? '当前暂无解锁渠道' : '相册内容需要解锁查看')),
          statusHint: unlockReached
            ? `每日最多解锁 ${unlockLimit} 个相册，可用积分兑换解锁次数或明天再来`
            : (adReached
              ? `每日可看激励广告 ${viewLimit} 次，明天可继续观看`
              : (noChannel ? '暂无可用广告，请稍后重试' : '')),
          validUntil: untilShanghaiMidnightLabel(),
          rules: (result.nonce && result.nonce.rules && result.nonce.rules.length)
            ? result.nonce.rules
            : this.data.rules.concat(`解锁有效至今日 ${untilShanghaiMidnightLabel()}`)
        })
        if (freeReached) {
          this.loadPointsUnlockInfo()
          return
        }
        if (result.adUnitId) {
          this.initAd(result.adUnitId, 0)
          if (this._fromApp) {
            this.setData({ statusTitle: '正在打开视频广告…', statusHint: '' })
            this.autoShowAd()
          }
        }
      })
      .catch((error) => {
        this.setProblem(error && error.message)
      })
  },

  autoShowAd() {
    if (this._autoAdStarted) return
    this._autoAdStarted = true
    // App 扫码进入时直接拉起激励视频；若基础库要求用户手势触发，
    // show 失败后页面会回退到「观看广告解锁」按钮，不影响手动解锁。
    setTimeout(() => {
      if (!this.ad) return
      this.watchAd()
    }, 300)
  },

  privilegeUnlock() {
    const payload = { binding_id: this.data.bindingId }
    if (this._scene) payload.scene = this._scene
    if (this._lt) payload.lt = this._lt
    if (this._qid) payload.qid = this._qid
    return request('/unlock/privilege', { method: 'POST', data: payload })
      .then((data) => {
        this.openAlbum(data, Boolean(data.already))
        return data
      })
  },

  accessQuery() {
    const parts = []
    if (this._lt) parts.push(`lt=${encodeURIComponent(this._lt)}`)
    if (this._qid) parts.push(`qid=${this._qid}`)
    if (this._scene) parts.push(`scene=${encodeURIComponent(this._scene)}`)
    return parts.length ? `?${parts.join('&')}` : ''
  },

  startAdFlow(adUnitId, units) {
    return request(`/access/${this.data.bindingId}${this.accessQuery()}`)
      .then((data) => ({ opened: data }))
      .catch(() => null)
      .then((opened) => {
        if (opened) {
          this.openAlbum(opened.opened, true)
          return null
        }
        const nonceData = { binding_id: this.data.bindingId }
        if (this._scene) nonceData.scene = this._scene
        if (this._lt) nonceData.lt = this._lt
        if (this._qid) nonceData.qid = this._qid
        return request('/unlock/nonce', {
          method: 'POST',
          data: nonceData
        }).then((nonce) => ({ adUnitId, units, nonce }))
      })
  },

  leaveToApp() {
    if (typeof wx.exitMiniProgram === 'function') {
      wx.exitMiniProgram({ fail: () => {} })
    }
  },

  openAlbum(data, already) {
    this.setData({ loading: false, unlocking: false })
    if (this._fromApp) {
      // App 专属相册禁止在小程序内浏览，解锁后引导回到 App
      wx.showModal({
        title: '解锁成功',
        content: '已解锁，请返回 App 查看相册内容。',
        showCancel: false,
        confirmText: '返回 App',
        success: () => this.leaveToApp(),
        fail: () => this.leaveToApp()
      })
      return
    }
    prefetch
      .prefetchAlbumFirstPage(this.data.bindingId, this._scene, { lt: this._lt, qid: this._qid })
      .catch(() => null)
    const validUntil = this.data.validUntil || untilShanghaiMidnightLabel()
    const sceneQuery = this._scene ? `&scene=${encodeURIComponent(this._scene)}` : ''
    const qrQuery = `${this._lt ? `&lt=${encodeURIComponent(this._lt)}` : ''}${this._qid ? `&qid=${this._qid}` : ''}`
    const validQuery = `&validUntil=${encodeURIComponent(validUntil)}`
    if (data.open_mode === 'browser' && data.url) {
      const name = encodeURIComponent(this.data.albumName || '')
      const browserUrl = encodeURIComponent(data.url)
      wx.redirectTo({
        url: `/pages/album/album?bindingId=${this.data.bindingId}&name=${name}&browserUrl=${browserUrl}${sceneQuery}${qrQuery}${validQuery}`
      })
      return
    }
    const enterUrl = `/pages/album/album?bindingId=${this.data.bindingId}&name=${encodeURIComponent(this.data.albumName || '')}${sceneQuery}${qrQuery}${validQuery}`
    if (already) {
      wx.redirectTo({ url: enterUrl })
      return
    }
    wx.showModal({
      title: '解锁成功',
      content: `本次解锁有效至今日 ${validUntil}（北京时间），次日 00:00 需重新解锁。`,
      showCancel: false,
      confirmText: '进入相册',
      success: () => {
        wx.redirectTo({ url: enterUrl })
      },
      fail: () => {
        wx.redirectTo({ url: enterUrl })
      }
    })
  },

  setAdProblem(message) {
    this.setData({
      statusTitle: '暂时无法解锁',
      statusHint: String(message || '广告加载失败，请稍后重试')
    })
  },

  fetchFreshNonce() {
    const data = { binding_id: this.data.bindingId }
    if (this._scene) data.scene = this._scene
    if (this._lt) data.lt = this._lt
    if (this._qid) data.qid = this._qid
    return request('/unlock/nonce', { method: 'POST', data })
      .then((res) => {
        const nonce = String((res && res.nonce) || '')
        if (nonce) this.setData({ nonce })
        return nonce
      })
      .catch(() => '')
  },

  requestFailCode(errorText, options) {
    const opts = options || {}
    if (this._failCodeRequested) return Promise.resolve('pending')
    if (this.data.adFailCode) return Promise.resolve('code')
    this._failCodeRequested = true
    this.setData({ adFailRequesting: true, adFailReason: String(errorText || '') })
    const trySend = (nonce, retried) => {
      const payload = {
        binding_id: this.data.bindingId,
        nonce,
        ad_unit_id: this.data.adUnitId || '',
        error: String(errorText || '广告加载失败').slice(0, 200)
      }
      if (this._scene) payload.scene = this._scene
      if (this._lt) payload.lt = this._lt
      if (this._qid) payload.qid = this._qid
      return request('/unlock/ad-failed', { method: 'POST', data: payload }).catch((error) => {
        const message = String((error && error.message) || '')
        if (!retried && error && error.statusCode === 400 && message.indexOf('凭证') >= 0) {
          return this.fetchFreshNonce().then((fresh) => {
            if (fresh) return trySend(fresh, true)
            throw error
          })
        }
        throw error
      })
    }
    const ready = this.data.nonce ? Promise.resolve(this.data.nonce) : this.fetchFreshNonce()
    return ready
      .then((nonce) => {
        if (!nonce) throw new Error('获取解锁凭证失败，请稍后重试')
        return trySend(nonce, false)
      })
      .then((data) => {
        if (data && data.already) {
          this._failCodeRequested = false
          this.setData({ unlocking: false, adFailRequesting: false, adFailReason: '' })
          this.accessAlreadyUnlocked()
          return 'already'
        }
        if (data && data.code) {
          const ttlMin = Math.max(1, Math.round((Number(data.expires_in) || 600) / 60))
          this.setData({
            unlocking: false,
            adFailRequesting: false,
            adFailReason: '',
            adFailCode: data.code,
            adFailTitle: opts.title || '广告加载失败，可用解锁码免广告解锁',
            adFailTtlMin: ttlMin,
            statusTitle: opts.statusTitle || '广告暂时无法加载',
            statusHint: '复制下方解锁码发送到公众号，即可收到免广告进入相册的卡片'
          })
          return 'code'
        }
        this._failCodeRequested = false
        this.setData({ unlocking: false, adFailRequesting: false, adFailReason: '' })
        this.setAdProblem('广告加载失败，可稍后重试或到公众号获取访问链接')
        return 'failed'
      })
      .catch((error) => {
        this._failCodeRequested = false
        this.setData({ unlocking: false, adFailRequesting: false })
        if (opts.onError) {
          this.setData({ adFailReason: '' })
          opts.onError(error)
        } else {
          this.setAdProblem((error && error.message) || '广告加载失败，可稍后重试或到公众号获取访问链接')
        }
        return 'error'
      })
  },

  accessAlreadyUnlocked() {
    const query = this.accessQuery()
    request(`/access/${this.data.bindingId}${query}`)
      .then((data) => this.openAlbum(data, true))
      .catch(() => {
        this.setAdProblem('解锁信息校验失败，请稍后重试或到公众号获取访问链接')
      })
  },

  recoverUnlockAfterFailure(errorText) {
    return request(`/access/${this.data.bindingId}${this.accessQuery()}`)
      .then((data) => {
        this.openAlbum(data, true)
        return 'opened'
      })
      .catch(() => {
        return this.requestFailCode(errorText, {
          title: '解锁请求失败，可用解锁码免广告解锁',
          statusTitle: '解锁暂时失败',
          onError: (error) => {
            const transient = Boolean(error && (error.transient || !error.statusCode || error.statusCode >= 500))
            if (!transient) {
              this.setData({ unlocking: false, adFailReason: '', unlockRetryable: false })
              this.setAdProblem((error && error.message) || '解锁失败，请稍后重试')
              return
            }
            this.setData({
              unlocking: false,
              adFailReason: '',
              unlockRetryable: true,
              statusTitle: '解锁未完成',
              statusHint: '广告已看完，但解锁服务暂时不可用。稍后点「重试解锁」即可，无需重看广告。'
            })
          }
        })
      })
  },

  retryUnlock() {
    if (this.data.unlocking) return
    this._failCodeRequested = false
    this.setData({
      unlockRetryable: false,
      adFailReason: '',
      statusTitle: '相册内容需要解锁查看',
      statusHint: ''
    })
    this.confirmUnlock()
  },

  copyFailCode() {
    const code = this.data.adFailCode
    if (!code) return
    wx.setClipboardData({
      data: code,
      success: () => {
        wx.showToast({ title: '解锁码已复制', icon: 'success' })
      },
      fail: () => {
        wx.showToast({ title: '复制失败，请手动长按复制', icon: 'none' })
      }
    })
  },

  recheckAfterSend(silent) {
    if (this._rechecking) return
    if (!this.data.adFailCode || !this.data.bindingId) return
    this._rechecking = true
    request(`/access/${this.data.bindingId}${this.accessQuery()}`)
      .then((data) => {
        this._rechecking = false
        this.setData({ adFailCode: '', adFailReason: '' })
        this.openAlbum(data, true)
      })
      .catch(() => {
        this._rechecking = false
        if (silent !== true) {
          wx.showToast({ title: '还没检测到核销，请确认已在公众号发送该解锁码', icon: 'none' })
        }
      })
  },

  onRecheckTap() {
    this.recheckAfterSend(false)
  },

  retryAd() {
    this._failCodeRequested = false
    this.adFailed = {}
    this.setData({
      adFailCode: '',
      adFailReason: '',
      adFailTitle: '广告加载失败，可用解锁码免广告解锁',
      unlockRetryable: false
    })
    // 失败码/解锁重试可能已消耗旧 nonce，重新 prepare 获取新 nonce 再加载广告
    this.prepare()
  },

  rotateAd(fromIndex) {
    const units = this.data.adUnits || []
    if (units.length < 2) return false
    this.adFailed = this.adFailed || {}
    if (fromIndex >= 0) this.adFailed[fromIndex] = true
    let next = -1
    for (let offset = 1; offset <= units.length; offset += 1) {
      const index = (fromIndex + offset) % units.length
      if (!this.adFailed[index]) {
        next = index
        break
      }
    }
    if (next < 0) return false
    this.setData({ adUnitId: units[next], adIndex: next, error: '' })
    this.initAd(units[next], next)
    return true
  },

  initAd(adUnitId, index) {
    if (this._unloaded) return
    if (!rewarded.supported()) {
      this.setAdProblem('当前微信版本不支持激励视频')
      this.requestFailCode('当前微信版本不支持激励视频', {
        title: '当前版本无法播放广告，可用解锁码免广告解锁'
      })
      return
    }
    if (this.adEntry) rewarded.release(this.adEntry)
    const entry = rewarded.bind(adUnitId, this)
    if (!entry) {
      feedback.report('ad_error', '广告初始化失败', {
        stage: 'bind',
        ad_unit_id: adUnitId || '',
        bindingId: this.data.bindingId
      })
      this.setAdProblem('广告加载失败，请稍后重试')
      this.requestFailCode('广告加载失败')
      return
    }
    this.adEntry = entry
    this.ad = entry.ad
    entry.onError = (error) => {
      // 广告失败回调里不要再抛出，否则基础库调试桥缺失时会二次报
      // "__debuggerMessager__?.sendCustomMessage is not a function"
      try {
        this._adShowing = false
        if (this._unloaded) return
        const errText = (error && error.errMsg) || '广告加载失败'
        if (errText.indexOf('正在播放') >= 0) {
          wx.showToast({ title: '广告播放中，请稍候', icon: 'none' })
          return
        }
        this.adEntry = null
        this.ad = null
        feedback.report('ad_error', errText, {
          stage: 'onError',
          ad_unit_id: adUnitId || '',
          bindingId: this.data.bindingId,
          index
        })
        if (!this.rotateAd(index)) this.requestFailCode(errText)
      } catch (err) {
        this.setAdProblem('广告加载失败')
        this.requestFailCode('广告加载失败')
      }
    }
    entry.onClose = (result) => {
      this._adShowing = false
      if (this._unloaded) return
      if (result && result.isEnded) {
        this.confirmUnlock()
        return
      }
      wx.showToast({ title: '需看完广告才能解锁', icon: 'none' })
    }
    if (!entry.loaded) {
      const loadPromise = entry.loading || entry.ad.load()
      loadPromise.then(
        () => {
          entry.loaded = true
          entry.loading = null
        },
        (error) => {
          entry.loading = null
          if (this._unloaded || this._adShowing) return
          const msg = String((error && (error.errMsg || error.message)) || '')
          if (msg.indexOf('实例已销毁') >= 0) return
          this.adEntry = null
          this.ad = null
          feedback.report('ad_error', '广告预加载失败', {
            stage: 'load',
            ad_unit_id: adUnitId || '',
            bindingId: this.data.bindingId,
            index
          })
          if (!this.rotateAd(index)) this.requestFailCode('广告加载失败')
        }
      )
    }
  },

  markClick() {
    if (this.data.clicked) return Promise.resolve()
    return request('/unlock/click', {
      method: 'POST',
      data: {
        binding_id: this.data.bindingId,
        nonce: this.data.nonce
      }
    }).then(() => {
      this.setData({ clicked: true })
    })
  },

  bonusUnlock() {
    if (this.data.unlocking) return
    const payload = { binding_id: this.data.bindingId }
    if (this._scene) payload.scene = this._scene
    if (this._lt) payload.lt = this._lt
    if (this._qid) payload.qid = this._qid
    this.setData({ unlocking: true, error: '' })
    request('/unlock/privilege', { method: 'POST', data: payload })
      .then((data) => {
        this.openAlbum(data, Boolean(data.already))
      })
      .catch((error) => {
        this.setProblem((error && error.message) || '解锁失败')
      })
  },

  loadPointsUnlockInfo() {
    request('/points/spend-items')
      .then((data) => {
        const items = (data && data.items) || []
        let item = null
        for (let i = 0; i < items.length; i += 1) {
          if (items[i] && items[i].id === 'extra_unlock') {
            item = items[i]
            break
          }
        }
        const available = Boolean(item)
        const cost = item ? Number(item.cost || 0) : 0
        const balance = Number((data && data.balance) || 0)
        this.setData({
          unlockCost: cost,
          unlockBalance: balance,
          canPointsUnlock: available,
          pointsUnlockLabel: available ? `积分兑换解锁（${cost} 积分）` : '暂无可兑换的解锁次数'
        })
      })
      .catch(() => {
        this.setData({
          canPointsUnlock: false,
          pointsUnlockLabel: '积分信息加载失败，请稍后重试'
        })
      })
  },

  pointsUnlock() {
    if (this.data.unlocking || !this.data.canPointsUnlock) return
    const cost = Number(this.data.unlockCost || 0)
    const balance = Number(this.data.unlockBalance || 0)
    if (balance < cost) {
      wx.showToast({ title: `积分不足，需要 ${cost} 积分`, icon: 'none' })
      return
    }
    wx.showModal({
      title: '积分兑换解锁',
      content: `使用 ${cost} 积分兑换 1 次解锁次数并进入相册？当前积分 ${balance}`,
      confirmText: '兑换并进入',
      success: (res) => {
        if (!res.confirm) return
        this.setData({ unlocking: true, error: '' })
        spendPoints('extra_unlock', 1)
          .then(() => this.privilegeUnlock())
          .catch((error) => {
            this.setData({ unlocking: false })
            this.setProblem((error && error.message) || '兑换解锁失败，请稍后重试')
          })
      }
    })
  },

  redeemCodePrompt() {
    if (this.data.unlocking) return
    wx.showModal({
      title: '相册解锁码',
      editable: true,
      placeholderText: '请输入解锁码',
      success: (res) => {
        if (!res.confirm) return
        const code = String(res.content || '').trim()
        if (!code) {
          wx.showToast({ title: '请输入解锁码', icon: 'none' })
          return
        }
        this.setData({ unlocking: true })
        redeemAlbumCode(code)
          .then((data) => {
            wx.showToast({ title: '解锁成功', icon: 'success' })
            this.openAlbum(data || {}, true)
          })
          .catch((error) => {
            this.setData({ unlocking: false })
            wx.showToast({ title: (error && error.message) || '解锁失败', icon: 'none' })
          })
      }
    })
  },

  watchAd() {
    if (this._unloaded || this._adShowing || this.data.unlocking) return
    if (!this.ad) {
      this.adFailed = {}
      if (!this.rotateAd(-1)) {
        this.setAdProblem('广告加载失败，请稍后重试')
        this.requestFailCode('广告加载失败')
      }
      return
    }
    this._adShowing = true
    this.setData({ error: '', statusTitle: '相册内容需要解锁查看', statusHint: '' })
    this.markClick()
      .then(() => {
        if (this._unloaded || !this.ad) {
          const gone = new Error('广告实例已销毁')
          gone.silent = true
          return Promise.reject(gone)
        }
        return this.ad.show().catch((error) => {
          const msg = String((error && (error.errMsg || error.message)) || '')
          if (/正在播放|实例已销毁/.test(msg)) {
            const busy = new Error(msg)
            busy.silent = true
            return Promise.reject(busy)
          }
          if (this._unloaded || !this.ad) {
            const gone = new Error('广告实例已销毁')
            gone.silent = true
            return Promise.reject(gone)
          }
          return this.ad.load().then(() => this.ad.show())
        })
      })
      .catch((error) => {
        this._adShowing = false
        if (this._unloaded || (error && error.silent)) return
        const message = (error && error.message) || '广告加载失败'
        if (message.indexOf('正在播放') >= 0) {
          wx.showToast({ title: '广告播放中，请稍候', icon: 'none' })
          return
        }
        feedback.report('ad_error', message, {
          stage: 'watchAd',
          ad_unit_id: this.data.adUnitId || '',
          bindingId: this.data.bindingId
        })
        this.setAdProblem(message)
        this.requestFailCode(message)
      })
  },

  confirmUnlock() {
    if (this.data.unlocking) return
    this.setData({ unlocking: true, error: '', unlockRetryable: false })
    const payload = {
      binding_id: this.data.bindingId,
      nonce: this.data.nonce,
      ad_unit_id: this.data.adUnitId,
      scene: this._scene || "",
      lt: this._lt || "",
      qid: this._qid || 0
    }
    const retryDelays = [800, 1600, 3000]
    const attempt = (retryIndex) => request('/unlock', { method: 'POST', data: payload })
      .then((data) => {
        this.openAlbum(data)
      })
      .catch((error) => {
        const message = (error && error.message) || '解锁失败'
        if (message.indexOf('次数已达上限') >= 0) {
          this.setData({
            unlocking: false,
            adReached: true,
            unlockReached: true,
            statusTitle: '今日解锁次数已用完',
            statusHint: '可用积分兑换解锁次数或明天再来'
          })
          this.loadPointsUnlockInfo()
          return
        }
        const transient = Boolean(error && (error.transient || !error.statusCode || error.statusCode >= 500))
        if (transient && retryIndex < retryDelays.length) {
          this.setData({ statusHint: '网络波动，正在自动重试解锁…' })
          return new Promise((resolve) => setTimeout(resolve, retryDelays[retryIndex]))
            .then(() => attempt(retryIndex + 1))
        }
        this.setData({ unlocking: false })
        if (transient) {
          return this.recoverUnlockAfterFailure(message)
        }
        this.setProblem(message)
      })
    return attempt(0)
  }
})
