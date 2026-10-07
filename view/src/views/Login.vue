<template>
  <div class="auth-page">
    <div class="auth-brand">
      <div class="brand-logo">S</div>
      <h1 class="brand-title">{{ siteTitle }}</h1>
      <p class="brand-slogan">{{ siteSlogan }}</p>
      <ul class="brand-points">
        <li>安全私域分享，白名单与审批双重把关</li>
        <li>多存储源极速上传，图墙瀑布流浏览</li>
        <li>关注动态与相册订阅，随时掌握新作</li>
      </ul>
    </div>

    <div class="auth-card">
      <div class="card-head">
        <h2>欢迎回来</h2>
        <p>登录你的账号，继续管理相册</p>
      </div>
      <a-form :model="formState" @finish="handleSubmit" layout="vertical">
        <a-form-item label="用户名" name="username" :rules="[{ required: true, message: '请输入用户名' }]">
          <a-input
            v-model:value="formState.username"
            placeholder="请输入用户名"
            size="large"
            allow-clear
            @change="onUsernameChange"
          >
            <template #prefix>
              <UserOutlined />
            </template>
          </a-input>
        </a-form-item>
        <a-form-item label="密码" name="password" :rules="[{ required: true, message: '请输入密码' }]">
          <a-input-password v-model:value="formState.password" placeholder="请输入密码" size="large">
            <template #prefix>
              <LockOutlined />
            </template>
          </a-input-password>
        </a-form-item>
        <!-- 滑块验证码 -->
        <a-form-item label="安全验证" required name="captcha" v-if="captchaShow">
          <Captcha v-model:value="formState.captcha" />
        </a-form-item>

        <div class="form-extras">
          <a-button type="link" size="small" @click="router.push('/reset-password')">忘记密码？</a-button>
        </div>

        <a-form-item>
          <a-space direction="vertical" :size="10" style="width: 100%">
            <a-button
              type="primary"
              html-type="submit"
              size="large"
              block
              :disabled="!formState.username || !formState.password || (captchaShow && !formState.captcha)"
            >
              登录账号
            </a-button>
            <a-button
              v-if="userStore.config?.site?.register"
              size="large"
              block
              @click="router.push('/register')"
            >
              注册新账号
            </a-button>
          </a-space>
        </a-form-item>

        <template v-if="userStore?.config?.oauth?.enabled">
          <a-divider v-if="userStore?.config?.oauth?.github?.enabled || userStore?.config?.oauth?.google?.enabled || userStore?.config?.oauth?.linuxdo?.enabled">其他方式登录</a-divider>
          <a-space :size="12" wrap>
            <a-button v-if="userStore?.config?.oauth?.github?.enabled" @click="handleBind('github')">
              <GithubOutlined />
              GitHub
            </a-button>
            <a-button v-if="userStore?.config?.oauth?.google?.enabled" @click="handleBind('google')">
              <GoogleOutlined />
              Google
            </a-button>
            <a-button v-if="userStore?.config?.oauth?.linuxdo?.enabled" @click="handleBind('linuxdo')">
              <span class="anticon">
                <img class="linuxdo" :src="LinuxdoOutlined" alt="Linux Do" />
              </span>
              Linux Do
            </a-button>
          </a-space>
        </template>
      </a-form>
    </div>
  </div>
</template>

<script setup>
import { reactive, computed } from 'vue'
import { message } from 'ant-design-vue'
import { UserOutlined, LockOutlined, GithubOutlined, GoogleOutlined } from '@ant-design/icons-vue'
import { useRouter, useRoute } from 'vue-router'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import Captcha from '@/components/Captcha.vue'
import LinuxdoOutlined from '@/assets/linuxdo.svg'

defineOptions({
  name: 'Login'
})

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const captchaShow = computed(() => userStore?.config?.site?.captcha)
const siteTitle = computed(() => userStore.config?.site?.title || 'Stb 图床')
const siteSlogan = computed(() => userStore.config?.site?.description || '快速、安全的图片与视频托管分享')

const LAST_USER_KEY = 'stb_last_username'
const formState = reactive({
  username: localStorage.getItem(LAST_USER_KEY) || '',
  password: ''
})

const onUsernameChange = (e) => {
  if (!e?.target?.value) {
    try { localStorage.removeItem(LAST_USER_KEY) } catch { /* 忽略 */ }
  }
}

// 登录成功后消费 redirect（仅允许站内相对路径，防开放重定向）
const resolveRedirect = () => {
  const raw = route.query.redirect
  if (typeof raw === 'string' && raw.startsWith('/') && !raw.startsWith('//') && !raw.includes('\\')) {
    return raw
  }
  return '/'
}

const handleSubmit = async () => {
  try {
    const { data } = await axios.post('/api/auth/login', formState)
    userStore.token = data.token
    userStore.user = data.user
    if (formState.username) {
      try { localStorage.setItem(LAST_USER_KEY, formState.username) } catch { /* 忽略 */ }
    }
    const target = resolveRedirect()
    router.push(target)
    message.success('登录成功')
  } catch ({ response }) {
    message.error(response?.data?.error || '登录失败')
  }
}

const handleBind = (type) => {
  const { oauth, site } = userStore?.config
  if (!oauth.enabled) {
    message.error('社会化登录功能未启用')
    return
  }
  if (!oauth[type]?.enabled) {
    message.error(`${type}登录功能未启用`)
    return
  }
  location.href = `${site.url}/oauth/${type}?redirectUrl=${encodeURIComponent(location.href)}`
}
</script>

<style scoped>
.auth-page {
  position: fixed;
  inset: 0;
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  align-items: center;
  background:
    radial-gradient(1000px 500px at 10% -10%, rgba(99, 102, 241, 0.35), transparent 60%),
    radial-gradient(800px 400px at 110% 110%, rgba(56, 189, 248, 0.18), transparent 55%),
    linear-gradient(135deg, #0f172a 0%, #1e1b4b 55%, #172554 100%);
  overflow-y: auto;
}

.auth-brand {
  padding: 48px 64px;
  color: #e2e8f0;
}

.brand-logo {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 26px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  box-shadow: 0 10px 30px rgba(99, 102, 241, 0.45);
  margin-bottom: 24px;
}

.brand-title {
  margin: 0 0 12px;
  font-size: 40px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: #f8fafc;
}

.brand-slogan {
  margin: 0 0 32px;
  font-size: 16px;
  line-height: 1.7;
  color: #94a3b8;
}

.brand-points {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.brand-points li {
  position: relative;
  padding-left: 26px;
  font-size: 14.5px;
  color: #cbd5e1;
}

.brand-points li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 6px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: rgba(99, 102, 241, 0.25);
  border: 3px solid #6366f1;
  box-sizing: border-box;
}

.auth-card {
  width: min(430px, calc(100vw - 40px));
  margin: 40px auto;
  padding: 36px 34px 30px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.97);
  box-shadow: 0 24px 60px rgba(2, 6, 23, 0.45);
}

.card-head {
  margin-bottom: 22px;
}

.card-head h2 {
  margin: 0 0 6px;
  font-size: 24px;
  color: #0f172a;
}

.card-head p {
  margin: 0;
  font-size: 13.5px;
  color: #64748b;
}

.form-extras {
  display: flex;
  justify-content: flex-end;
  margin-top: -6px;
  margin-bottom: 4px;
}

.linuxdo {
  width: 14px;
  height: 14px;
  vertical-align: -2px;
}

@media screen and (max-width: 1023.98px) {
  .auth-page {
    display: block;
    padding: 28px 0;
  }

  .auth-brand {
    display: none;
  }

  .auth-card {
    margin: 4vh auto;
    padding: 28px 22px 24px;
  }
}
</style>
