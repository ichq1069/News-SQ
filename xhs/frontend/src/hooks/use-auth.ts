import axios from "axios";
import { useEffect, useSyncExternalStore } from "react";

import * as api from "../lib/api";
import type { PlatformUser } from "../types";

type AuthStatus = "checking" | "authenticated" | "anonymous";

type AuthSnapshot = {
  status: AuthStatus;
  user: PlatformUser | null;
  actor: PlatformUser | null;
  isImpersonating: boolean;
  error: string | null;
};

let snapshot: AuthSnapshot = {
  status: api.hasRefreshToken() || api.hasImpersonationToken() ? "checking" : "anonymous",
  user: null,
  actor: null,
  isImpersonating: false,
  error: null
};

let bootstrapped = false;
const listeners = new Set<() => void>();

function emit(next: AuthSnapshot): void {
  snapshot = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot(): AuthSnapshot {
  return snapshot;
}

function authErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) {
    return fallback;
  }

  const detail = error.response?.data?.detail;
  if (detail === "Invalid username or password") {
    return "账号不存在或密码错误，请检查后重试。";
  }
  if (detail === "Username already exists") {
    return "该平台账号已存在，请直接登录或换一个账号。";
  }
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  return fallback;
}

async function bootstrap(): Promise<void> {
  if (bootstrapped) {
    return;
  }
  bootstrapped = true;
  if (!api.hasRefreshToken() && !api.hasImpersonationToken()) {
    emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: null });
    return;
  }

  emit({ ...snapshot, status: "checking", error: null });
  try {
    const user = await api.bootstrapAuth();
    if (!user) {
      emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: null });
      return;
    }
    const impersonating = api.isImpersonating();
    emit({
      status: "authenticated",
      user,
      actor: impersonating ? null : user,
      isImpersonating: impersonating,
      error: null
    });
    if (impersonating && api.hasRefreshToken()) {
      void restoreActor();
    }
  } catch {
    api.clearAuthTokens();
    emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: "登录已过期，请重新登录。" });
  }
}

async function restoreActor(): Promise<void> {
  try {
    const adminRefresh = window.localStorage.getItem("spider_xhs_refresh_token");
    if (!adminRefresh) return;
    const response = await axios.post<{ access_token: string }>(
      "/api/auth/refresh",
      { refresh_token: adminRefresh },
      { timeout: 15000 }
    );
    const me = await axios.get<PlatformUser>("/api/auth/me", {
      headers: { Authorization: `Bearer ${response.data.access_token}` },
      timeout: 15000
    });
    if ((me.data.role || "user") === "admin") {
      emit({ ...snapshot, actor: me.data });
    }
  } catch {
    /* admin refresh may be expired; exit path will surface it */
  }
}

async function login(credentials: api.AuthCredentials): Promise<void> {
  emit({ ...snapshot, error: null });
  try {
    const payload = await api.login(credentials);
    emit({
      status: "authenticated",
      user: payload.user,
      actor: payload.user,
      isImpersonating: false,
      error: null
    });
  } catch (error) {
    const message = authErrorMessage(error, "账号不存在或密码错误，请检查后重试。");
    emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: message });
    throw new Error(message);
  }
}

async function register(credentials: api.AuthCredentials): Promise<void> {
  emit({ ...snapshot, error: null });
  try {
    const payload = await api.register(credentials);
    emit({
      status: "authenticated",
      user: payload.user,
      actor: payload.user,
      isImpersonating: false,
      error: null
    });
  } catch (error) {
    const message = authErrorMessage(error, "注册失败，该平台账号可能已存在。");
    emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: message });
    throw new Error(message);
  }
}

async function logout(): Promise<void> {
  await api.logout();
  emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: null });
}

async function enterImpersonation(userId: number): Promise<PlatformUser> {
  const previousActor = snapshot.user;
  const payload = await api.enterImpersonation(userId);
  emit({
    status: "authenticated",
    user: payload.user,
    actor: payload.actor || previousActor,
    isImpersonating: true,
    error: null
  });
  return payload.user;
}

async function exitImpersonation(): Promise<void> {
  const user = await api.exitImpersonation();
  if (!user) {
    emit({ status: "anonymous", user: null, actor: null, isImpersonating: false, error: null });
    return;
  }
  emit({
    status: "authenticated",
    user,
    actor: user,
    isImpersonating: false,
    error: null
  });
}

export function useAuth() {
  const current = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

  useEffect(() => {
    void bootstrap();
  }, []);

  return {
    ...current,
    isAuthenticated: current.status === "authenticated",
    isChecking: current.status === "checking",
    login,
    register,
    logout,
    enterImpersonation,
    exitImpersonation
  };
}
