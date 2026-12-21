const api = require('../../utils/api')

const sessionShown = {}
const LEVEL_TEXT = { info: '通知', success: '恭喜', warning: '重要' }

Component({
  properties: {
    bindingId: { type: Number, value: 0 }
  },

  data: {
    visible: false,
    notice: null,
    levelText: '通知'
  },

  lifetimes: {
    attached() {
      this.schedule()
    }
  },

  observers: {
    bindingId(value) {
      if (Number(value || 0)) this.load()
    }
  },

  methods: {
    stop() {},

    schedule() {
      const app = getApp()
      const ready = app && app.whenReady ? app.whenReady() : Promise.resolve()
      Promise.resolve(ready)
        .then(() => this.load())
        .catch(() => {})
    },

    load() {
      const bindingId = Number(this.data.bindingId || 0)
      api
        .fetchNoticePopup(bindingId || undefined)
        .then((res) => {
          const items = (res && res.items) || []
          const next = items.find((item) => item && !sessionShown[item.id])
          if (!next) return
          sessionShown[next.id] = true
          this.setData({
            notice: next,
            visible: true,
            levelText: LEVEL_TEXT[next.level] || LEVEL_TEXT.info
          })
        })
        .catch(() => {})
    },

    close() {
      const notice = this.data.notice
      this.setData({ visible: false, notice: null })
      if (notice) api.dismissNotice(notice.id).catch(() => {})
    },

    confirm() {
      const notice = this.data.notice
      if (!notice) return
      api.readNotice(notice.id).catch(() => {})
      api.dismissNotice(notice.id).catch(() => {})
      this.setData({ visible: false, notice: null })
      this.jump(notice)
    },

    jump(notice) {
      const type = notice.action_type
      if (type === 'album' && notice.action_value) {
        wx.navigateTo({ url: `/pages/album/album?bindingId=${notice.action_value}` })
        return
      }
      if (type === 'url' && notice.action_value) {
        wx.navigateTo({ url: `/pages/webview/webview?url=${encodeURIComponent(notice.action_value)}` })
        return
      }
      if (type === 'inbox') {
        wx.navigateTo({ url: '/pages/notices/notices' })
        return
      }
      if (type === 'pickup') {
        wx.navigateTo({ url: '/pages/pickup/pickup' })
      }
    }
  }
})
