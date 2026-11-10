// 激励视频广告按 adUnitId 复用实例，onError/onClose 只绑定一次，
// 避免重复创建同一广告位时基础库提示“绑定了多次 onError 事件”。
const registry = {}
const PRELOAD_LIMIT = 2

function supported() {
  return Boolean(wx.createRewardedVideoAd)
}

function bind(adUnitId) {
  if (!supported()) return null
  const id = String(adUnitId || '').trim()
  if (!id) return null
  let entry = registry[id]
  if (entry) return entry
  const ad = wx.createRewardedVideoAd({ adUnitId: id })
  entry = { id, ad, loaded: false, loading: null, onError: null, onClose: null }
  ad.onError((error) => {
    const handler = entry.onError
    if (handler) handler(error)
  })
  ad.onClose((result) => {
    const handler = entry.onClose
    if (handler) handler(result)
  })
  registry[id] = entry
  return entry
}

function release(entry) {
  if (!entry) return
  entry.onError = null
  entry.onClose = null
}

function destroy(entry) {
  if (!entry) return
  release(entry)
  if (registry[entry.id] === entry) {
    delete registry[entry.id]
  }
  try {
    entry.ad.destroy()
  } catch (error) {
    /* noop */
  }
}

// 拉取广告到实例缓存：同一实例并发只发一次 load，成功后标记 loaded，
// show 时命中缓存可直接弹出，消除点击到播放之间的空白。
function ensureLoaded(entry) {
  if (!entry) return Promise.reject(new Error('广告加载失败'))
  if (entry.loaded) return Promise.resolve()
  if (entry.loading) return entry.loading
  const pending = entry.ad.load().then(
    () => {
      entry.loading = null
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

// 页面数据就绪/打开选择面板时后台预热前两个广告位，不等待结果。
function preload(units) {
  if (!supported()) return
  const list = (units || [])
    .map((item) => String(item || '').trim())
    .filter(Boolean)
    .slice(0, PRELOAD_LIMIT)
  list.forEach((unit) => {
    const entry = bind(unit)
    if (entry && !entry.loaded && !entry.loading) {
      ensureLoaded(entry).catch(() => null)
    }
  })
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

function show(units) {
  return new Promise((resolve, reject) => {
    const list = (units || []).map((item) => String(item || '').trim()).filter(Boolean)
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
      // 同一广告位复用同一个实例，onError/onClose 只绑定一次
      const entry = bind(unit)
      if (!entry) {
        fail(new Error('广告加载失败'))
        return
      }
      let settled = false
      const finish = () => {
        settled = true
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
      entry.onError = () => fail(new Error('广告加载失败'))
      entry.onClose = (result) => {
        if (settled) return
        finish()
        hideLoading()
        // 本次广告已消耗，关屏后立刻补拉下一次，保证下次点击秒开
        preload(list)
        resolve(!!(result && result.isEnded))
      }
      const play = () => {
        if (settled) return Promise.resolve()
        entry.loaded = false
        return entry.ad.show()
      }
      ensureLoaded(entry)
        .then(play)
        .then(() => {
          // 广告窗口已弹出，撤掉加载层；结算仍等 onClose
          hideLoading()
        })
        .catch(() => {
          if (settled) return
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
}

module.exports = {
  supported,
  bind,
  release,
  destroy,
  preload,
  show
}
