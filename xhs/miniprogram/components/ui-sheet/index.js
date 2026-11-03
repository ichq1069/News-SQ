Component({
  options: {
    multipleSlots: true,
    styleIsolation: 'isolated'
  },
  properties: {
    visible: {
      type: Boolean,
      value: false
    },
    title: {
      type: String,
      value: ''
    },
    desc: {
      type: String,
      value: ''
    },
    showClose: {
      type: Boolean,
      value: true
    },
    grabber: {
      type: Boolean,
      value: false
    },
    align: {
      type: String,
      value: 'left'
    },
    zIndex: {
      type: Number,
      value: 60
    }
  },
  methods: {
    noop() {},
    onClose() {
      this.triggerEvent('close')
    }
  }
})
