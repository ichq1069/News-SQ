<script setup lang="ts">
import { computed, onMounted } from 'vue';
import type { VNode } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import type { MenuOption } from 'naive-ui';
import { NButton } from 'naive-ui';
import { useUserStore } from '@/stores/user';
import { resolveImageUrl } from '@/stores/formatDate';
import { formatYear } from '@/utils/datetime';
import { useThemeStore } from '@/store/modules/theme';
import { useAuthStore } from '@/store/modules/auth';
import { useSvgIcon } from '@/hooks/common/icon';
import { APP_VERSION } from '@/version';

defineOptions({
  name: 'FrontLayout'
});

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();
const themeStore = useThemeStore();
const authStore = useAuthStore();
const { SvgIconVNode } = useSvgIcon();

const year = formatYear(Date.now());

interface FrontMenuItem {
  name: string;
  title: string;
  url: string;
  icon: string;
}

const menuItems: FrontMenuItem[] = [
  { name: 'home', title: '图床首页', url: '/home', icon: 'mdi:home' },
  { name: 'my', title: '我的图片', url: '/my', icon: 'mdi:emoticon-happy-outline' },
  { name: 'gallery', title: '图片广场', url: '/gallery', icon: 'mdi:fire' },
  { name: 'mockup', title: '样机工坊', url: '/mockup', icon: 'mdi:cellphone' },
  { name: 'feed', title: '动态', url: '/feed', icon: 'mdi:view-grid-plus-outline' },
  { name: 'docs', title: '接口文档', url: '/docs', icon: 'mdi:help-circle-outline' }
];

const visibility = userStore.menuVisibility as Record<string, boolean>;

const menus = computed<MenuOption[]>(() =>
  menuItems
    .filter(item => visibility[item.name])
    .map(item => ({
      key: item.name,
      label: item.title,
      icon: SvgIconVNode({ icon: item.icon, fontSize: 16 })
    }))
);

const activeKey = computed(() => {
  const name = String(route.name || '');
  if (name === 'register' || name === 'reset-password') return 'login';
  if (name.startsWith('admin')) return 'admin';
  return name;
});

function handleMenuSelect(key: string) {
  const item = menuItems.find(menu => menu.name === key);
  if (item) router.push(item.url);
}

const isLoggedIn = computed(() => Boolean(userStore.token));
const avatarSrc = computed(() =>
  resolveImageUrl(userStore.config?.site?.url || '', userStore.user?.avatar || '')
);

const showAdminEntry = computed(() => userStore.isFounder || userStore.isAdmin);

// 首页导航栏固定（fixed），其余页面保持 sticky 行为不变
const isFixedHeader = computed(() => route.path === '/home');

type UserMenuKey = 'user' | 'settings' | 'admin' | 'logout';

type UserMenuItem = {
  key: UserMenuKey;
  label: string;
  icon?: () => VNode;
};

const userMenuOptions = computed<UserMenuItem[]>(() => {
  const opts: UserMenuItem[] = [
    { key: 'user', label: '个人主页', icon: SvgIconVNode({ icon: 'mdi:account-circle-outline', fontSize: 18 }) },
    { key: 'settings', label: '账号设置', icon: SvgIconVNode({ icon: 'mdi:cog-outline', fontSize: 18 }) }
  ];
  if (showAdminEntry.value) {
    opts.push({ key: 'admin', label: '后台管理', icon: SvgIconVNode({ icon: 'mdi:shield-half-full', fontSize: 18 }) });
  }
  opts.push({ key: 'logout', label: '退出登录', icon: SvgIconVNode({ icon: 'mdi:logout', fontSize: 18 }) });
  return opts;
});

function onSelectUserMenu(key: string | number) {
  handleUserMenu(key as UserMenuKey);
}

function handleUserMenu(key: UserMenuKey) {
  if (key === 'user' && userStore.user?._id) {
    router.push(`/user/${userStore.user._id}`);
  } else if (key === 'settings') {
    router.push('/settings');
  } else if (key === 'admin') {
    router.push('/admin/dashboard');
  } else if (key === 'logout') {
    authStore.resetStore();
    window.$message?.warning('账号已退出');
    router.push('/login');
  }
}

function toggleDarkMode() {
  themeStore.setThemeScheme(themeStore.darkMode ? 'light' : 'dark');
}

async function handleOAuthCallback() {
  const params = new URLSearchParams(location.search);
  const token = params.get('token');
  if (!token) return;

  const isBind = params.get('isBind') === 'true';
  params.delete('token');
  params.delete('isBind');
  const query = Object.fromEntries(params.entries());

  // 先清 URL，避免后续导航把无效 token 带进 redirect
  history.replaceState({}, document.title, location.pathname);

  const ok = await authStore.loginByToken({ token });

  // 失败时 authStore.resetStore 已接管跳转
  if (!ok) return;

  router.replace({ path: isBind ? '/settings' : '/', query });
}

onMounted(() => {
  handleOAuthCallback();
});
</script>

<template>
  <div class="front-layout">
    <header class="front-header" :class="{ 'front-header--fixed': isFixedHeader }">
      <RouterLink to="/home" class="front-logo">
        <span class="front-logo-mark">
          <SystemLogo class="size-22px" />
        </span>
        <h1 class="front-title">{{ userStore.config?.site?.title || 'Stb 图床' }}</h1>
      </RouterLink>

      <div class="front-menu-wrap">
        <NMenu mode="horizontal" :value="activeKey" :options="menus" @update:value="handleMenuSelect" />
      </div>

      <div class="front-actions">
        <NButton quaternary circle @click="toggleDarkMode">
          <template #icon>
            <SvgIcon :icon="themeStore.darkMode ? 'mdi:weather-sunny' : 'mdi:weather-night'" />
          </template>
        </NButton>

        <NButton v-if="!isLoggedIn" type="primary" @click="router.push('/login')">
          注册 / 登录
        </NButton>

        <NDropdown v-else trigger="click" placement="bottom-end" :options="userMenuOptions" @select="onSelectUserMenu">
          <div class="front-user">
            <NAvatar :size="32" :src="avatarSrc" round>
              {{ userStore.user?.username?.slice(0, 1) || 'U' }}
            </NAvatar>
          </div>
        </NDropdown>
      </div>
    </header>

    <main class="front-content" :class="{ 'front-content--fixed-header': isFixedHeader }">
      <RouterView />
    </main>

    <footer class="front-footer">
      All rights reserved © {{ year }} {{ APP_VERSION }}
      <NButton text tag="a" href="https://github.com/setube/stb" target="_blank" type="primary">
        Stb
      </NButton>
    </footer>
  </div>
</template>

<style lang="scss" scoped>
.front-layout {
  --front-header-h: 62px;
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  isolation: isolate;
  background:
    radial-gradient(1100px 520px at 8% -8%, rgba(79, 140, 255, 0.12), transparent 62%),
    radial-gradient(900px 460px at 100% 0%, rgba(124, 92, 255, 0.1), transparent 58%),
    var(--bg-color, #f7f9fc);
}

.front-header {
  position: sticky;
  top: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: 16px;
  height: var(--front-header-h);
  padding: 0 24px;
  background: rgba(255, 255, 255, 0.72);
  border-bottom: 1px solid rgba(15, 23, 42, 0.06);
  box-shadow: 0 1px 0 rgba(15, 23, 42, 0.03), 0 12px 32px -28px rgba(15, 23, 42, 0.5);
  backdrop-filter: saturate(180%) blur(14px);
}

// 首页：导航栏固定在视口顶部，滚动时不跟随滑出
.front-header--fixed {
  position: fixed;
  top: 0;
  right: 0;
  left: 0;
  width: 100%;
}

// 头部改为 fixed 后脱离文档流，内容区补回头部高度
.front-content--fixed-header {
  padding-top: var(--front-header-h);
}

.front-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
  text-decoration: none;
  color: inherit;
}

.front-logo-mark {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 11px;
  background: linear-gradient(135deg, #4f8cff 0%, #7c5cff 100%);
  box-shadow: 0 8px 18px -8px rgba(79, 140, 255, 0.9);
}

.front-title {
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--stb-primary-text, #1668dc);
  white-space: nowrap;
}

.front-menu-wrap {
  flex: 1;
  min-width: 0;
  overflow-x: auto;

  :deep(.n-menu--horizontal) {
    margin-left: 8px;
    border-bottom: 0;
  }

  :deep(.n-menu-item-content) {
    border-radius: 999px;
    transition: background-color 0.2s ease;
  }

  :deep(.n-menu-item-content--selected) {
    background: rgba(79, 140, 255, 0.1);
  }

  :deep(.n-menu-item-content-header) {
    font-weight: 600;
  }
}

.front-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

.front-user {
  display: flex;
  align-items: center;
  cursor: pointer;
  padding: 2px;
  border-radius: 999px;
  box-shadow: 0 0 0 1px rgba(79, 140, 255, 0.35);
  transition: box-shadow 0.2s ease;

  &:hover {
    box-shadow: 0 0 0 2px rgba(79, 140, 255, 0.55);
  }
}

.front-content {
  flex: 1;
}

@media (max-width: 640px) {
  .front-layout {
    --front-header-h: 104px;
  }

  .front-header {
    flex-wrap: wrap;
    align-content: center;
    gap: 2px 10px;
    padding: 8px 12px;
  }

  .front-logo {
    order: 1;
    flex: 1 1 auto;
  }

  .front-title {
    font-size: 15px;
  }

  .front-actions {
    order: 2;
    margin-left: auto;
    gap: 4px;
  }

  .front-menu-wrap {
    order: 3;
    flex: 1 1 100%;
  }

  .front-menu-wrap :deep(.n-menu--horizontal) {
    margin-left: 0;
  }

  .front-footer {
    padding: 18px 12px;
  }
}

.front-footer {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 22px 16px;
  font-size: 13px;
  color: var(--stb-text-3);
  border-top: 1px solid rgba(15, 23, 42, 0.05);
}

:global(html.dark .front-layout ){
  background:
    radial-gradient(1100px 520px at 8% -8%, rgba(79, 140, 255, 0.16), transparent 62%),
    radial-gradient(900px 460px at 100% 0%, rgba(124, 92, 255, 0.14), transparent 58%),
    var(--bg-color, #101014);
}

:global(html.dark .front-header ){
  background: rgba(18, 24, 38, 0.72);
  border-bottom-color: rgba(255, 255, 255, 0.08);
  box-shadow: 0 12px 32px -28px rgba(0, 0, 0, 0.9);
}

:global(html.dark .front-menu-wrap) :deep(.n-menu-item-content--selected) {
  background: rgba(124, 160, 255, 0.16);
}

:global(html.dark .front-menu-wrap) :deep(.n-menu-item-content--selected .n-menu-item-content-header) {
  --n-item-text-color-active: #6ea8ff;
  color: #6ea8ff;
}

:global(html.dark .front-footer ){
  border-top-color: rgba(255, 255, 255, 0.06);
}
</style>
