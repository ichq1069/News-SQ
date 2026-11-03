// 激励视频广告按 adUnitId 复用实例，onError/onClose 只绑定一次，
// 避免重复创建同一广告位时基础库提示“绑定了多次 onError 事件”。
const registry = {}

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
  entry = { id, ad, onError: null, onClose: null }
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
        resolve(!!(result && result.isEnded))
      }
      entry.ad
        .load()
        .then(() => entry.ad.show())
        .catch(() => {
          if (settled) return
          entry.ad.load().then(() => entry.ad.show()).catch(() => fail(new Error('广告加载失败')))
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
  show
}
