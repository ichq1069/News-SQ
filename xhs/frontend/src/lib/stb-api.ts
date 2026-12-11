import axios from "axios";

import { fetchQtbStbSessionToken } from "./api";

let cachedToken: string | null = null;
let pending: Promise<string> | null = null;

async function resolveToken(force = false): Promise<string> {
  if (!force && cachedToken) {
    return cachedToken;
  }
  if (!force && pending) {
    return pending;
  }
  pending = fetchQtbStbSessionToken()
    .then((data) => {
      cachedToken = data.token;
      return data.token;
    })
    .finally(() => {
      pending = null;
    });
  return pending;
}

export const stbHttp = axios.create({ baseURL: "/api/stb" });

stbHttp.interceptors.request.use(async (config) => {
  const token = await resolveToken();
  config.headers = config.headers ?? {};
  config.headers.Authorization = `Bearer ${token}`;
  return config;
});

stbHttp.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error?.response?.status;
    const conf = error?.config;
    if (status === 401 && conf && !conf.__stbRetried) {
      conf.__stbRetried = true;
      cachedToken = null;
      try {
        const token = await resolveToken(true);
        conf.headers = conf.headers ?? {};
        conf.headers.Authorization = `Bearer ${token}`;
        return stbHttp.request(conf);
      } catch {
        return Promise.reject(error);
      }
    }
    return Promise.reject(error);
  }
);

export function stbErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string" && detail) {
    return detail;
  }
  return fallback;
}

export async function stbGet<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const response = await stbHttp.get<T>(url, { params });
  return response.data;
}

export async function stbPost<T>(url: string, body?: unknown): Promise<T> {
  const response = await stbHttp.post<T>(url, body ?? {});
  return response.data;
}

export async function stbPut<T>(url: string, body?: unknown): Promise<T> {
  const response = await stbHttp.put<T>(url, body ?? {});
  return response.data;
}

export async function stbPatch<T>(url: string, body?: unknown): Promise<T> {
  const response = await stbHttp.patch<T>(url, body ?? {});
  return response.data;
}

export async function stbDelete<T>(url: string): Promise<T> {
  const response = await stbHttp.delete<T>(url);
  return response.data;
}
