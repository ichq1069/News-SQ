const { request } = require('../../utils/api')
const reviewer = require('../../utils/reviewer')
const theme = require('../../utils/theme')
const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.initialClass(),
    imageId: '',
    albumId: '',
    loading: false,
    result: null,
    sources: [],
    error: ''
  },

  onImageInput(e) {
    this.setData({ imageId: e.detail.value })
  },

  onAlbumInput(e) {
    this.setData({ albumId: e.detail.value })
  },

  pasteImageId() {
    wx.getClipboardData({
      success: (res) => {
        const value = String((res && res.data) || '').trim()
        if (value) this.setData({ imageId: value })
      }
    })
  },

  query() {
    const imageId = String(this.data.imageId || '').trim()
    if (!imageId) {
      wx.showToast({ title: '请输入图片 ID', icon: 'none' })
      return
    }
    const albumId = String(this.data.albumId || '').trim()
    this.setData({ loading: true, error: '' })
    reviewer
      .isReviewer()
      .then((ok) => {
        if (!ok) {
          this.setData({ loading: false, result: null, sources: [], error: '当前账号无审核权限' })
          return null
        }
        return request('/admin/download-lookup', { data: { image_id: imageId, album_id: albumId } })
      })
      .then((data) => {
        if (!data) return
        if (data.found === false) {
          this.setData({
            result: null,
            sources: [],
            error: (data && data.message) || '未找到该图片的下载信息'
          })
          return
        }
        this.setData({
          result: data,
          sources: Array.isArray(data.sources) ? data.sources : [],
          error: ''
        })
      })
      .catch((err) => {
        this.setData({ result: null, sources: [], error: (err && err.message) || '查询失败' })
      })
      .then(() => this.setData({ loading: false }))
  },

  copyValue(e) {
    const value = String(e.currentTarget.dataset.value || '')
    if (!value) return
    wx.setClipboardData({ data: value })
  },

  copySource(e) {
    const url = String(e.currentTarget.dataset.url || '')
    if (!url) return
    wx.setClipboardData({ data: url })
  },

  previewSource(e) {
    const url = String(e.currentTarget.dataset.url || '')
    if (!url) return
    wx.previewImage({ urls: [url], current: url })
  }
})
