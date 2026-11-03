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
    ready: false
  },

  observers: {
    unitId(value) {
      this.setData({ ready: this.normalizeUnitId(value) !== '' })
    }
  },

  lifetimes: {
    attached() {
      this.setData({ ready: this.normalizeUnitId(this.data.unitId) !== '' })
    }
  },

  methods: {
    normalizeUnitId(value) {
      const unitId = String(value || '').trim()
      return unitId.indexOf('adunit-') === 0 ? unitId : ''
    },

    handleError(event) {
      this.triggerEvent('error', event.detail || {})
    }
  }
})
