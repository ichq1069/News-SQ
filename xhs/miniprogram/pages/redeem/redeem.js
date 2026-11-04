const { request } = require('../../utils/api')
const { appId } = require('../../config')
const theme = require('../../utils/theme')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    code: '',
    busy: false,
    result: ''
  },

  onInput(event) {
    this.setData({ code: String((event.detail && event.detail.value) || '') })
  },

  submit() {
    const code = String(this.data.code || '').trim()
    if (!code) {
      wx.showToast({ title: '请输入兑换码', icon: 'none' })
      return
    }
    if (this.data.busy) return
    this.setData({ busy: true })
    request('/groups/redeem', { method: 'POST', data: { app_id: appId, code } })
      .then((result) => {
        this.setData({
          busy: false,
          result: result.already_member
            ? `你已在「${result.group_name}」中`
            : `已加入「${result.group_name}」`
        })
        wx.showToast({ title: '兑换成功', icon: 'success' })
      })
      .catch((error) => {
        this.setData({ busy: false })
        wx.showToast({ title: (error && error.message) || '兑换失败', icon: 'none' })
      })
  },

  scan() {
    wx.scanCode({
      onlyFromCamera: false,
      success: (res) => {
        const value = String((res && res.result) || '')
        const match = value.match(/[A-Z0-9]{8}/)
        this.setData({ code: match ? match[0] : value })
      }
    })
  }
})
