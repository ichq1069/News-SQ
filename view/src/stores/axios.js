import axios from 'axios'

// 函数返回唯一的请求key
const getRequestKey = (config) => {
  const { method, url, params, data } = config
  return [method, url, JSON.stringify(params), JSON.stringify(data)].join("&")
}

// 添加请求信息
const pendingRequest = new Map()

const addPendingRequest = (config) => {
  // 上传等 FormData 请求 body 序列化后相同，跳过重复取消以支持并发上传
  if (config.allowConcurrent) return
  const requestKey = getRequestKey(config)
  config.cancelToken = config.cancelToken || new axios.CancelToken((cancel) => {
    if (!pendingRequest.has(requestKey)) {
      pendingRequest.set(requestKey, cancel)
    }
  })
}

// 添加请求信息
const removePendingRequest = (config) => {
  if (config.allowConcurrent) return
  const requestKey = getRequestKey(config)
  if (pendingRequest.has(requestKey)) {
    // 重复请求时调用该函数
    const cancel = pendingRequest.get(requestKey)
    cancel(requestKey)
    // 删除上一次接口请求
    pendingRequest.delete(requestKey)
  }
}

// 创建 axios 实例
const instance = axios.create({
  baseURL: '',
  timeout: 10000
})

// 添加请求拦截器
instance.interceptors.request.use(config => {
  // 取消重复请求，移除重复请求信息
  removePendingRequest(config)
  // 把当前请求信息添加到pendingRequest对象中
  addPendingRequest(config)
  const { token } = JSON.parse(localStorage.getItem('stb')) || {}
  config.headers.Authorization = token ? `Bearer ${token}` : ''
  return config
}, error => {
  return Promise.reject(error)
})

// 添加响应拦截器
instance.interceptors.response.use(response => {
  removePendingRequest(response.config)
  return response
}, error => {
  const config = JSON.parse(localStorage.getItem('stb')) || {}
  // 公开接口的 401 是业务语义（私域未授权/密码验证），由页面局部处理，不清除登录态
  const reqUrl = String(error.config?.url || '')
  const isPublicApi = reqUrl.startsWith('/api/public/')
  if (!config?.site?.anonymousUpload && error.response?.status === 401 && !isPublicApi) {
    localStorage.removeItem('stb')
    const back = encodeURIComponent(location.pathname + location.search)
    location.href = `/login?redirect=${back}`
  }
  removePendingRequest(error.config || {})
  return Promise.reject(error)
})

export default instance