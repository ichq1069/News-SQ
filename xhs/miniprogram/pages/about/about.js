const config = require('../../config')
const theme = require('../../utils/theme')
const feedback = require('../../utils/feedback')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.resolve() === 'dark' ? 'theme-dark' : 'theme-light',
    version: config.version || '2.2.0'
  },

  openFeedback() {
    wx.showModal({
      title: '意见反馈',
      editable: true,
      placeholderText: '请描述遇到的问题或建议',
      confirmText: '提交',
      success: (res) => {
        if (!res || !res.confirm) return
        const content = String(res.content || '').trim()
        if (!content) {
          wx.showToast({ title: '请输入反馈内容', icon: 'none' })
          return
        }
        wx.showLoading({ title: '提交中' })
        feedback.submitManual(content).then((result) => {
          wx.hideLoading()
          if (result && result.ok) wx.showToast({ title: '已收到反馈', icon: 'none' })
          else wx.showToast({ title: '提交失败，请稍后重试', icon: 'none' })
        })
      }
    })
  },

  openPrivacy() {
    if (!wx.openPrivacyContract) {
      wx.showToast({ title: '当前微信版本不支持', icon: 'none' })
      return
    }
    wx.openPrivacyContract({
      fail: () => wx.showToast({ title: '隐私协议打开失败', icon: 'none' })
    })
  },

  copyHomePath() {
    wx.setClipboardData({
      data: '/pages/index/index',
      success: () => wx.showToast({ title: '路径已复制', icon: 'none' })
    })
  },

  onShareAppMessage() {
    return { title: '关于相册小程序', path: '/pages/about/about' }
  }
})
