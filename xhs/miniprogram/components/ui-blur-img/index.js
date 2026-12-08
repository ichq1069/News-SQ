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
    }
  },
  methods: {
    onLoad() {
      if (!this.data.loaded) this.setData({ loaded: true, failed: false })
    },
    onError() {
      const src = String(this.properties.src || '')
      const fallback = String(this.properties.fallback || '')
      const stage = Number(this._stage) || 0
      if (stage === 0 && /^https?:\/\//i.test(src)) {
        this._stage = 1
        const sep = src.indexOf('?') >= 0 ? '&' : '?'
        this.setData({ current: `${src}${sep}_r=${Date.now()}`, loaded: false, failed: false })
        return
      }
      if (stage <= 1 && fallback && fallback !== src) {
        this._stage = 2
        this.setData({ current: fallback, loaded: false, failed: false })
        return
      }
      if (!this.data.failed) this.setData({ loaded: false, failed: true })
      this.triggerEvent('error')
    }
  }
})
