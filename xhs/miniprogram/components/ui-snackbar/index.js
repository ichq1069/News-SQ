Component({
  options: {
    styleIsolation: 'isolated'
  },
  properties: {
    visible: {
      type: Boolean,
      value: false,
      observer(value) {
        if (value) {
          this.startTimer()
        } else {
          this.clearTimer()
        }
      }
    },
    message: {
      type: String,
      value: ''
    },
    actionText: {
      type: String,
      value: ''
    },
    duration: {
      type: Number,
      value: 2600
    },
    bottom: {
      type: Number,
      value: 48
    }
  },
  detached() {
    this.clearTimer()
  },
  methods: {
    startTimer() {
      this.clearTimer()
      if (!this.data.duration) return
      this.timer = setTimeout(() => {
        this.triggerEvent('close')
      }, this.data.duration)
    },
    clearTimer() {
      if (this.timer) {
        clearTimeout(this.timer)
        this.timer = null
      }
    },
    onAction() {
      this.clearTimer()
      this.triggerEvent('action')
      this.triggerEvent('close')
    }
  }
})
