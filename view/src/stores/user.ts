import { defineStore } from 'pinia';
import { fetchSiteConfig, fetchGetUserInfo } from '@/service/api';

/** 登录用户信息（后端 /api/auth/me 等返回的子集） */
export interface UserInfo {
  _id: string;
  username: string;
  role: string;
  nickname?: string;
  email?: string;
  avatar?: string;
  invitedBy?: string;
  createdAt?: string;
  [key: string]: unknown;
}

/** 站点配置（后端 /api/config 返回，页面按需读取字段） */
export interface SiteConfigInfo {
  site: {
    url?: string;
    gallery?: boolean;
    api?: boolean;
    anonymousUpload?: boolean;
    [key: string]: unknown;
  };
  /** 展示缩略图设置（仅影响展示层出图尺寸与质量） */
  thumbnail?: {
    enabled?: boolean;
    smallWidth?: number;
    selectWidth?: number;
    listWidth?: number;
    coverWidth?: number;
    detailWidth?: number;
    largeWidth?: number;
    quality?: number;
  };
  /** 注册设置（与 SMTP 解耦；后端 registration 为权威字段，site.register 仅作旧版回退） */
  registration?: {
    enabled?: boolean;
    mode?: 'direct' | 'verify_code' | 'invite_code';
  };
  smtp?: {
    enabled?: boolean;
  };
  [key: string]: unknown;
}

/** Client-detected IP, mirrors the legacy user store shape */
export interface IpAddress {
  ipv4?: string;
  ipv6?: string;
}

interface UserState {
  ip: IpAddress | null;
  user: UserInfo | null;
  token: string | null;
  config: SiteConfigInfo | null;
  activeKey: string;
}

/** Concurrent init guard kept outside of persisted state */
let initPromise: Promise<void> | null = null;

export const useUserStore = defineStore('user', {
  state: (): UserState => ({
    ip: null,
    user: null,
    token: null,
    config: null,
    activeKey: '1'
  }),
  getters: {
    menuVisibility: (state: UserState) => ({
      home: true,
      my: !!state.token,
      gallery: !!state.config?.site?.gallery,
      feed: !!state.token,
      docs: !!state.config?.site?.api,
      mockup: true
    }),
    isFounder: (state: UserState) => !!state.user?.founder,
    isAdmin: (state: UserState) => state.user?.role === 'admin'
  },
  actions: {
    /**
     * Initialize app data on startup (legacy App.vue onMounted semantics):
     * fetch public site config, then refresh user info when a token exists.
     * A module-level promise guards against concurrent double-invocation.
     */
    initAppData() {
      if (!initPromise) {
        initPromise = this.loadAppData();
      }
      return initPromise;
    },
    async loadAppData() {
      try {
        const { data: config } = await fetchSiteConfig();
        if (config) this.config = config as SiteConfigInfo;
      } catch {
        // config fetch failure keeps defaults; guard treats missing config as disabled
      }

      if (this.token) {
        try {
          const { data: user } = await fetchGetUserInfo();
          if (user) {
            this.user = user as unknown as UserInfo;
          } else {
            this.token = null;
            this.user = null;
          }
        } catch {
          this.token = null;
          this.user = null;
        }
      }
    }
  },
  persist: {
    key: 'stb',
    storage: localStorage,
    serializer: {
      serialize: (state: unknown) => JSON.stringify(state),
      deserialize: (value: string) => JSON.parse(value)
    }
  }
});
