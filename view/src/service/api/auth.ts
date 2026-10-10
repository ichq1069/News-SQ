import { request } from '../request';

/** Backend login response */
export interface LoginToken {
  token: string;
  user?: BackendUserInfo;
}

/** Backend user info from POST /api/auth/info */
export interface BackendUserInfo {
  _id: string;
  username: string;
  role: string;
  status?: string;
  email?: string;
  founder?: boolean;
  avatar?: string;
  oauth?: Record<string, unknown>;
}

/** Backend site config from POST /api/auth/config */
export interface BackendConfig {
  site: Record<string, any>;
  upload: Record<string, any>;
  [key: string]: unknown;
}

/**
 * Login
 *
 * @param userName User name
 * @param password Password
 */
export function fetchLogin(userName: string, password: string) {
  return request<LoginToken>({
    url: '/auth/login',
    method: 'post',
    data: {
      username: userName,
      password
    }
  });
}

/** Register payload, mirrors legacy POST /api/auth/register */
export interface RegisterPayload {
  username: string;
  password: string;
  email: string;
  code?: string;
  inviteCode?: string;
  ip?: { ipv4?: string; ipv6?: string };
}

/** Register, the response carries a token and the fresh user like login */
export function fetchRegister(data: RegisterPayload) {
  return request<LoginToken>({
    url: '/auth/register',
    method: 'post',
    data
  });
}

/** Send the register email verification code */
export function fetchRegisterSendCode(data: { email: string; username: string }) {
  return request<{ message?: string }>({
    url: '/auth/register/send-code',
    method: 'post',
    data
  });
}

/** Send the reset-password email verification code */
export function fetchSendResetCode(data: { email: string; type?: string }) {
  return request<{ message?: string }>({
    url: '/auth/send-code',
    method: 'post',
    data
  });
}

/** Verify the reset-password code and get the reset token */
export function fetchVerifyResetCode(data: { email: string; code: string }) {
  return request<{ token: string }>({
    url: '/auth/verify-code',
    method: 'post',
    data
  });
}

/** Reset the password with the token from verify-code */
export function fetchResetPassword(data: { token: string; password: string }) {
  return request<{ message?: string }>({
    url: '/auth/reset-password',
    method: 'post',
    data
  });
}

/** Get user info */
export function fetchGetUserInfo() {
  return request<BackendUserInfo>({ url: '/auth/info', method: 'post' });
}

/** Get public site config */
export function fetchSiteConfig() {
  return request<BackendConfig>({ url: '/auth/config', method: 'post' });
}
