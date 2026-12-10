import type { AxiosResponse } from 'axios';
import { BACKEND_ERROR_CODE, createFlatRequest, createRequest } from '@sa/axios';
import { localStg } from '@/utils/storage';
import { getServiceBaseURL } from '@/utils/service';
import { getAuthorization, getStbSession, showErrorMsg } from './shared';
import type { RequestInstanceState } from './type';

const isHttpProxy = import.meta.env.DEV && import.meta.env.VITE_HTTP_PROXY === 'Y';
const { baseURL, otherBaseURL } = getServiceBaseURL(import.meta.env, isHttpProxy);

/** Public API paths whose 401 responses are business semantics (legacy rule) */
function isPublicApiUrl(url: string) {
  return url.startsWith('/public/') || url.startsWith('/api/public/');
}

/** Legacy 401 handling: clear stb session and redirect to login (base-aware) */
function handleUnauthorized() {
  localStorage.removeItem('stb');
  const back = encodeURIComponent(location.pathname + location.search);
  const base = import.meta.env.VITE_BASE_URL || '/';
  const root = base.endsWith('/') ? base : `${base}/`;
  location.href = `${root}login?redirect=${back}`;
}

export const request = createFlatRequest(
  {
    baseURL
  },
  {
    defaultState: {
      errMsgStack: []
    } as RequestInstanceState,
    transform(response: AxiosResponse<any>) {
      return response.data;
    },
    async onRequest(config) {
      const Authorization = getAuthorization();
      Object.assign(config.headers, { Authorization });

      return config;
    },
    isBackendSuccess() {
      // The legacy backend uses HTTP status codes and returns bare JSON payloads
      // without a business `code` field, so every response is a backend success here.
      return true;
    },
    async onBackendFail() {
      return null;
    },
    onError(error) {
      const status = error.response?.status;
      const reqUrl = String(error.config?.url || '');

      if (status === 401) {
        const anonymousUpload = !!getStbSession()?.config?.site?.anonymousUpload;

        if (!anonymousUpload && !isPublicApiUrl(reqUrl)) {
          handleUnauthorized();
          return;
        }
      }

      const backendError = error.response?.data?.error;
      showErrorMsg(request.state, backendError ? String(backendError) : error.message);
    }
  }
);

export const demoRequest = createRequest(
  {
    baseURL: otherBaseURL.demo
  },
  {
    transform(response: AxiosResponse<App.Service.DemoResponse>) {
      return response.data.result;
    },
    async onRequest(config) {
      const { headers } = config;

      // set token
      const token = localStg.get('token');
      const Authorization = token ? `Bearer ${token}` : null;
      Object.assign(headers, { Authorization });

      return config;
    },
    isBackendSuccess(response) {
      // when the backend response code is "200", it means the request is success
      // you can change this logic by yourself
      return response.data.status === '200';
    },
    async onBackendFail(_response) {
      // when the backend response code is not "200", it means the request is fail
      // for example: the token is expired, refresh token and retry request
    },
    onError(error) {
      // when the request is fail, you can show error message

      let message = error.message;

      // show backend error message
      if (error.code === BACKEND_ERROR_CODE) {
        message = error.response?.data?.message || message;
      }

      window.$message?.error(message);
    }
  }
);
