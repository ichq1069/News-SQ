import axios from 'axios';
import type { Canceler, InternalAxiosRequestConfig } from 'axios';

/** 允许并发的请求配置（如 FormData 上传），跳过重复请求取消 */
export type StbRequestConfig = InternalAxiosRequestConfig & {
  allowConcurrent?: boolean;
};

// 函数返回唯一的请求key
const getRequestKey = (config: StbRequestConfig) => {
  const { method, url, params, data } = config;
  return [method, url, JSON.stringify(params), JSON.stringify(data)].join('&');
};

// 添加请求信息
const pendingRequest = new Map<string, Canceler>();

const addPendingRequest = (config: StbRequestConfig) => {
  // 上传等 FormData 请求 body 序列化后相同，跳过重复取消以支持并发上传
  if (config.allowConcurrent) return;
  const requestKey = getRequestKey(config);
  config.cancelToken =
    config.cancelToken ||
    new axios.CancelToken(cancel => {
      if (!pendingRequest.has(requestKey)) {
        pendingRequest.set(requestKey, cancel);
      }
    });
};

// 添加请求信息
const removePendingRequest = (config: StbRequestConfig) => {
  if (config.allowConcurrent) return;
  const requestKey = getRequestKey(config);
  if (pendingRequest.has(requestKey)) {
    // 重复请求时调用该函数
    const cancel = pendingRequest.get(requestKey);
    cancel?.(requestKey);
    // 删除上一次接口请求
    pendingRequest.delete(requestKey);
  }
};

// 创建 axios 实例
const instance = axios.create({
  baseURL: '',
  timeout: 10000
});

// 添加请求拦截器
instance.interceptors.request.use(
  config => {
    const cfg = config as StbRequestConfig;
    // 取消重复请求，移除重复请求信息
    removePendingRequest(cfg);
    // 把当前请求信息添加到pendingRequest对象中
    addPendingRequest(cfg);
    // 同源 /api/* 统一改写到 /api/stb/*，避免与二代 SQ 同名路由冲突
    if (cfg.url?.startsWith('/api/') && !cfg.url.startsWith('/api/stb/')) {
      cfg.url = `/api/stb${cfg.url.slice(4)}`;
    }
    const { token } = JSON.parse(localStorage.getItem('stb') || '{}');
    config.headers.Authorization = token ? `Bearer ${token}` : '';
    return config;
  },
  error => {
    return Promise.reject(error);
  }
);

// 添加响应拦截器
instance.interceptors.response.use(
  response => {
    removePendingRequest(response.config as StbRequestConfig);
    return response;
  },
  error => {
    const config = JSON.parse(localStorage.getItem('stb') || '{}');
    // 公开接口的 401 是业务语义（私域未授权/密码验证），由页面局部处理，不清除登录态
    const reqUrl = String(error.config?.url || '');
    const isPublicApi = reqUrl.startsWith('/api/public/');
    if (!config?.site?.anonymousUpload && error.response?.status === 401 && !isPublicApi) {
      localStorage.removeItem('stb');
      const back = encodeURIComponent(location.pathname + location.search);
      const base = import.meta.env.VITE_BASE_URL || '/';
      const root = base.endsWith('/') ? base : `${base}/`;
      location.href = `${root}login?redirect=${back}`;
    }
    removePendingRequest(error.config || {});
    return Promise.reject(error);
  }
);

export default instance;
