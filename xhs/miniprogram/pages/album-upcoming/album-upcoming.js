const { request } = require('../../utils/api')
const theme = require('../../utils/theme')

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六']

function pad(value) {
  return value < 10 ? `0${value}` : String(value)
}

function dayKeyOf(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function labelOf(day, today) {
  const parts = String(day || '').split('-')
  if (parts.length !== 3) return day
  const date = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
  if (Number.isNaN(date.getTime())) return day
  if (day === today) return '今天'
  const todayParts = String(today || '').split('-')
  if (todayParts.length === 3) {
    const base = new Date(Number(todayParts[0]), Number(todayParts[1]) - 1, Number(todayParts[2]))
    const delta = Math.round((date.getTime() - base.getTime()) / 86400000)
    if (delta === 1) return '明天'
    if (delta === 2) return '后天'
    if (delta > 2) return `周${WEEKDAYS[date.getDay()]}`
  }
  return `${date.getMonth() + 1}月${date.getDate()}日`
}

function stampText(value) {
  if (!value) return ''
  const text = String(value).replace('T', ' ')
  return text.slice(0, 16)
}

const uiThemeBehavior = require('../../utils/ui-theme-behavior')

Page({
  behaviors: [uiThemeBehavior],
  data: {
    themeClass: theme.initialClass(),
    bindingId: 0,
    albumName: '',
    loading: true,
    error: '',
    today: '',
    days: [],
    activeIndex: 0,
    activeDay: '',
    activeLabel: '',
    activeCount: 0,
    activeItems: [],
    selection: {},
    selectedCount: 0,
    allSelected: false,
    busy: false,
    laterCount: 0,
    scheduleOpen: false,
    scheduleOptions: [],
    scheduleBusy: false,
    maxDay: '',
    snackbarVisible: false,
    snackbarMessage: ''
  },

  onLoad(options) {
    const bindingId = Number((options && options.bindingId) || 0)
    const albumName = decodeURIComponent((options && options.name) || '')
    this.setData({ bindingId, albumName })
    wx.setNavigationBarTitle({ title: '未来内容' })
  },

  onShow() {
    this.setData({
      themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
    })
    if (!this.data.days.length) this.load()
  },

  onPullDownRefresh() {
    this.load().then(
      () => wx.stopPullDownRefresh(),
      () => wx.stopPullDownRefresh()
    )
  },

  load() {
    const bindingId = this.data.bindingId
    if (!bindingId) {
      this.setData({ loading: false, error: '缺少相册参数' })
      return Promise.resolve()
    }
    this.setData({ loading: !this.data.days.length, error: '' })
    return getApp()
      .whenReady()
      .then((loginResult) => {
        if (!loginResult) throw new Error(getApp().globalData.loginError || '登录失败')
        return request(`/admin/bindings/${bindingId}/upcoming`, { data: { days: 7 } })
      })
      .then((data) => {
        const today = data.today || dayKeyOf(new Date())
        const days = (data.days || []).map((group) => ({
          day: group.day,
          label: group.label || labelOf(group.day, today),
          full: labelOf(group.day, today),
          count: Number(group.count || 0),
          items: (group.items || []).map((item) => ({
            id: item.id,
            thumb: item.thumb || item.url,
            url: item.url,
            media_type: item.media_type,
            filename: item.filename || '',
            created_text: stampText(item.created_at),
            scheduled: !!item.scheduled,
            selected: false
          }))
        }))
        const intermediate = data.intermediate || {}
        const midItems = (intermediate.items || []).map((item) => {
          const scheduledDay = item.scheduled_day || ''
          const parts = scheduledDay.split('-')
          return {
            id: item.id,
            db_id: item.db_id,
            mid: true,
            thumb: item.thumb || item.url,
            url: item.url,
            media_type: item.media_type,
            filename: '',
            created_text: stampText(item.created_at),
            scheduled: !!scheduledDay,
            scheduled_text: parts.length === 3 ? `${Number(parts[1])}月${Number(parts[2])}日` : '已排期',
            selected: false
          }
        })
        if (midItems.length) {
          days.push({
            day: '__intermediate__',
            label: '中间库',
            full: '中间库',
            count: midItems.length,
            items: midItems
          })
        }
        let activeIndex = this.data.activeIndex
        if (activeIndex >= days.length) activeIndex = 0
        const active = days[activeIndex] || { day: '', label: '', count: 0, items: [] }
        this.setData({
          today,
          days,
          activeIndex,
          activeDay: active.day || '',
          activeLabel: active.full || active.label || '',
          activeCount: active.count,
          activeItems: active.items,
          laterCount: Number(data.later_count || 0),
          loading: false,
          selection: {},
          selectedCount: 0,
          allSelected: false,
          albumName: this.data.albumName || data.album_name || ''
        })
      })
      .catch((error) => {
        this.setData({ loading: false, error: (error && error.message) || '加载失败' })
      })
  },

  switchDay(event) {
    const index = Number(event.currentTarget.dataset.index || 0)
    if (index === this.data.activeIndex) return
    const active = this.data.days[index]
    if (!active) return
    const selection = this.data.selection
    const activeItems = (active.items || []).map((item) => Object.assign({}, item, {
      selected: !!selection[item.id]
    }))
    this.setData({
      activeIndex: index,
      activeDay: active.day || '',
      activeLabel: active.full || active.label || '',
      activeCount: active.count,
      activeItems,
      allSelected: activeItems.length > 0 && activeItems.every((row) => !!selection[row.id])
    })
  },

  toggleItem(event) {
    const dayIndex = Number(event.currentTarget.dataset.day || 0)
    const itemIndex = Number(event.currentTarget.dataset.index || 0)
    const group = this.data.days[dayIndex]
    if (!group) return
    const item = group.items[itemIndex]
    if (!item) return
    const on = !item.selected
    const selection = Object.assign({}, this.data.selection)
    if (on) selection[item.id] = true
    else delete selection[item.id]
    const patch = {
      selection,
      selectedCount: Object.keys(selection).length,
      [`activeItems[${itemIndex}].selected`]: on,
      [`days[${dayIndex}].items[${itemIndex}].selected`]: on
    }
    patch.allSelected = group.items.length > 0 && group.items.every((row) => !!selection[row.id])
    this.setData(patch)
  },

  toggleAll() {
    const dayIndex = this.data.activeIndex
    const group = this.data.days[dayIndex]
    if (!group || !group.items.length) return
    const selectAll = !this.data.allSelected
    const selection = {}
    const patch = {
      selection,
      allSelected: selectAll,
      selectedCount: selectAll ? group.items.length : 0
    }
    group.items.forEach((item, index) => {
      if (selectAll) selection[item.id] = true
      patch[`days[${dayIndex}].items[${index}].selected`] = selectAll
      patch[`activeItems[${index}].selected`] = selectAll
    })
    this.setData(patch)
  },

  previewItem(event) {
    const dayIndex = Number(event.currentTarget.dataset.day || 0)
    const itemIndex = Number(event.currentTarget.dataset.index || 0)
    const group = this.data.days[dayIndex]
    if (!group) return
    const item = group.items[itemIndex]
    if (!item) return
    if (item.media_type === 'video') {
      wx.previewMedia({ sources: [{ url: item.url, type: 'video' }], current: 0 })
      return
    }
    const urls = group.items.filter((row) => row.media_type !== 'video' && row.url).map((row) => row.url)
    wx.previewImage({ current: item.url, urls: urls.length ? urls : [item.url] })
  },

  selectedIds() {
    const selection = this.data.selection
    return Object.keys(selection).filter((id) => /^[0-9a-fA-F]{24}$/.test(id))
  },

  selectedIntermediateIds() {
    const selection = this.data.selection
    return Object.keys(selection)
      .filter((id) => /^mid:[0-9]+$/.test(id))
      .map((id) => Number(id.slice(4)))
  },

  deleteSelected() {
    const ids = this.selectedIds()
    const midIds = this.selectedIntermediateIds()
    const total = ids.length + midIds.length
    if (!total) {
      wx.showToast({ title: '这些图片请在审核页处理', icon: 'none' })
      return
    }
    wx.showModal({
      title: '删除图片',
      content: `确认删除选中的 ${total} 项？删除后不可恢复`,
      confirmText: '删除',
      confirmColor: '#ff444f',
      success: (res) => {
        if (!res.confirm) return
        const tasks = []
        if (ids.length) tasks.push(this.runDelete(ids))
        if (midIds.length) tasks.push(this.runDeleteIntermediate(midIds))
        Promise.all(tasks).then(() => {
          this.setData({
            selection: {},
            selectedCount: 0,
            allSelected: false
          })
          this.load()
        })
      }
    })
  },

  runDelete(ids) {
    wx.showLoading({ title: '删除中', mask: true })
    let cursor = 0
    let failed = 0
    const worker = () => {
      if (cursor >= ids.length) return Promise.resolve()
      const imageId = ids[cursor]
      cursor += 1
      return request(`/admin/bindings/${this.data.bindingId}/images/${imageId}`, {
        method: 'DELETE'
      })
        .catch(() => {
          failed += 1
        })
        .then(worker)
    }
    const workers = []
    for (let i = 0; i < 3; i += 1) workers.push(worker())
    return Promise.all(workers).then(() => {
      wx.hideLoading()
      const done = ids.length - failed
      this.setData({
        snackbarVisible: true,
        snackbarMessage: failed ? `已删除 ${done} 项，${failed} 项失败` : `已删除 ${done} 项`
      })
    })
  },

  runDeleteIntermediate(ids) {
    wx.showLoading({ title: '删除中', mask: true })
    return request(`/admin/bindings/${this.data.bindingId}/intermediate/delete`, {
      method: 'POST',
      data: { ids }
    })
      .then((data) => {
        wx.hideLoading()
        const deleted = Number((data && data.deleted) || 0)
        this.setData({
          snackbarVisible: true,
          snackbarMessage: `已删除中间库 ${deleted} 项`
        })
      })
      .catch((error) => {
        wx.hideLoading()
        wx.showToast({ title: (error && error.message) || '删除失败', icon: 'none' })
      })
  },

  closeSnackbar() {
    this.setData({ snackbarVisible: false })
  },

  openSchedule() {
    if (this.data.busy) return
    if (!this.data.selectedCount) {
      wx.showToast({ title: '请先选择图片', icon: 'none' })
      return
    }
    const today = this.data.today || dayKeyOf(new Date())
    const parts = today.split('-')
    const base = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
    const options = []
    for (let i = 0; i < 10; i += 1) {
      const date = new Date(base.getTime() + i * 86400000)
      const day = dayKeyOf(date)
      options.push({ day, label: labelOf(day, today), short: `${date.getMonth() + 1}/${date.getDate()}` })
    }
    const maxDay = dayKeyOf(new Date(base.getTime() + 60 * 86400000))
    this.setData({ scheduleOpen: true, scheduleOptions: options, maxDay })
  },

  closeSchedule() {
    if (this.data.scheduleBusy) return
    this.setData({ scheduleOpen: false })
  },

  noop() {},

  chooseSchedule(event) {
    const day = event.currentTarget.dataset.day || ''
    if (!day || this.data.scheduleBusy) return
    this.scheduleTo(day)
  },

  chooseCustomDate(event) {
    const day = (event.detail && event.detail.value) || ''
    if (!day || this.data.scheduleBusy) return
    this.scheduleTo(day)
  },

  scheduleTo(day) {
    const ids = this.selectedIds()
    const midIds = this.selectedIntermediateIds()
    if (!ids.length && !midIds.length) {
      this.setData({ scheduleOpen: false })
      wx.showToast({ title: '这些图片请在审核页处理', icon: 'none' })
      return
    }
    this.setData({ scheduleBusy: true })
    const tasks = []
    if (ids.length) {
      tasks.push(request(`/admin/bindings/${this.data.bindingId}/images/schedule`, {
        method: 'POST',
        data: { image_ids: ids, day }
      }))
    }
    if (midIds.length) {
      tasks.push(request(`/admin/bindings/${this.data.bindingId}/intermediate/schedule`, {
        method: 'POST',
        data: { ids: midIds, day }
      }))
    }
    Promise.all(tasks)
      .then((results) => {
        let affected = 0
        results.forEach((data) => {
          affected += Number((data && data.affected) || 0)
        })
        this.setData({ scheduleBusy: false, scheduleOpen: false, selection: {}, selectedCount: 0, allSelected: false })
        wx.showToast({
          title: affected ? `已调整 ${affected} 项` : '已提交调整',
          icon: 'none'
        })
        this.load()
      })
      .catch((error) => {
        this.setData({ scheduleBusy: false })
        wx.showToast({ title: (error && error.message) || '调整失败', icon: 'none' })
      })
  },

  resetSchedule() {
    if (this.data.scheduleBusy) return
    const ids = this.selectedIds()
    const midIds = this.selectedIntermediateIds()
    if (!ids.length && !midIds.length) {
      wx.showToast({ title: '请先选择图片', icon: 'none' })
      return
    }
    this.setData({ scheduleBusy: true })
    const tasks = []
    if (ids.length) {
      tasks.push(request(`/admin/bindings/${this.data.bindingId}/images/schedule`, {
        method: 'POST',
        data: { image_ids: ids, day: '' }
      }))
    }
    if (midIds.length) {
      tasks.push(request(`/admin/bindings/${this.data.bindingId}/intermediate/schedule`, {
        method: 'POST',
        data: { ids: midIds, day: '' }
      }))
    }
    Promise.all(tasks)
      .then(() => {
        this.setData({ scheduleBusy: false, scheduleOpen: false, selection: {}, selectedCount: 0, allSelected: false })
        wx.showToast({ title: '已恢复按上传时间', icon: 'none' })
        this.load()
      })
      .catch((error) => {
        this.setData({ scheduleBusy: false })
        wx.showToast({ title: (error && error.message) || '操作失败', icon: 'none' })
      })
  }
})
