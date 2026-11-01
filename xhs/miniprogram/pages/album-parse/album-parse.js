const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const PLATFORM_LABELS = {
  xhs: '小红书',
  douyin: '抖音',
  weibo: '微博',
  x: 'X',
  ins: 'Instagram',
  kuaishou: '快手',
  bilibili: '哔哩哔哩',
  tiktok: 'TikTok',
  youtube: 'YouTube'
}

function platformLabel(value) {
  const key = String(value || '')
  if (PLATFORM_LABELS[key]) return PLATFORM_LABELS[key]
  return key ? key.toUpperCase() : '链接'
}

Page({
  data: {
    themeClass: 'theme-light',
    bindings: [],
    bindingNames: [],
    bindingIndex: -1,
    bindingId: 0,
    text: '',
    parsing: false,
    storing: false,
    notes: []
  },

  onLoad() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    this.loadBindings()
  },

  loadBindings() {
    request('/admin/bindings')
      .then((data) => {
        const items = (data && data.items) || []
        const bindings = items.map((item) => ({
          id: Number(item.id || 0),
          name: item.album_name || item.albumName || `相册 ${item.id}`,
          platform: item.platform || ''
        }))
        this.setData({
          bindings,
          bindingNames: bindings.map((item) => item.name),
          bindingIndex: bindings.length ? 0 : -1,
          bindingId: bindings.length ? bindings[0].id : 0,
          bindingName: bindings.length ? bindings[0].name : ''
        })
      })
      .catch((error) => {
        wx.showToast({ title: error.message || '相册读取失败', icon: 'none' })
      })
  },

  onBindingChange(event) {
    const index = Number(event.detail.value)
    const binding = this.data.bindings[index]
    if (!binding) return
    this.setData({ bindingIndex: index, bindingId: binding.id, bindingName: binding.name, notes: [] })
  },

  onTextInput(event) {
    this.setData({ text: event.detail.value })
  },

  pasteFromClipboard() {
    wx.getClipboardData({
      success: (res) => {
        const text = String((res && res.data) || '').trim()
        if (!text) {
          wx.showToast({ title: '剪贴板是空的', icon: 'none' })
          return
        }
        this.setData({ text })
      }
    })
  },

  clearText() {
    this.setData({ text: '', notes: [] })
  },

  parse() {
    const bindingId = Number(this.data.bindingId || 0)
    const text = String(this.data.text || '').trim()
    if (!bindingId) {
      wx.showToast({ title: '请先选择相册', icon: 'none' })
      return
    }
    if (!text) {
      wx.showToast({ title: '请粘贴分享链接', icon: 'none' })
      return
    }
    this.setData({ parsing: true })
    request(`/admin/bindings/${bindingId}/parse/preview`, { method: 'POST', data: { text } })
      .then((data) => {
        const notes = ((data && data.notes) || []).map((note, index) => ({
          key: `n-${index}`,
          url: note.url,
          title: note.title || '未命名内容',
          author: note.author || '',
          cover: note.cover || '',
          platform: platformLabel(note.platform),
          media: note.media || [],
          count: Number(note.count || 0),
          checked: true
        }))
        this.setData({ notes, parsing: false })
        if (!notes.length) {
          wx.showToast({ title: '没有解析到内容', icon: 'none' })
        }
      })
      .catch((error) => {
        this.setData({ parsing: false })
        wx.showToast({ title: error.message || '解析失败', icon: 'none' })
      })
  },

  toggleNote(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    const notes = this.data.notes || []
    const note = notes[index]
    if (!note) return
    note.checked = !note.checked
    this.setData({ notes })
  },

  store() {
    const bindingId = Number(this.data.bindingId || 0)
    const selected = (this.data.notes || []).filter((note) => note.checked)
    if (!bindingId) return
    if (!selected.length) {
      wx.showToast({ title: '请选择要入库的内容', icon: 'none' })
      return
    }
    this.setData({ storing: true })
    wx.showLoading({ title: '入库中', mask: true })
    let uploaded = 0
    let failed = 0
    const next = (index) => {
      if (index >= selected.length) {
        wx.hideLoading()
        this.setData({ storing: false })
        wx.showModal({
          title: '解析完成',
          content: `成功入库 ${uploaded} 项，失败 ${failed} 项`,
          showCancel: false,
          confirmText: '知道了'
        })
        return
      }
      const note = selected[index]
      request(`/admin/bindings/${bindingId}/parse/store`, {
        method: 'POST',
        data: { url: note.url, indexes: [] }
      })
        .then((data) => {
          uploaded += Number((data && data.uploaded) || 0)
          failed += Number((data && data.failed) || 0)
        })
        .catch(() => {
          failed += 1
        })
        .then(() => next(index + 1))
    }
    next(0)
  }
})
