const { login } = require('./utils/api')

App({
  globalData: {
    loginResult: null,
    loginError: ''
  },
  onLaunch() {
    this.ready = login()
      .then((result) => {
        this.globalData.loginResult = result
        return result
      })
      .catch((error) => {
        this.globalData.loginError = error.message || '登录失败'
        return null
      })
  },
  whenReady() {
    return this.ready || Promise.resolve(this.globalData.loginResult)
  }
})
