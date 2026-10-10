import { ref, computed, onBeforeUnmount } from 'vue';

// 全站响应式断点：手机 <768 / 平板 768-1199 / 桌面 >=1200，与 App.vue 侧栏收起线一致
export const BREAKPOINTS = {
  MOBILE: 768,
  TABLET: 1200
};

interface SafeMediaQueryList {
  matches: boolean;
  addEventListener?: (type: string, listener: () => void) => void;
  removeEventListener?: (type: string, listener: () => void) => void;
  addListener?: (listener: () => void) => void;
  removeListener?: (listener: () => void) => void;
}

const noopMedia: SafeMediaQueryList = {
  matches: false,
  addEventListener: () => {},
  removeEventListener: () => {},
  addListener: () => {},
  removeListener: () => {}
};

const safeMatchMedia = (query: string): SafeMediaQueryList => {
  if (typeof window === 'undefined' || !window.matchMedia) return noopMedia;
  return window.matchMedia(query);
};

// 组件内使用：卸载时自动注销监听；matchMedia 不可用时回退桌面档
export const useBreakpoint = () => {
  const mobileQuery = safeMatchMedia(`(max-width: ${BREAKPOINTS.MOBILE - 0.02}px)`);
  const desktopQuery = safeMatchMedia(`(min-width: ${BREAKPOINTS.TABLET}px)`);
  const isMobile = ref(mobileQuery.matches);
  const isDesktop = ref(desktopQuery.matches);
  const isTablet = computed(() => !isMobile.value && !isDesktop.value);

  const onChange = () => {
    isMobile.value = mobileQuery.matches;
    isDesktop.value = desktopQuery.matches;
  };
  mobileQuery.addEventListener?.('change', onChange);
  desktopQuery.addEventListener?.('change', onChange);
  // 老浏览器 matchMedia 仅有 addListener
  mobileQuery.addListener?.(onChange);
  desktopQuery.addListener?.(onChange);

  onBeforeUnmount(() => {
    mobileQuery.removeEventListener?.('change', onChange);
    desktopQuery.removeEventListener?.('change', onChange);
    mobileQuery.removeListener?.(onChange);
    desktopQuery.removeListener?.(onChange);
  });

  return { isMobile, isTablet, isDesktop };
};
