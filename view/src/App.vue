<template>
  <div class="app">
    <div v-if="!isStandalone" class="app-header">
      <div class="app-header-left">
        <div class="hamburger" v-if="!isStandalone" @click="isMenuActive = !isMenuActive">
          <MenuOutlined />
        </div>
      </div>
      <div class="app-header-right">
        <template v-if="userStore.token && !isStandalone">
          <a-dropdown :arrow="{ pointAtCenter: true }">
            <a class="user-dropdown" @click.prevent>
              <a-avatar :size="32" :src="resolveImageUrl(userStore.config.site.url, userStore.user?.avatar)">
                <template #icon>
                  <UserOutlined />
                </template>
              </a-avatar>
            </a>
            <template #overlay>
              <a-menu>
                <a-menu-item key="user" @click="router.push(`/user/${userStore.user._id}`)">
                  <UserOutlined />
                  个人主页
                </a-menu-item>
                <a-menu-item key="settings" @click="router.push('/settings')">
                  <SettingOutlined />
                  个人设置
                </a-menu-item>
                <a-menu-divider />
                <a-menu-item key="logout" @click="handleLogout">
                  <LogoutOutlined />
                  退出登录
                </a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
        </template>
      </div>
    </div>
    <a-config-provider :locale="zhCN">
      <!-- 遮罩 -->
      <div v-if="!isStandalone" class="mask" :class="{ 'mask-active': isMenuActive }" @click="isMenuActive = false"></div>
      <!-- 菜单 -->
      <div v-if="!isStandalone" class="menu" :class="{ 'menu-active': isMenuActive }">
        <div class="logo">
          <router-link to="/">
            {{ userStore.config?.site?.title }}
          </router-link>
        </div>
        <a-menu v-model:selectedKeys="selectedKeys" :open-keys="['admin']" theme="dark" mode="inline">
          <template v-for="item in menus">
            <a-menu-item v-if="item.show" :key="item.name">
              <router-link :to="item.url">
                <component v-bind:is="item.icon" />
                {{ item.title }}
              </router-link>
            </a-menu-item>
          </template>
          <a-sub-menu key="admin" v-if="userStore.user?.founder">
            <template #title>
              <span>
                <SettingOutlined />
                后台管理
              </span>
            </template>
            <a-menu-item v-for="item in adminMenus" :key="item.name">
              <router-link :to="`/admin/${item.name}`">
                {{ item.title }}
              </router-link>
            </a-menu-item>
          </a-sub-menu>
          <a-menu-item key="login" v-if="!userStore.token">
            <router-link to="/login">
              <UserOutlined />
              注册 / 登录
            </router-link>
          </a-menu-item>
          <a-menu-item key="logout" style="float: right" @click="handleLogout" v-if="userStore.token">
            <PoweroffOutlined />
            退出登录
          </a-menu-item>
        </a-menu>
      </div>
      <div :class="['content', selectedKeys, { standalone: isStandalone }]">
        <router-view />
      </div>
      <div v-if="!isSharePage" class="footer">
        All rights reserved © {{ year }} {{ appVersion }}
        <a-button class="goLink" type="link" href="https://github.com/setube/stb" target="_blank">Stb</a-button>
      </div>
    </a-config-provider>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { APP_VERSION } from './version.js'

const year = new Date(Date.now() + 8 * 3600 * 1000).getUTCFullYear()
const appVersion = APP_VERSION
import { useUserStore } from '@/stores/user'
import { resolveImageUrl } from '@/stores/formatDate'
import { getIpAddress } from '@/stores/getIp'
import axios from '@/stores/axios'
import { message } from 'ant-design-vue'
import zhCN from 'ant-design-vue/es/locale/zh_CN'
import {
  HomeOutlined,
  SettingOutlined,
  FireOutlined,
  PoweroffOutlined,
  MenuOutlined,
  UserOutlined,
  QuestionCircleOutlined,
  SmileOutlined,
  LogoutOutlined,
  AppstoreOutlined
} from '@ant-design/icons-vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const selectedKeys = ref(['home'])
const isMenuActive = ref(false)

// 抽屉打开时锁定背景滚动，关闭后恢复
watch(isMenuActive, (active) => {
  if (typeof document === 'undefined') return
  document.body.style.overflow = active ? 'hidden' : ''
})
onUnmounted(() => {
  if (typeof document !== 'undefined') document.body.style.overflow = ''
})

// /user/ 分享页与个人主页：隐藏侧边栏，作为独立单页展示
const isStandalone = computed(() => route.path.startsWith('/user/') || route.path.startsWith('/a/'))
// 分享页自带底部 Tab，隐藏全局版权页脚避免互相遮挡
const isSharePage = computed(() => ['UserPublicAlbumDetail', 'PublicAlbumShortLink'].includes(String(route.name)))
const userIp = ref({
  ipv4: '',
  ipv6: ''
})

// 定义菜单项
const menuItems = [
  { name: 'home', title: '图床首页', url: '/', icon: HomeOutlined },
  { name: 'my', title: '我的图片', url: '/my', icon: SmileOutlined },
  { name: 'gallery', title: '图片广场', url: '/gallery', icon: FireOutlined },
  { name: 'feed', title: '动态', url: '/feed', icon: AppstoreOutlined },
  { name: 'docs', title: '接口文档', url: '/docs', icon: QuestionCircleOutlined }
]

// 计算属性返回过滤后的菜单
const menus = computed(() => {
  return menuItems.map(item => ({
    ...item,
    show: userStore.menuVisibility[item.name]
  }))
})

const adminMenus = [
  { name: 'dashboard', title: '仪表盘' },
  { name: 'logs', title: '日志管理' },
  { name: 'links', title: '链接库' },
  { name: 'users', title: '用户管理' },
  { name: 'storagegroups', title: '存储组管理' },
  { name: 'images', title: '图片管理' },
  { name: 'albums', title: '相册管理' },
  { name: 'agents', title: 'AI 智能体' },
  { name: 'ai-chat', title: 'AI 对话' },
  { name: 'invitecodes', title: '邀请码管理' },
  { name: 'config', title: '系统配置' }
]

// 获取配置
const fetchConfig = async () => {
  try {
    const { data } = await axios.post('/api/auth/config')
    userStore.config = data
  } catch (error) {
    message.error(error)
  }
}

const fetchUserInfo = async () => {
  try {
    const { data } = await axios.post('/api/auth/info')
    userStore.user = data
  } catch (error) {
    message.error(error?.response?.data?.error || '获取用户信息失败')
  }
}

const handleLogout = () => {
  userStore.user = null
  userStore.token = null
  router.push('/login')
  message.warning('账号已退出')
}

const routerWatch = (url) => {
  const segments = url.split('/').filter(Boolean)
  if (['register', 'reset-password'].includes(segments[0])) return selectedKeys.value = ['login']
  selectedKeys.value = segments.length > 1 ? [segments[1]] : [segments[0] || 'home']
}

// 处理 OAuth 登录回调
const handleOAuthCallback = () => {
  const params = new URLSearchParams(location.search)
  const token = params.get('token')
  const isBind = params.get('isBind')
  if (token) {
    // 存储用户信息
    userStore.token = token
    // 清除 URL 中的参数
    history.replaceState({}, document.title, location.pathname)
    if (isBind === 'true') {
      router.push('/settings')
    } else {
      router.push('/')
    }
  }
}

watch(() => route.path, async (newPath) => {
  // 路由切换关闭移动端抽屉
  isMenuActive.value = false
  // 获取真实IP
  await getIpAddress((ip) => {
    try {
      if (/\b(?:\d{1,3}\.){3}\d{1,3}\b/.test(ip)) userIp.value.ipv4 = ip
      else if (/^(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}$/.test(ip)) userIp.value.ipv6 = ip
      userStore.ip = userIp.value
    } catch (error) {
      console.error(error)
    }
  })
  routerWatch(newPath)
})

onMounted(async () => {
  fetchConfig()
  routerWatch(location.pathname)
  handleOAuthCallback()
  if (userStore.token) {
    try {
      await fetchUserInfo()
    } catch (error) {
      handleLogout()
    }
  }
})
</script>

<style scoped>
.app {
  position: relative;
}

.app-header {
  top: 0;
  height: 60px;
  background: #001529;
  position: fixed;
  width: 100%;
  z-index: 101;
}

.app-header-left {
  float: left;
}

.app-header-right {
  float: right;
  display: flex;
  align-items: center;
  gap: 16px;
}

.hamburger {
  color: white;
  display: none;
  position: fixed;
  top: 16px;
  left: 16px;
  z-index: 1001;
  font-size: 20px;
  cursor: pointer;
}

.logo {
  height: 32px;
  margin: 16px;
  color: white;
  font-size: 18px;
  text-align: center;
  line-height: 32px;
}

.menu {
  width: 200px;
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  background: #001529;
  transition: transform 0.3s ease;
  z-index: 101;
}

.content {
  padding: 50px 0 44px 200px;
  margin-bottom: 50px;
}

.content.standalone {
  padding-left: 0;
  padding-top: 0;
  background: #0a0c10;
}

.footer {
  position: fixed;
  bottom: 0;
  width: 100%;
  text-align: center;
  padding: 10px 0;
  color: rgba(255, 255, 255, 0.65);
  background-color: #001529;
  z-index: 101;
}

.goLink {
  height: auto;
  padding: 0;
  border-radius: 0;
}

.user-dropdown {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 0 12px;
  height: 60px;
}

/* 平板及以下：侧栏收起为抽屉 */
@media (max-width: 1199.98px) {
  .menu {
    position: fixed;
    top: 60px;
    left: 0;
    height: 100vh;
    z-index: 1000;
    transform: translateX(-100%);
  }

  .mask {
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background-color: rgba(0, 0, 0, 0.45);
    z-index: 0;
    opacity: 0;
    pointer-events: none;
    transition: 0.3s;
  }

  .mask-active {
    opacity: 1;
    z-index: 100;
    pointer-events: auto;
  }

  .menu-active {
    transform: translateX(0);
  }

  .hamburger {
    display: block;
  }

  .content {
    margin-left: 0 !important;
    padding: 0;
    margin-top: 60px;
  }

  .user-dropdown {
    padding: 0 8px;
  }
}

:deep(.ant-image-img) {
  border-radius: 8px;
}

:deep(.ant-image-mask) {
  border-radius: 8px;
}

:deep(.ant-image-mask) {
  transition: 0.1s ease;
}

:deep(.ant-input-prefix) {
  color: rgba(0, 0, 0, 0.25);
}
</style>

<style>
html {
  font-size: 100%;
  overflow-y: scroll;
  -webkit-tap-highlight-color: rgba(0, 0, 0, 0);
  overflow-x: hidden;
  max-width: 100%;
  image-rendering: -webkit-optimize-contrast;
}

/* 分享页整页深底，顶部任何间隙不再露出浅色 body */
body:has(.content.standalone) {
  background-color: #0a0c10;
}

/* 主题色主按钮：修正被覆盖成透明底白边的异常样式 */
.ant-btn-primary {
  background-color: #1677ff !important;
  border-color: #1677ff !important;
  color: #fff !important;
}

body {
  margin: 0;
  padding: 0;
  overflow-x: hidden;
  color: #222;
  line-height: 1.4;
  font-family: -apple-system, BlinkMacSystemFont, Helvetica Neue, PingFang SC,
    Microsoft YaHei, Source Han Sans SC, Noto Sans CJK SC, WenQuanYi Micro Hei,
    sans-serif;
  text-rendering: optimizeLegibility;
  font-feature-settings: "liga" on;
  -webkit-font-smoothing: subpixel-antialiased;
  font-style: normal;
  background-color: #f0f2f5;
}

::-webkit-scrollbar {
  width: 6px;
  background: transparent;
}

::-webkit-scrollbar:horizontal {
  height: 6px;
}

::-webkit-scrollbar-track {
  border-radius: 10px;
}

::-webkit-scrollbar-thumb {
  background-color: #0003;
  border-radius: 10px;
  transition: all 0.2s ease-in-out;
}

::-webkit-scrollbar-thumb:hover {
  cursor: pointer;
  background-color: #0000004d;
}

p {
  margin: 0;
  padding: 0;
}

a {
  color: inherit;
  text-decoration: none;
}

img {
  max-width: 100%;
  object-fit: cover;
}

.ant-dropdown {
  width: 110px;
}

.el-table--fit {
  border-radius: 5px;
}

.ant-input-affix-wrapper {
  height: 32px;
}
</style>