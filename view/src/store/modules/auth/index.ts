import { computed, reactive, ref } from 'vue';
import { useRoute } from 'vue-router';
import { defineStore } from 'pinia';
import { useLoading } from '@sa/hooks';
import { localStg } from '@/utils/storage';
import { fetchGetUserInfo, fetchLogin } from '@/service/api';
import type { BackendUserInfo, LoginToken } from '@/service/api/auth';
import { $t } from '@/locales';
import { useRouterPush } from '@/hooks/common/router';
import { SetupStoreId } from '@/enum';
import { useRouteStore } from '../route';
import { useUserStore } from '@/stores/user';
import type { UserInfo } from '@/stores/user';
import { useTabStore } from '../tab';
import { clearAuthStorage, getToken } from './shared';

export const useAuthStore = defineStore(SetupStoreId.Auth, () => {
  const route = useRoute();
  const authStore = useAuthStore();
  const routeStore = useRouteStore();
  const tabStore = useTabStore();
  const { toLogin, redirectFromLogin } = useRouterPush(false);
  const { loading: loginLoading, startLoading, endLoading } = useLoading();

  const token = ref('');

  const userInfo: Api.Auth.UserInfo = reactive({
    userId: '',
    userName: '',
    roles: [],
    buttons: []
  });

  /** is super role in static route */
  const isStaticSuper = computed(() => {
    const { VITE_AUTH_ROUTE_MODE, VITE_STATIC_SUPER_ROLE } = import.meta.env;

    return VITE_AUTH_ROUTE_MODE === 'static' && userInfo.roles.includes(VITE_STATIC_SUPER_ROLE);
  });

  /** Is login */
  const isLogin = computed(() => Boolean(token.value));

  /** Reset auth store */
  async function resetStore() {
    recordUserId();

    clearAuthStorage();

    authStore.$reset();

    const userStore = useUserStore();
    userStore.token = null;
    userStore.user = null;

    if (!route.meta.constant) {
      await toLogin();
    }

    tabStore.cacheTabs();
    routeStore.resetStore();
  }

  /** Record the user ID of the previous login session Used to compare with the current user ID on next login */
  function recordUserId() {
    if (!userInfo.userId) {
      return;
    }

    // Store current user ID locally for next login comparison
    localStg.set('lastLoginUserId', userInfo.userId);
  }

  /**
   * Check if current login user is different from previous login user If different, clear all tabs
   *
   * @returns {boolean} Whether to clear all tabs
   */
  function checkTabClear(): boolean {
    if (!userInfo.userId) {
      return false;
    }

    const lastLoginUserId = localStg.get('lastLoginUserId');

    // Clear all tabs if current user is different from previous user
    if (!lastLoginUserId || lastLoginUserId !== userInfo.userId) {
      localStg.remove('globalTabs');
      tabStore.clearTabs();

      localStg.remove('lastLoginUserId');
      return true;
    }

    localStg.remove('lastLoginUserId');
    return false;
  }

  /**
   * Login
   *
   * @param userName User name
   * @param password Password
   * @param [redirect=true] Whether to redirect after login. Default is `true`
   */
  async function login(userName: string, password: string, redirect = true) {
    startLoading();

    const { data: loginToken, error } = await fetchLogin(userName, password);

    if (!error) {
      const pass = await loginByToken(loginToken);

      if (pass) {
        // remember the user name for the next login, same key as legacy
        if (userName) {
          try {
            localStorage.setItem('stb_last_username', userName);
          } catch {
            /* ignore storage errors */
          }
        }

        // Check if the tab needs to be cleared (clear only, redirect still runs
        // like legacy: login always honors the redirect query)
        checkTabClear();
        await redirectFromLogin(redirect);

        window.$notification?.success({
          title: $t('page.login.common.loginSuccess'),
          content: $t('page.login.common.welcomeBack', { userName: userInfo.userName }),
          duration: 4500
        });
      }
    } else {
      resetStore();
    }

    endLoading();
  }

  async function loginByToken(loginToken: LoginToken) {
    // 1. stored in the localStorage, the later requests need it in headers
    localStg.set('token', loginToken.token);

    // 2. legacy login response already carries the full user info
    if (loginToken.user) {
      applyBackendUser(loginToken.user, loginToken.token);
      token.value = loginToken.token;
      return true;
    }

    // fallback: fetch user info if the login response has no user payload
    const pass = await getUserInfo(loginToken.token);

    if (pass) {
      token.value = loginToken.token;

      return true;
    }

    return false;
  }

  /** Map backend user info to the soybean shape and sync the legacy session */
  function applyBackendUser(info: BackendUserInfo, tokenValue?: string) {
    Object.assign(userInfo, {
      userId: info._id,
      userName: info.username,
      roles: info.role ? [info.role] : [],
      buttons: []
    });

    const userStore = useUserStore();
    userStore.user = info as unknown as UserInfo;
    if (tokenValue) {
      userStore.token = tokenValue;
    }
  }

  async function getUserInfo(tokenValue?: string) {
    const { data: info, error } = await fetchGetUserInfo();

    if (!error && info) {
      applyBackendUser(info, tokenValue);

      return true;
    }

    return false;
  }

  async function initUserInfo() {
    // legacy 会话可能只存在于 userStore（stb persist），回填时两者取或
    const maybeToken = getToken() || useUserStore().token || '';

    if (maybeToken) {
      token.value = maybeToken;
      const pass = await getUserInfo(maybeToken);

      if (!pass) {
        resetStore();
      }
    }
  }

  return {
    token,
    userInfo,
    isStaticSuper,
    isLogin,
    loginLoading,
    resetStore,
    login,
    loginByToken,
    initUserInfo
  };
});
