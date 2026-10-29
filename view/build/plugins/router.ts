import type { RouteMeta } from 'vue-router';
import type { RouteKey } from '@elegant-router/types';
import ElegantVueRouter from '@elegant-router/vue/vite';

/** 参数路由与路径定制（对齐旧版路由表） */
const customPathMap: Record<string, string> = {
  userpage: '/user/:userId',
  'album-manage': '/my/albums/:id/manage',
  'album-detail': '/user/:userId/album/:albumId'
};

/** 页面 meta：title 中文、菜单图标、顺序、登录要求（对齐旧版菜单与守卫语义） */
const routeMetaMap: Record<string, Partial<RouteMeta>> = {
  403: { title: '禁止访问', hideInMenu: true },
  404: { title: '页面不存在', hideInMenu: true },
  500: { title: '服务器错误', hideInMenu: true },
  login: { title: '登录', hideInMenu: true },
  'iframe-page': { title: '外部页面', hideInMenu: true },
  home: { title: '首页', icon: 'mdi:home', order: 1 },
  gallery: { title: '图库', icon: 'mdi:image-multiple', order: 2 },
  feed: { title: '动态', icon: 'mdi:heart-multiple', order: 3, auth: true },
  docs: { title: '文档', icon: 'mdi:book-open-variant', order: 4 },
  my: { title: '我的', icon: 'mdi:account-circle', order: 5, auth: true },
  mockup: { title: '样机工坊', icon: 'mdi:cellphone', order: 6 },
  settings: { title: '设置', icon: 'mdi:cog', hideInMenu: true },
  register: { title: '注册', hideInMenu: true },
  'reset-password': { title: '找回密码', hideInMenu: true },
  userpage: { title: '个人主页', hideInMenu: true },
  'album-manage': { title: '相册管理', hideInMenu: true, auth: true },
  'album-detail': { title: '相册详情', hideInMenu: true },
  admin: { title: '后台管理', icon: 'mdi:shield-crown', order: 10 },
  admin_dashboard: { title: '仪表盘', icon: 'mdi:view-dashboard-outline', order: 1 },
  admin_logs: { title: '日志管理', icon: 'mdi:text-box-search-outline', order: 2 },
  admin_links: { title: '链接库', icon: 'mdi:link-variant', order: 3 },
  admin_users: { title: '用户管理', icon: 'mdi:account-group-outline', order: 4 },
  admin_storagegroups: { title: '存储组管理', icon: 'mdi:database-outline', order: 5 },
  admin_images: { title: '图片管理', icon: 'mdi:image-filter-outline', order: 6 },
  admin_albums: { title: '相册管理', icon: 'mdi:image-album', order: 7 },
  admin_agents: { title: 'AI 智能体', icon: 'mdi:robot-outline', order: 8 },
  'admin_ai-chat': { title: 'AI 对话', icon: 'mdi:chat-processing-outline', order: 9 },
  admin_invitecodes: { title: '邀请码管理', icon: 'mdi:ticket-confirmation-outline', order: 10 },
  admin_config: { title: '系统配置', icon: 'mdi:cog-outline', order: 11 }
};

export function setupElegantRouter() {
  return ElegantVueRouter({
    layouts: {
      base: 'src/layouts/base-layout/index.vue',
      front: 'src/layouts/front-layout/index.vue',
      blank: 'src/layouts/blank-layout/index.vue'
    },
    routePathTransformer(routeName, routePath) {
      const key = routeName as RouteKey;

      if (key === 'login') {
        const modules: UnionKey.LoginModule[] = ['pwd-login', 'code-login', 'register', 'reset-pwd', 'bind-wechat'];

        const moduleReg = modules.join('|');

        return `/login/:module(${moduleReg})?`;
      }

      if (customPathMap[key]) {
        return customPathMap[key];
      }

      return routePath;
    },
    onRouteMetaGen(routeName) {
      const key = routeName as RouteKey;

      const constantRoutes: RouteKey[] = ['login', '403', '404', '500'];

      const meta: Partial<RouteMeta> = {
        title: key,
        i18nKey: null,
        ...routeMetaMap[key]
      };

      if (constantRoutes.includes(key)) {
        meta.constant = true;
      }

      return meta;
    }
  });
}
