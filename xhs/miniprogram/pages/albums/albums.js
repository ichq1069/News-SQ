const prefetch = require('../../utils/prefetch')
const theme = require('../../utils/theme')
const { fetchTasks } = require('../../utils/api')

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

const TASK_PROGRESS_IDS = ['browse', 'view_images', 'album_seconds']

Page({
  behaviors: [uiThemeBehavior],
  data: {
    loading: true,
    error: '',
    albums: [],
    taskItems: [],
    statusBarHeight: 20,
    themeClass: theme.initialClass()
  },

  onLoad() {
    let statusBarHeight = 20
    try {
      const info = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
      statusBarHeight = (info && info.statusBarHeight) || 20
    } catch (error) {
      statusBarHeight = 20
    }
    this.setData({ statusBarHeight })
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    this.load({ silent: this.data.albums.length > 0 })
    this.loadTaskProgress()
  },

  onPullDownRefresh() {
    this.load({ pull: true, force: true })
  },

  load(options) {
    const opts = options || {}
    const cached = prefetch.peekAlbums()
    if (cached && !opts.pull) {
      this.setData({ albums: this.decorate(cached.albums), loading: false, error: '' })
    } else if (!opts.silent) {
      this.setData({ loading: true, error: '' })
    }
    prefetch.fetchAlbums(!!opts.force)
      .then((result) => {
        const albums = (result && result.albums) || []
        this.setData({
          albums: this.decorate(albums),
          loading: false,
          error: ''
        })
        prefetch.prefetchAccesses(albums)
        if (opts.pull) wx.stopPullDownRefresh()
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
        if (opts.pull) wx.stopPullDownRefresh()
      })
  },

  decorate(albums) {
    return (albums || []).map((album, index) => Object.assign({}, album, {
      no: index + 1 < 10 ? `0${index + 1}` : String(index + 1)
    }))
  },

  retry() {
    this.load()
  },

  // 拉取任务中心进度，展示浏览/图片/停留三类任务的完成情况
  loadTaskProgress() {
    fetchTasks()
      .then((data) => {
        const tasks = (data && data.tasks) || []
        const items = []
        for (let i = 0; i < tasks.length; i += 1) {
          const task = tasks[i]
          if (TASK_PROGRESS_IDS.indexOf(task.id) < 0) continue
          items.push({
            id: task.id,
            title: task.title,
            progress: Number(task.progress || 0),
            limit: Number(task.limit || 0),
            percent: Number(task.percent || 0),
            done: Boolean(task.done)
          })
        }
        this.setData({ taskItems: items })
      })
      .catch(() => null)
  },

  goTasks() {
    wx.navigateTo({ url: '/pages/tasks/tasks' })
  },

  goBack() {
    const pages = getCurrentPages()
    if (pages && pages.length > 1) {
      wx.navigateBack()
      return
    }
    wx.switchTab({ url: '/pages/index/index' })
  },

  openAlbum(event) {
    const item = event.currentTarget.dataset.item
    if (!item) return
    if (item.unlocked) {
      const scene = (getApp().globalData && getApp().globalData.entryScene) || ''
      prefetch.prefetchAccess(item.id).catch(() => null)
      prefetch.prefetchAlbumFirstPage(item.id, scene).catch(() => null)
      wx.navigateTo({ url: `/pages/album/album?bindingId=${item.id}&name=${encodeURIComponent(item.album_name || '')}` })
      return
    }
    wx.navigateTo({ url: `/pages/unlock/unlock?bindingId=${item.id}&name=${encodeURIComponent(item.album_name || '')}` })
  },

  onShareAppMessage() {
    return { title: '全部相册', path: '/pages/albums/albums' }
  },

  onShareTimeline() {
    return { title: '全部相册', query: '' }
  }
})
