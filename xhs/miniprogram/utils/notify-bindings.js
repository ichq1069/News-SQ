const api = require('./api')

let cache = null
let loading = null

function load(force = false) {
  if (force) {
    cache = null
    loading = null
  }
  if (cache) return Promise.resolve(cache)
  if (loading) return loading
  loading = api
    .fetchNotifyBindings()
    .then((data) => {
      cache = (data && data.items) || {}
      loading = null
      return cache
    })
    .catch((error) => {
      loading = null
      throw error
    })
  return loading
}

function requestOne(templateId, page, buttonKey) {
  if (!templateId) return Promise.resolve(false)
  return new Promise((resolve) => {
    wx.requestSubscribeMessage({
      tmplIds: [templateId],
      success: (res) => {
        const status = res[templateId]
        if (status !== 'accept' && status !== 'reject' && status !== 'ban') {
          resolve(false)
          return
        }
        api
          .subscribe([{ template_id: templateId, status }], page, buttonKey)
          .then(() => resolve(status === 'accept'))
          .catch(() => resolve(status === 'accept'))
      },
      fail: () => resolve(false)
    })
  })
}

function requestFor(buttonKey, page = '') {
  if (!buttonKey) return Promise.resolve(false)
  return load(true)
    .then((bindings) => {
      const binding = bindings[buttonKey]
      const templateId = typeof binding === "string" ? binding : (binding && binding.mini_template_id)
      return requestOne(templateId, page, buttonKey)
    })
    .catch(() => false)
}

module.exports = {
  load,
  requestFor
}
