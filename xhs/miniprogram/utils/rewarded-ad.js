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

module.exports = {
  supported,
  bind,
  release,
  destroy
}
