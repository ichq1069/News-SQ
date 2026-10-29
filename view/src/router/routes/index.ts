import type { CustomRoute, ElegantConstRoute, ElegantRoute } from '@elegant-router/types';
import { layouts, views } from '../elegant/imports';
import { generatedRoutes } from '../elegant/routes';
import { transformElegantRoutesToVueRoutes } from '../elegant/transform';

/**
 * custom routes
 *
 * @link https://github.com/soybeanjs/elegant-router?tab=readme-ov-file#custom-route
 */
// custom routes below are runtime-supplemented; the generated CustomRoute type
// only covers the template's root/not-found keys, so widen the literal here
const customRoutes = [
  {
    name: 'login',
    path: '/login/:module(pwd-login|code-login|register|reset-pwd|bind-wechat)?',
    component: 'layout.blank$view.login',
    props: true,
    meta: {
      title: '登录',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: 'reset-password',
    path: '/reset-password',
    component: 'layout.blank$view.login',
    props: { module: 'reset-pwd' },
    meta: {
      title: '找回密码',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: 'register',
    path: '/register',
    component: 'layout.blank$view.login',
    props: { module: 'register' },
    meta: {
      title: '注册',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: '403',
    path: '/403',
    component: 'layout.blank$view.403',
    meta: {
      title: '禁止访问',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: '404',
    path: '/404',
    component: 'layout.blank$view.404',
    meta: {
      title: '页面不存在',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: '500',
    path: '/500',
    component: 'layout.blank$view.500',
    meta: {
      title: '服务器错误',
      i18nKey: null,
      constant: true,
      hideInMenu: true
    }
  },
  {
    name: 'album-detail',
    path: '/user/:userId/album/:albumId',
    component: 'layout.blank$view.album-detail',
    props: true,
    meta: {
      title: '相册详情',
      hideInMenu: true
    }
  },
  {
    name: 'PublicAlbumShortLink',
    path: '/a/:code',
    component: 'layout.blank$view.album-detail',
    props: true,
    meta: {
      title: '相册短链',
      hideInMenu: true
    }
  },
  {
    name: 'AlbumDomain',
    path: '/:slug',
    component: 'layout.blank$view.album-detail',
    props: true,
    meta: {
      title: '相册分享',
      hideInMenu: true
    }
  },
  {
    name: 'album-manage-admin',
    path: '/albums/:id/manage',
    component: 'layout.base$view.album-manage',
    props: true,
    meta: {
      title: '相册管理',
      i18nKey: null,
      hideInMenu: true
    }
  }
];

/** 前台页面（顶栏布局），后台侧栏菜单不渲染这些路由 */
const FRONT_ROUTE_KEYS = new Set([
  'home',
  'gallery',
  'feed',
  'docs',
  'my',
  'settings',
  'mockup',
  'userpage',
  'album-manage',
  'album-manage-admin'
]);

function applyFrontLayout(route: ElegantRoute) {
  const item = route as ElegantRoute & { component?: unknown };

  if (FRONT_ROUTE_KEYS.has(route.name) && typeof item.component === 'string') {
    item.component = item.component.replace(
      /^layout\.base\$/,
      'layout.front$'
    ) as typeof item.component;
  }
}

/** create routes when the auth route mode is static */
export function createStaticRoutes() {
  const constantRoutes: ElegantRoute[] = [];

  const authRoutes: ElegantRoute[] = [];

  const routeMap = new Map<string, ElegantRoute>();

  [...generatedRoutes, ...customRoutes].forEach(item => {
    routeMap.set(item.name, item as ElegantRoute);
  });

  routeMap.forEach(applyFrontLayout);

  routeMap.forEach(item => {
    if (item.meta?.constant) {
      constantRoutes.push(item);
    } else {
      authRoutes.push(item);
    }
  });

  return {
    constantRoutes,
    authRoutes
  };
}

/**
 * Get auth vue routes
 *
 * @param routes Elegant routes
 */
export function getAuthVueRoutes(routes: ElegantConstRoute[]) {
  return transformElegantRoutesToVueRoutes(routes, layouts, views);
}
