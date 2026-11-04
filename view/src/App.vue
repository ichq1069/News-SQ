<script setup lang="ts">
import { computed, watch } from 'vue';
import { useRoute } from 'vue-router';
import { NConfigProvider, darkTheme } from 'naive-ui';
import { ConfigProvider as AConfigProvider, theme as antdTheme } from 'ant-design-vue';
import type { WatermarkProps } from 'naive-ui';
import { naiveDateLocales, naiveLocales } from './locales/naive';
import { useAppStore } from './store/modules/app';
import { useThemeStore } from './store/modules/theme';
import { getIpAddress } from '@/stores/getIp';
import { useUserStore } from '@/stores/user';

defineOptions({
  name: 'App'
});

const appStore = useAppStore();
const themeStore = useThemeStore();
const route = useRoute();
const userStore = useUserStore();

/** Classify the WebRTC-detected address, same regexes as legacy */
function resolveIpValue(ip: string) {
  const current = userStore.ip || {};
  if (/\b(?:\d{1,3}\.){3}\d{1,3}\b/.test(ip)) {
    userStore.ip = { ...current, ipv4: ip };
  } else if (/^(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}$/.test(ip)) {
    userStore.ip = { ...current, ipv6: ip };
  }
}

// refresh the detected IP on every navigation, like legacy App.vue
watch(
  () => route.path,
  () => {
    getIpAddress(resolveIpValue);
  },
  { immediate: true }
);

const naiveDarkTheme = computed(() => (themeStore.darkMode ? darkTheme : undefined));

const antdThemeConfig = computed(() => ({
  algorithm: themeStore.darkMode ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
  token: {
    colorPrimary: '#1668dc',
    borderRadius: 6,
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'
  }
}));

const naiveLocale = computed(() => {
  return naiveLocales[appStore.locale];
});

const naiveDateLocale = computed(() => {
  return naiveDateLocales[appStore.locale];
});

const watermarkProps = computed<WatermarkProps>(() => {
  return {
    content: themeStore.watermarkContent,
    cross: true,
    fullscreen: true,
    fontSize: 16,
    lineHeight: 16,
    width: 384,
    height: 384,
    xOffset: 12,
    yOffset: 60,
    rotate: -15,
    zIndex: 9999
  };
});
</script>

<template>
  <NConfigProvider
    :theme="naiveDarkTheme"
    :theme-overrides="themeStore.naiveTheme"
    :locale="naiveLocale"
    :date-locale="naiveDateLocale"
    class="h-full"
  >
    <AConfigProvider :theme="antdThemeConfig">
      <AppProvider>
        <RouterView class="bg-layout" />
        <NWatermark v-if="themeStore.watermark.visible" v-bind="watermarkProps" />
      </AppProvider>
    </AConfigProvider>
  </NConfigProvider>
</template>

<style scoped></style>
