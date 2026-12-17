const feedback = require('../../utils/feedback')

// 单张图超过该时长仍未加载完成就换兜底源，避免弱网下一直转圈
const LOAD_TIMEOUT = 8000

Component({
  options: {
    styleIsolation: 'isolated'
  },
  properties: {
    src: {
      type: String,
      value: '',
      observer(value) {
        this._stage = 0
        this.setData({ loaded: false, failed: false, current: value || '' })
        this._armTimer()
      }
    },
    fallback: {
      type: String,
      value: ''
    },
    mode: {
      type: String,
      value: 'aspectFill'
    },
    lazy: {
      type: Boolean,
      value: true
    },
    plain: {
      type: Boolean,
      value: false
    },
    auto: {
      type: Boolean,
      value: false
    }
  },
  data: {
    loaded: false,
    failed: false,
    current: ''
  },
  lifetimes: {
    attached() {
      this._stage = 0
      this.setData({ current: this.properties.src || '' })
      this._armTimer()
    },
    detached() {
      this._clearTimer()
    }
  },
  methods: {
    _clearTimer() {
      if (this._timer) {
        clearTimeout(this._timer)
        this._timer = null
      }
    },
    _armTimer() {
      this._clearTimer()
      if (!this.properties.src && !this.data.current) return
      this._timer = setTimeout(() => this.onTimeout(), LOAD_TIMEOUT)
    },
    _finishFail() {
      if (!this.data.failed) this.setData({ loaded: false, failed: true })
      feedback.report('image_error', '图片加载失败', {
        src: String(this.properties.src || '').slice(0, 500),
        fallback: String(this.properties.fallback || '').slice(0, 500),
        current: String(this.data.current || '').slice(0, 500),
        stage: this._stage
      })
      this.triggerEvent('error')
    },
    onLoad() {
      this._clearTimer()
      if (!this.data.loaded) this.setData({ loaded: true, failed: false })
    },
    // 加载超时：先换兜底源，再给原地址一次带时间戳的重试，仍无结果才标记失败
    onTimeout() {
      const src = String(this.properties.src || '')
      const fallback = String(this.properties.fallback || '')
      const stage = Number(this._stage) || 0
      if (this.data.loaded || this.data.failed) return
      if (stage === 0 && fallback && fallback !== src) {
        this._stage = 2
        this.setData({ current: fallback, loaded: false, failed: false })
        this._armTimer()
        return
      }
      if (stage <= 1 && /^https?:\/\//i.test(src)) {
        this._stage = 3
        const sep = src.indexOf('?') >= 0 ? '&' : '?'
        this.setData({ current: src + sep + '_r=' + Date.now(), loaded: false, failed: false })
        this._armTimer()
        return
      }
      this._finishFail()
    },
    onError() {
      this._clearTimer()
      const src = String(this.properties.src || '')
      const fallback = String(this.properties.fallback || '')
      const stage = Number(this._stage) || 0
      if (stage === 0 && /^https?:\/\//i.test(src)) {
        this._stage = 1
        const sep = src.indexOf('?') >= 0 ? '&' : '?'
        this.setData({ current: `${src}${sep}_r=${Date.now()}`, loaded: false, failed: false })
        this._armTimer()
        return
      }
      if (stage <= 1 && fallback && fallback !== src) {
        this._stage = 2
        this.setData({ current: fallback, loaded: false, failed: false })
        this._armTimer()
        return
      }
      this._finishFail()
    }
  }
})
