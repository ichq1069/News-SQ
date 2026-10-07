<template>
  <div class="auth-page">
    <div class="auth-brand">
      <div class="brand-logo">S</div>
      <h1 class="brand-title">{{ siteTitle }}</h1>
      <p class="brand-slogan">{{ siteSlogan }}</p>
      <ul class="brand-points">
        <li>创建账号，上传你的第一张图片</li>
        <li>私域相册与访问审批，掌控每一份分享</li>
        <li>关注喜欢的相册，动态第一时间到达</li>
      </ul>
    </div>

    <div class="auth-card">
      <div class="card-head">
        <h2>创建账号</h2>
        <p>注册即刻开始管理你的媒体库</p>
      </div>
      <a-form :model="form" @finish="handleSubmit">
        <a-form-item name="username" :rules="rules.username">
          <a-input v-model:value="form.username" placeholder="请输入用户名" size="large">
            <template #prefix>
              <UserOutlined />
            </template>
          </a-input>
        </a-form-item>
        <a-form-item name="email" :rules="rules.email">
          <a-input v-model:value="form.email" placeholder="请输入邮箱" size="large">
            <template #prefix>
              <MailOutlined />
            </template>
          </a-input>
        </a-form-item>
        <a-form-item v-if="userStore?.config?.smtp?.enabled" name="code" :rules="rules.code">
          <a-input-group compact>
            <a-input v-model:value="form.code" placeholder="请输入验证码" style="width: calc(100% - 120px)">
              <template #prefix>
                <SafetyOutlined />
              </template>
            </a-input>
            <a-button :disabled="!form.email || !!countdown" style="width: 120px" @click="handleSendCode">
              {{ countdown ? `${countdown}s后重试` : '获取验证码' }}
            </a-button>
          </a-input-group>
        </a-form-item>
        <a-form-item name="password" :rules="rules.password">
          <a-input-password v-model:value="form.password" placeholder="请输入密码" size="large">
            <template #prefix>
              <LockOutlined />
            </template>
          </a-input-password>
          <div class="pwd-strength" v-if="form.password">
            <a-progress
              :percent="pwdPercent"
              :show-info="false"
              :stroke-color="pwdColor"
              size="small"
            />
            <span class="pwd-label" :style="{ color: pwdColor }">{{ pwdLabel }}</span>
          </div>
        </a-form-item>
        <a-form-item name="confirmPassword" :rules="rules.confirmPassword">
          <a-input-password v-model:value="form.confirmPassword" placeholder="请确认密码" size="large">
            <template #prefix>
              <LockOutlined />
            </template>
          </a-input-password>
        </a-form-item>
        <a-form-item name="inviteCode" :rules="rules.inviteCode" v-if="userStore?.config?.site?.inviteCodeRequired">
          <a-input v-model:value="form.inviteCode" placeholder="请输入邀请码" size="large">
            <template #prefix>
              <GiftOutlined />
            </template>
          </a-input>
        </a-form-item>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="loading" :disabled="isSubmitDisabled" size="large" block>
            注册
          </a-button>
        </a-form-item>
        <a-form-item class="foot-links">
          <router-link to="/login">已有账号？去登录</router-link>
          <span class="sep">·</span>
          <router-link to="/reset-password">找回密码</router-link>
        </a-form-item>
      </a-form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { message } from 'ant-design-vue'
import { UserOutlined, MailOutlined, LockOutlined, SafetyOutlined, GiftOutlined } from '@ant-design/icons-vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import qs from 'qs'

defineOptions({
  name: 'Register'
})

const router = useRouter()
const userStore = useUserStore()
const loading = ref(false)
const countdown = ref(0)

const siteTitle = computed(() => userStore.config?.site?.title || 'Stb 图床')
const siteSlogan = computed(() => userStore.config?.site?.description || '快速、安全的图片与视频托管分享')

const form = reactive({
  username: '',
  email: '',
  code: '',
  password: '',
  confirmPassword: '',
  inviteCode: ''
})

// 密码强度：长度 / 大小写 / 数字 / 符号 四因子
const pwdScore = computed(() => {
  const p = form.password
  if (!p) return 0
  let s = 0
  if (p.length >= 8) s++
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++
  if (/\d/.test(p)) s++
  if (/[^a-zA-Z0-9]/.test(p)) s++
  return s
})
const pwdLabel = computed(() => ['', '弱', '中', '中', '强'][pwdScore.value] || '弱')
const pwdPercent = computed(() => [0, 25, 55, 80, 100][pwdScore.value] || 0)
const pwdColor = computed(() => ['#e5e7eb', '#ef4444', '#f59e0b', '#f59e0b', '#22c55e'][pwdScore.value] || '#ef4444')

const isSubmitDisabled = computed(() => {
  let disabled = !form.username || !form.email || !form.password || !form.confirmPassword
  if (userStore?.config?.smtp?.enabled) {
    disabled = disabled || !form.code
  }
  if (userStore?.config?.site?.inviteCodeRequired) {
    disabled = disabled || !form.inviteCode
  }
  return disabled
})

// 验证确认密码
const validateConfirmPassword = async (rule, value) => {
  if (value !== form.password) {
    throw new Error('两次输入的密码不一致')
  }
}

const rules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 20, message: '用户名长度应在3-20个字符之间', trigger: 'blur' }
  ],
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    { type: 'email', message: '请输入有效的邮箱地址', trigger: 'blur' }
  ],
  code: [
    { required: true, message: '请输入验证码', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码长度不能小于6位', trigger: 'blur' }
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'blur' },
    { validator: validateConfirmPassword, trigger: 'blur' }
  ],
  inviteCode: [
    { required: true, message: '请输入邀请码', trigger: 'blur' }
  ]
}

// 发送验证码
const handleSendCode = async () => {
  if (!form.email) {
    message.error('请先输入邮箱')
    return
  }
  try {
    await axios.post('/api/auth/register/send-code', qs.stringify({
      email: form.email,
      username: form.username
    }))
    message.success('验证码已发送到您的邮箱')
    countdown.value = 60
    const timer = setInterval(() => {
      countdown.value--
      if (countdown.value <= 0) {
        clearInterval(timer)
      }
    }, 1000)
  } catch ({ response }) {
    message.error(response.data.error || '发送验证码失败')
  }
}

// 注册
const handleSubmit = async () => {
  try {
    loading.value = true
    const { data } = await axios.post('/api/auth/register', {
      username: form.username,
      password: form.password,
      email: form.email,
      code: form.code,
      ip: userStore.ip,
      inviteCode: form.inviteCode
    })
    userStore.token = data.token
    userStore.user = data.user
    message.success('注册成功')
    router.push('/')
  } catch ({ response }) {
    message.error(response?.data?.error || '注册失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  const params = new URLSearchParams(location.search)
  if (params.get('oauth')) {
    // 清除 URL 中的参数
    history.replaceState({}, document.title, location.pathname)
    message.error('请注册后再使用本功能')
  }
})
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

.pwd-strength {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
}

.pwd-strength :deep(.ant-progress) {
  flex: 1;
}

.pwd-label {
  font-size: 12px;
  min-width: 16px;
}

.foot-links {
  text-align: center;
}

.sep {
  margin: 0 8px;
  color: #cbd5e1;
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
    margin: 3vh auto;
    padding: 28px 22px 24px;
  }
}
</style>
