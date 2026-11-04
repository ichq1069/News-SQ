const { request } = require('../../utils/api')
const { appId } = require('../../config')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    noteId: 0,
    note: null,
    loading: true,
    error: ''
  },

  onLoad(query) {
    const noteId = Number(query.id || 0)
    const title = decodeURIComponent(query.title || '')
    this.setData({ noteId })
    if (title) wx.setNavigationBarTitle({ title })
    this.load()
  },

  load() {
    if (!this.data.noteId) {
      this.setData({ loading: false, error: '缺少笔记 ID' })
      return Promise.resolve()
    }
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request(`/notes/${this.data.noteId}`, { data: { app_id: appId } })
      })
      .then((note) => {
        this.setData({ note, loading: false })
        if (note && note.title) {
          wx.setNavigationBarTitle({ title: note.title })
        }
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '加载失败' })
      })
  },

  preview(event) {
    const current = event.currentTarget.dataset.url
    const note = this.data.note
    const urls = note && note.images ? note.images.map((item) => item.url) : []
    if (!current || !urls.length) return
    wx.previewImage({ current, urls })
  },

  openSource() {
    const note = this.data.note
    if (!note || !note.note_url) return
    wx.setClipboardData({
      data: note.note_url,
      success: () => wx.showToast({ title: '原文链接已复制', icon: 'none' })
    })
  },

  onShareAppMessage() {
    const note = this.data.note || {}
    return {
      title: note.title || '笔记详情',
      path: `/pages/note/note?id=${this.data.noteId}`
    }
  }
})
