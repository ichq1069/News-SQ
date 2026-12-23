const { request } = require('../../utils/api')
const reviewer = require('../../utils/reviewer')
const theme = require('../../utils/theme')

const STATUS_TEXT = {
  pending: '待审核',
  approved: '已通过',
  rejected: '未通过'
}

function formatTime(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function itemKey(item) {
  return `${item.album_id || ''}/${item.image_id || ''}`
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    loading: true,
    error: '',
    items: [],
    pending: 0,
    admin: false,
    adminLoading: false,
    adminError: '',
    adminItems: [],
    adminStatus: 'pending',
    adminTotal: 0,
    reviewing: '',
    busyKey: '',
    themeClass: theme.initialClass(),
    adminStats: { pending: 0, approved: 0, rejected: 0 },
    albumFilterOptions: ['全部相册'],
    albumFilterIds: [''],
    albumFilterIndex: 0,
    albumFilterName: '全部相册',
    filterKeyword: '',
    filterDateFrom: '',
    filterDateTo: '',
    filterOpen: false,
    selection: {},
    selectedCount: 0,
    batching: false,
    dupStatus: 'pending',
    dupItems: [],
    dupTotal: 0,
    dupPage: 1,
    dupLoading: false,
    dupError: '',
    dupBusy: ''
  },

  onShow() {
    this.setData({ themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light' })
    this.loadMine()
    this.loadAdminArea()
  },

  onPullDownRefresh() {
    const done = () => wx.stopPullDownRefresh()
    Promise.all([this.loadMine(), this.loadAdminArea()]).then(done, done)
  },

  // 普通用户只看自己的上传进度；仅审核员加载审核队列/统计/重复素材
  loadAdminArea() {
    return reviewer
      .isReviewer()
      .then((ok) => {
        if (!ok) {
          this.setData({
            admin: false,
            adminLoading: false,
            adminError: '',
            adminItems: [],
            adminTotal: 0,
            adminStats: { pending: 0, approved: 0, rejected: 0 },
            albumFilterOptions: ['全部相册'],
            albumFilterIds: [''],
            albumFilterIndex: 0,
            albumFilterName: '全部相册',
            selection: {},
            selectedCount: 0,
            dupItems: [],
            dupTotal: 0,
            dupError: ''
          })
          return null
        }
        return this.loadAdmin()
          .then(() => this.loadStats())
          .then(() => this.loadDuplicates())
      })
      .catch(() => {
        this.setData({ admin: false, adminLoading: false })
      })
  },

  loadMine() {
    this.setData({ loading: true, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        return request('/uploads', { data: { limit: 50 } })
      })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          id: item.id,
          key: `${item.album_id || ''}${item.image_id || item.id || ''}`,
          album_name: item.album_name || item.album_id || '相册',
          filename: item.filename || '图片',
          thumb: item.thumb || '',
          statusText: STATUS_TEXT[item.status] || item.status,
          status: item.status,
          reason: item.reason || '',
          created_text: formatTime(item.created_at),
          reviewed_text: formatTime(item.reviewed_at)
        }))
        this.setData({
          items,
          pending: Number(data.pending || 0),
          loading: false
        })
      })
      .catch((error) => {
        this.setData({ loading: false, error: error.message || '加载失败' })
      })
  },

  loadStats() {
    return Promise.resolve()
      .then(() => {
        if (!this.data.admin) return null
        return request('/admin/reviews/stats')
      })
      .then((data) => {
        if (!data) return
        this.setData({
          adminStats: {
            pending: Number(data.pending || 0),
            approved: Number(data.approved || 0),
            rejected: Number(data.rejected || 0)
          }
        })
      })
      .catch(() => {})
  },

  loadAdmin() {
    this.setData({ adminLoading: true, adminError: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) {
          throw new Error(getApp().globalData.loginError || '登录失败')
        }
        const params = { status: this.data.adminStatus, limit: 20 }
        const albumId = this.data.albumFilterIds[this.data.albumFilterIndex] || ''
        if (albumId) params.album_id = albumId
        if (this.data.filterKeyword) params.keyword = this.data.filterKeyword
        if (this.data.filterDateFrom) params.date_from = this.data.filterDateFrom
        if (this.data.filterDateTo) params.date_to = this.data.filterDateTo
        return request('/admin/reviews', { data: params })
      })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          ...item,
          key: itemKey(item),
          selected: false
        }))
        const nameById = {}
        this.data.albumFilterIds.forEach((id, i) => {
          if (id) nameById[id] = this.data.albumFilterOptions[i]
        })
        ;(data.albums || []).forEach((album) => {
          if (album.id) nameById[album.id] = album.name || album.id
        })
        const albums = [{ id: '', name: '全部相册' }].concat(
          Object.keys(nameById).map((id) => ({ id, name: nameById[id] }))
        )
        const currentId = this.data.albumFilterIds[this.data.albumFilterIndex] || ''
        let index = 0
        albums.forEach((album, i) => {
          if (album.id === currentId) index = i
        })
        this.setData({
          admin: true,
          adminItems: items,
          adminTotal: Number(data.total || items.length),
          adminLoading: false,
          albumFilterOptions: albums.map((album) => album.name),
          albumFilterIds: albums.map((album) => album.id),
          albumFilterIndex: index,
          albumFilterName: albums[index] ? albums[index].name : '全部相册',
          selection: {},
          selectedCount: 0
        })
      })
      .catch((error) => {
        const message = (error && error.message) || '审核队列加载失败'
        const denied = message.indexOf('权限') >= 0
        this.setData({
          admin: denied ? false : this.data.admin,
          adminItems: denied ? [] : this.data.adminItems,
          adminLoading: false,
          adminError: message
        })
      })
  },

  loadDuplicates(reset) {
    if (!this.data.admin) return Promise.resolve()
    const first = reset !== false
    if (!first && this.data.dupItems.length >= this.data.dupTotal) return Promise.resolve()
    const page = first ? 1 : this.data.dupPage + 1
    this.setData({ dupLoading: true, dupError: '' })
    return request('/admin/duplicate-uploads', {
      data: { status: this.data.dupStatus, page: page, limit: 20 }
    })
      .then((data) => {
        const items = (data.items || []).map((item) => ({
          id: String(item.id || ''),
          name: item.name || item.filename || '重复素材',
          album: item.album || item.target_album || '',
          md5: item.md5 || '',
          thumb: item.thumb || item.url || '',
          url: item.url || item.thumb || '',
          created_text: formatTime(item.createdAt || item.created_at || '')
        }))
        this.setData({
          dupItems: first ? items : this.data.dupItems.concat(items),
          dupTotal: Number((data && data.total) || items.length),
          dupPage: page,
          dupLoading: false
        })
      })
      .catch((error) => {
        const message = (error && error.message) || '重复素材加载失败'
        this.setData({
          dupLoading: false,
          dupError: message,
          dupItems: first ? [] : this.data.dupItems
        })
      })
  },

  loadMoreDuplicates() {
    this.loadDuplicates(false)
  },

  switchDupStatus(event) {
    const status = event.currentTarget.dataset.status
    if (!status || status === this.data.dupStatus) return
    this.setData({ dupStatus: status })
    this.loadDuplicates()
  },

  previewDuplicate(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const urls = this.data.dupItems.map((item) => item.url || item.thumb).filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
  },

  decideDuplicate(event) {
    const id = event.currentTarget.dataset.id
    const action = event.currentTarget.dataset.action
    if (!id || !action || this.data.dupBusy) return
    const label = action === 'join' ? '加入相册' : '忽略'
    wx.showModal({
      title: `重复素材 · ${label}`,
      content: action === 'join' ? '确认将该素材加入目标相册？' : '确认忽略该重复素材？',
      success: (res) => {
        if (!res.confirm) return
        this.setData({ dupBusy: id })
        request(`/admin/duplicate-uploads/${id}/decision`, {
          method: 'POST',
          data: { action }
        })
          .then(() => {
            wx.showToast({ title: `已${label}`, icon: 'none' })
            this.setData({
              dupItems: this.data.dupItems.filter((item) => item.id !== id),
              dupTotal: Math.max(0, this.data.dupTotal - 1)
            })
            this.loadDuplicates()
          })
          .catch((error) => {
            wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
          })
          .then(() => this.setData({ dupBusy: '' }))
      }
    })
  },

  switchAdminStatus(event) {
    const status = event.currentTarget.dataset.status
    if (!status || status === this.data.adminStatus) return
    this.setData({ adminStatus: status, selection: {}, selectedCount: 0 })
    this.loadAdmin()
  },

  toggleFilter() {
    this.setData({ filterOpen: !this.data.filterOpen })
  },

  onKeywordInput(event) {
    this.setData({ filterKeyword: event.detail.value })
  },

  onKeywordConfirm() {
    this.loadAdmin()
  },

  clearKeyword() {
    this.setData({ filterKeyword: '' })
    this.loadAdmin()
  },

  onAlbumChange(event) {
    const index = Number(event.detail.value || 0)
    this.setData({
      albumFilterIndex: index,
      albumFilterName: this.data.albumFilterOptions[index] || '全部相册'
    })
    this.loadAdmin()
  },

  onDateFromChange(event) {
    this.setData({ filterDateFrom: event.detail.value })
    this.loadAdmin()
  },

  onDateToChange(event) {
    this.setData({ filterDateTo: event.detail.value })
    this.loadAdmin()
  },

  clearFilters() {
    this.setData({
      filterKeyword: '',
      filterDateFrom: '',
      filterDateTo: '',
      albumFilterIndex: 0,
      albumFilterName: '全部相册'
    })
    this.loadAdmin()
  },

  toggleSelect(event) {
    const item = event.currentTarget.dataset.item
    if (!item || !item.image_id) return
    const key = itemKey(item)
    const selection = Object.assign({}, this.data.selection)
    const on = !selection[key]
    if (on) {
      selection[key] = { album_id: item.album_id, image_id: item.image_id, name: item.name }
    } else {
      delete selection[key]
    }
    const adminItems = this.data.adminItems.map((row) => {
      if (itemKey(row) !== key) return row
      return Object.assign({}, row, { selected: on })
    })
    this.setData({ selection, adminItems, selectedCount: Object.keys(selection).length })
  },

  selectAll() {
    const selection = {}
    const adminItems = this.data.adminItems.map((item) => {
      if (!item.image_id) return item
      selection[itemKey(item)] = {
        album_id: item.album_id,
        image_id: item.image_id,
        name: item.name
      }
      return Object.assign({}, item, { selected: true })
    })
    this.setData({ selection, adminItems, selectedCount: Object.keys(selection).length })
  },

  clearSelection() {
    const adminItems = this.data.adminItems.map((item) => Object.assign({}, item, { selected: false }))
    this.setData({ selection: {}, adminItems, selectedCount: 0 })
  },

  selectedItems() {
    return Object.keys(this.data.selection).map((key) => this.data.selection[key])
  },

  batchApprove() {
    if (!this.data.selectedCount || this.data.batching) return
    wx.showModal({
      title: '批量通过',
      content: `确认通过选中的 ${this.data.selectedCount} 张图片？`,
      success: (res) => {
        if (res.confirm) this.runBatch('approve', '')
      }
    })
  },

  batchReject() {
    if (!this.data.selectedCount || this.data.batching) return
    wx.showModal({
      title: '批量拒绝',
      editable: true,
      placeholderText: '可填写拒绝原因（选填）',
      success: (res) => {
        if (res.confirm) this.runBatch('reject', res.content || '')
      }
    })
  },

  runBatch(action, reason) {
    const items = this.selectedItems()
    if (!items.length) return
    this.setData({ batching: true })
    request('/admin/reviews/batch', {
      method: 'POST',
      data: { items, action, reason }
    })
      .then((data) => {
        const success = Number((data && data.success) || 0)
        const failed = (data && data.failed) || []
        wx.showToast({
          title: failed.length ? `成功 ${success}，失败 ${failed.length}` : `已处理 ${success} 张`,
          icon: 'none'
        })
        this.setData({ selection: {}, selectedCount: 0 })
        this.loadAdmin()
        this.loadStats()
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '批量操作失败', icon: 'none' })
      })
      .then(() => this.setData({ batching: false }))
  },

  previewMine(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const urls = this.data.items.map((item) => item.thumb).filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
  },

  previewAdmin(event) {
    const url = event.currentTarget.dataset.url
    if (!url) return
    const urls = this.data.adminItems.map((item) => item.url || item.thumb).filter(Boolean)
    wx.previewImage({ current: url, urls: urls.length ? urls : [url] })
  },

  approve(event) {
    const item = event.currentTarget.dataset.item
    if (!item || this.data.reviewing) return
    wx.showModal({
      title: '通过审核',
      content: `确认通过「${item.name || '该图片'}」？`,
      success: (res) => {
        if (res.confirm) this.submitReview(item, 'approve', '')
      }
    })
  },

  reject(event) {
    const item = event.currentTarget.dataset.item
    if (!item || this.data.reviewing) return
    wx.showModal({
      title: '拒绝原因',
      editable: true,
      placeholderText: '可填写拒绝原因（选填）',
      success: (res) => {
        if (res.confirm) this.submitReview(item, 'reject', res.content || '')
      }
    })
  },

  submitReview(item, action, reason) {
    const key = `${item.album_id}/${item.image_id}`
    this.setData({ reviewing: key, busyKey: key })
    request(`/admin/reviews/${item.album_id}/${item.image_id}`, {
      method: 'POST',
      data: { action, reason }
    })
      .then(() => {
        wx.showToast({ title: action === 'approve' ? '已通过' : '已拒绝', icon: 'none' })
        if (this.data.adminStatus === 'pending') {
          const items = this.data.adminItems.filter((row) => {
            return !(row.album_id === item.album_id && row.image_id === item.image_id)
          })
          const selection = Object.assign({}, this.data.selection)
          delete selection[key]
          this.setData({
            adminItems: items,
            adminTotal: Math.max(0, this.data.adminTotal - 1),
            selection,
            selectedCount: Object.keys(selection).length
          })
        }
        this.loadAdmin()
        this.loadStats()
      })
      .catch((error) => {
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
      })
      .then(() => this.setData({ reviewing: '', busyKey: '' }))
  }
})
