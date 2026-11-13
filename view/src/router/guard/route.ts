import type { Router } from 'vue-router';
import { useRouteStore } from '@/store/modules/route';
import { useAuthStore } from '@/store/modules/auth';
import { useUserStore } from '@/stores/user';
import { albumDomainSlug, isAlbumDomainHost, resolveDomainAlbum } from './domain';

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

    // 未登录访问后台先登录；已登录但非管理员/founder 仍按 404 隐藏后台
    if (to.path.startsWith('/admin')) {
      if (!token) {
        return { path: '/login', query: { redirect: to.fullPath } };
      }
      if (user?.role !== 'admin' && !user?.founder) {
        return '/404';
      }
    }

    // 旧版 /admin 父路由 redirect 到仪表盘
    if (to.path === '/admin') {
      return '/admin/dashboard';
    }

    // 相册域名优先匹配「域名/相册后缀」；未命中相册时继续走站点正常路由，
    // 使主域名、双线备用域名上的首页、登录页和后台可以共存。
    const albumDomain = config?.site?.albumDomain as string | undefined;
    const albumDomains = config?.site?.albumDomains as string[] | undefined;
    const albumHost = isAlbumDomainHost(albumDomain, albumDomains);
    if (albumHost) {
      if (to.name === '404') return undefined;
      const domainAlbum = await resolveDomainAlbum(albumDomain, albumDomains);
      if (domainAlbum) {
        if (to.name !== 'AlbumDomain') {
          return { name: 'AlbumDomain', params: { slug: albumDomainSlug() }, replace: true };
        }
        return undefined;
      }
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

    if (to.meta?.auth && !token) {
      return { path: '/login', query: { redirect: to.fullPath } };
    }

    return undefined;
  });
}
