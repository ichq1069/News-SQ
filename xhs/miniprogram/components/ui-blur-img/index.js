Component({
  options: {
    styleIsolation: 'isolated'
  },
  properties: {
    src: {
      type: String,
      value: '',
      observer() {
        if (this.data.loaded || this.data.failed) this.setData({ loaded: false, failed: false })
      }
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
    failed: false
  },
  methods: {
    onLoad() {
      if (!this.data.loaded) this.setData({ loaded: true, failed: false })
    },
    onError() {
      if (!this.data.failed) this.setData({ loaded: false, failed: true })
      this.triggerEvent('error')
    }
  }
})
