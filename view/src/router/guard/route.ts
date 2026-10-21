import type { Router } from 'vue-router';
import { useRouteStore } from '@/store/modules/route';
import { useAuthStore } from '@/store/modules/auth';
import { useUserStore } from '@/stores/user';
import { isAlbumDomainHost, resolveDomainAlbum } from './domain';

/**
 * create route guard
 *
 * 保留 soybean 的路由 store 初始化，业务鉴权语义与旧版前端一致：
 * - 配置开关页（Docs/Register/Gallery）未开启时 404
 * - /admin 需登录且为 admin 角色，否则 404
 * - 需登录路由未登录时跳登录页并携带 redirect 回跳
 *
 * @param router router instance
 */
export function createRouteGuard(router: Router) {
  router.beforeEach(async to => {
    const routeStore = useRouteStore();

    // initialize the constant route
    if (!routeStore.isInitConstantRoute) {
      await routeStore.initConstantRoute();
      await useUserStore().initAppData();

      // 回填 soybean auth store（token/userInfo），使顶栏登录态与守卫一致
      await useAuthStore().initUserInfo();

      const path = to.fullPath;

      return { path, replace: true, query: to.query, hash: to.hash };
    }

    // legacy startup flow: site config must be available for later config-gated checks
    const userStore = useUserStore();
    await userStore.initAppData();

    // static 模式下 auth 路由本地生成，与登录态无关，初始化一次即可
    if (!routeStore.isInitAuthRoute) {
      await routeStore.initAuthRoute();

      const path = to.fullPath;

      return { path, replace: true, query: to.query, hash: to.hash };
    }

    const { config, token, user } = userStore;

    // 相册主域名只允许打开「主域名/后缀」对应的相册分享页
    const albumHost = isAlbumDomainHost(config?.site?.albumDomain as string | undefined);
    if (albumHost) {
      if (to.name === '404') return undefined;
      const domainAlbum = await resolveDomainAlbum(config?.site?.albumDomain as string | undefined);
      if (!domainAlbum || to.name !== 'AlbumDomain') {
        return { name: '404', replace: true };
      }
      return undefined;
    }

    if (to.name === 'AlbumDomain') {
      return { name: '404', replace: true };
    }

    if (to.name === 'docs' && !config?.site?.api) {
      return '/404';
    }

    // 注册开关以 registration 为准，无 registration 字段时回退旧 site.register
    const registerEnabled = config?.registration ? !!config.registration.enabled : !!config?.site?.register;

    if (to.name === 'register' && !registerEnabled) {
      return '/404';
    }

    if (to.name === 'gallery' && !config?.site?.gallery) {
      return '/404';
    }

    // 旧版 /admin 父路由 redirect 到仪表盘
    if (to.path === '/admin') {
      return '/admin/dashboard';
    }

    if (to.path.startsWith('/admin') && (!token || user?.role !== 'admin')) {
      return '/404';
    }

    if (to.meta?.auth && !token) {
      return { path: '/login', query: { redirect: to.fullPath } };
    }

    return undefined;
  });
}
