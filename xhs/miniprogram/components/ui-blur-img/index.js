Component({
  options: {
    styleIsolation: 'isolated'
  },
  properties: {
    src: {
      type: String,
      value: '',
      observer() {
        if (this.data.loaded) this.setData({ loaded: false })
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
    auto: {
      type: Boolean,
      value: false
    }
  },
  data: {
    loaded: false
  },
  methods: {
    onLoad() {
      if (!this.data.loaded) this.setData({ loaded: true })
    },
    onError() {
      if (!this.data.loaded) this.setData({ loaded: true })
      this.triggerEvent('error')
    }
  }
})
