const AD_TYPES = ['banner', 'grid', 'video', 'custom']
const UNIT_ID_RE = /^adunit-[0-9a-zA-Z]+$/

Component({
  properties: {
    unitId: {
      type: String,
      value: ''
    },
    adType: {
      type: String,
      value: 'banner'
    },
    adTheme: {
      type: String,
      value: ''
    },
    adIntervals: {
      type: Number,
      value: 0
    }
  },

  data: {
    ready: false,
    failed: false
  },

  observers: {
    'unitId, adType'() {
      this.scheduleRender()
    }
  },

  lifetimes: {
    attached() {
      this._destroyed = false
      this._attempts = 0
      this.scheduleRender()
    },
    detached() {
      this._destroyed = true
      this.clearTimers()
    }
  },

  methods: {
    clearTimers() {
      if (this._renderTimer) {
        clearTimeout(this._renderTimer)
        this._renderTimer = null
      }
      if (this._retryTimer) {
        clearTimeout(this._retryTimer)
        this._retryTimer = null
      }
    },

    normalizeUnitId(value) {
      const unitId = String(value || '').trim()
      return UNIT_ID_RE.test(unitId) ? unitId : ''
    },

    normalizeType(value) {
      const type = String(value || '').trim().toLowerCase()
      return AD_TYPES.indexOf(type) !== -1 ? type : 'banner'
    },

    /**
     * 等 DIY 区块的 for/if 节点挂载稳定后再创建广告实例，
     * 避免首帧渲染即初始化导致广告模板 vpath 尚未就绪。
     */
    scheduleRender() {
      this.clearTimers()
      const unitId = this.normalizeUnitId(this.data.unitId)
      if (!unitId) {
        this.setData({ ready: false, failed: false })
        return
      }
      this.setData({ ready: false })
      this._renderTimer = setTimeout(() => {
        if (this._destroyed) return
        this.setData({ ready: true, failed: false })
      }, 260)
    },

    handleLoad() {
      this._attempts = 0
    },

    handleError(event) {
      const detail = event.detail || {}
      this.triggerEvent('error', detail)
      this.setData({ ready: false, failed: true })
      // 原生模板广告缓存偶发未就绪，延迟重试一次；仍失败则保持隐藏
      if (this._attempts >= 1) return
      this._attempts += 1
      this._retryTimer = setTimeout(() => {
        if (this._destroyed) return
        this.scheduleRender()
      }, 1800)
    }
  }
})
