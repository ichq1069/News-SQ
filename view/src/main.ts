import Antd from 'ant-design-vue';
import { setupVueRootValidator } from 'vite-plugin-vue-transition-root-validator/client';
import { createApp } from 'vue';
import { setupAppVersionNotification, setupDayjs, setupIconifyOffline, setupLoading, setupNProgress } from './plugins';
import './plugins/assets';
import { getLocale, setupI18n } from './locales';
import { setupStore } from './store';
import { setupRouter } from './router';
import { setupImageFade } from './directives/imageFade';
import App from './App.vue';

// 一代前端常在同一站点子路径（如 /stb-app/）下运行，后端 STB 接口统一挂在
// /api/stb 下以规避与二代 SQ 的同名路由冲突。把所有同源 /api/* 的 fetch
// 自动改写到 /api/stb/*；外部绝对地址（如云端服务）保持原样。
const nativeFetch = window.fetch.bind(window);
window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
  if (typeof input === 'string' && input.startsWith('/api/') && !input.startsWith('/api/stb/')) {
    return nativeFetch(`/api/stb${input.slice(4)}`, init);
  }
  return nativeFetch(input, init);
};

async function setupApp() {
  setupLoading();

  setupNProgress();

  setupIconifyOffline();

  setupDayjs();

  const app = createApp(App);

  // legacy-copied components render a-* tags; register Antd so they resolve
  app.use(Antd);

  setupImageFade(app);

  setupStore(app);

  await setupRouter(app);

  setupI18n(app);

  setupAppVersionNotification();

  setupVueRootValidator(app, {
    lang: getLocale() === 'zh-CN' ? 'zh' : 'en'
  });

  app.mount('#app');
}

setupApp();
