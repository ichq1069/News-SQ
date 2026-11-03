Component({
  options: {
    styleIsolation: 'isolated'
  },
  properties: {
    type: {
      type: String,
      value: 'info'
    },
    title: {
      type: String,
      value: ''
    },
    desc: {
      type: String,
      value: ''
    },
    compact: {
      type: Boolean,
      value: false
    }
  }
})
