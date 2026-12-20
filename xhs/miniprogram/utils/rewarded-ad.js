// 激励视频广告实例按页面隔离：微信激励视频实例仅在当前页面有效，不允许跨页面复用。
// 每个页面只保留一个广告实例，onError/onClose 只在创建实例时绑定一次，避免提示“已绑定多次”。
const fallbackPage = {}

function supported() {
  return Boolean(wx && wx.createRewardedVideoAd)
}

function currentPage(explicit) {
  if (explicit) return explicit
  try {
    const pages = getCurrentPages()
    if (pages && pages.length) return pages[pages.length - 1]
  } catch (error) {
    /* noop */
  }
  return fallbackPage
}

function pageState(page) {
  const target = page || fallbackPage
  if (!target.__rewardedAdEntry) target.__rewardedAdEntry = null
  return target
}

function release(entry) {
  if (!entry) return
  entry.onError = null
  entry.onClose = null
}

function detach(entry) {
  if (!entry || !entry.ad) return
  try {
    if (typeof entry.ad.offError === 'function') entry.ad.offError(entry._onError)
  } catch (error) {
    /* noop */
  }
  try {
    if (typeof entry.ad.offClose === 'function') entry.ad.offClose(entry._onClose)
  } catch (error) {
    /* noop */
  }
}

function destroy(entry) {
  if (!entry) return
  entry.destroyed = true
  entry.loaded = false
  entry.loading = null
  release(entry)
  detach(entry)
  if (entry.page && entry.page.__rewardedAdEntry === entry) {
    entry.page.__rewardedAdEntry = null
  }
  try {
    if (typeof entry.ad.destroy === 'function') entry.ad.destroy()
  } catch (error) {
    /* noop */
  }
}

function bind(adUnitId, explicitPage) {
  if (!supported()) return null
  const id = String(adUnitId || '').trim()
  if (!id) return null
  const page = pageState(currentPage(explicitPage))
  const existing = page.__rewardedAdEntry
  if (existing && existing.id === id) return existing
  if (existing) destroy(existing)
  const ad = wx.createRewardedVideoAd({ adUnitId: id })
  const entry = {
    id,
    ad,
    page,
    loaded: false,
    loading: null,
    showing: false,
    destroyed: false,
    onError: null,
    onClose: null
  }
  const errorListener = (error) => {
    const handler = entry.onError
    if (handler) handler(error)
  }
  const closeListener = (result) => {
    const handler = entry.onClose
    if (handler) handler(result)
  }
  entry._onError = errorListener
  entry._onClose = closeListener
  ad.onError(errorListener)
  ad.onClose(closeListener)
  page.__rewardedAdEntry = entry
  return entry
}

// 拉取广告到实例缓存：同一实例并发只发一次 load，成功后标记 loaded，
// show 时命中缓存可直接弹出，消除点击到播放之间的空白。
function ensureLoaded(entry) {
  if (!entry || entry.destroyed) {
    const error = new Error('广告实例已销毁')
    error.silent = true
    return Promise.reject(error)
  }
  if (entry.loaded) return Promise.resolve()
  if (entry.loading) return entry.loading
  const pending = entry.ad.load().then(
    () => {
      entry.loading = null
      if (entry.destroyed) {
        const error = new Error('广告实例已销毁')
        error.silent = true
        throw error
      }
      entry.loaded = true
    },
    (error) => {
      entry.loading = null
      throw error || new Error('广告加载失败')
    }
  )
  entry.loading = pending
  return pending
}

// 页面数据就绪/打开面板时后台预热当前广告位，不等待结果；每页只预热一个实例。
function preload(units, explicitPage) {
  if (!supported()) return
  const list = (units || [])
    .map((item) => String(item || '').trim())
    .filter(Boolean)
  if (!list.length) return
  const page = pageState(currentPage(explicitPage))
  const current = page.__rewardedAdEntry
  const unit = current && list.indexOf(current.id) >= 0 ? current.id : list[0]
  const entry = bind(unit, explicitPage)
  if (entry && !entry.loaded && !entry.loading) {
    ensureLoaded(entry).catch(() => null)
  }
}

function showLoading() {
  try {
    wx.showLoading({ title: '广告加载中', mask: true })
  } catch (error) {
    /* noop */
  }
}

function hideLoading() {
  try {
    wx.hideLoading()
  } catch (error) {
    /* noop */
  }
}

function show(units, explicitPage) {
  const page = pageState(currentPage(explicitPage))
  if (page.__rewardedAdPromise) return page.__rewardedAdPromise
  const promise = new Promise((resolve, reject) => {
    const list = (units || [])
      .map((item) => String(item || '').trim())
      .filter(Boolean)
    if (!supported()) {
      reject(new Error('当前微信版本不支持激励视频'))
      return
    }
    if (!list.length) {
      reject(new Error('广告加载失败'))
      return
    }
    showLoading()
    let index = 0
    const open = (unit) => {
      // 同一页面同一广告位复用同一个实例，onError/onClose 只绑定一次
      const entry = bind(unit, explicitPage)
      if (!entry) {
        fail(new Error('广告加载失败'))
        return
      }
      let settled = false
      const finish = () => {
        settled = true
        entry.showing = false
        release(entry)
      }
      const fail = (error) => {
        if (settled) return
        finish()
        hideLoading()
        if (index + 1 < list.length) {
          index += 1
          open(list[index])
          return
        }
        reject(error || new Error('广告加载失败'))
      }
      entry.onError = (error) => {
        const msg = String((error && (error.errMsg || error.message)) || '')
        if (/正在播放/.test(msg)) {
          const busy = new Error('当前正在播放激励视频广告，请稍候')
          busy.silent = true
          fail(busy)
          return
        }
        fail(new Error('广告加载失败'))
      }
      entry.onClose = (result) => {
        if (settled) return
        finish()
        hideLoading()
        // 本次广告已消耗，关屏后立刻补拉下一次，保证下次点击秒开
        preload(list, explicitPage)
        resolve(!!(result && result.isEnded))
      }
      const play = () => {
        if (settled || entry.destroyed) return Promise.resolve()
        entry.loaded = false
        entry.showing = true
        return entry.ad.show()
      }
      ensureLoaded(entry)
        .then(play)
        .then(() => {
          // 广告窗口已弹出，撤掉加载层；结算仍等 onClose
          hideLoading()
        })
        .catch((error) => {
          if (settled) return
          const msg = String((error && (error.errMsg || error.message)) || '')
          if (/正在播放|实例已销毁/.test(msg)) {
            const busy = new Error(
              /正在播放/.test(msg) ? '当前正在播放激励视频广告，请稍候' : '广告实例已销毁'
            )
            busy.silent = true
            fail(busy)
            return
          }
          // 缓存的广告拉起失败时强制重新加载一次
          entry.loading = null
          entry.loaded = false
          ensureLoaded(entry)
            .then(play)
            .then(() => hideLoading())
            .catch(() => fail(new Error('广告加载失败')))
        })
    }
    open(list[0])
  })
  page.__rewardedAdPromise = promise
  const clear = () => {
    if (page.__rewardedAdPromise === promise) page.__rewardedAdPromise = null
  }
  promise.then(clear, clear)
  return promise
}

module.exports = {
  supported,
  bind,
  release,
  destroy,
  preload,
  show
}
