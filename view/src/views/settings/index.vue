<template>
  <div class="settings-page">
    <NCard title="个人设置">
      <NTabs v-model:value="activeKey" type="line">
        <NTabPane name="basic" tab="基本信息">
          <NForm label-placement="left" label-width="80">
            <NFormItem label="">
              <div class="avatar-upload">
                <NAvatar :size="100" :src="avatarUrl" />
                <input ref="avatarInputRef" type="file" accept="image/*" style="display: none" @change="handleAvatarChange" />
                <NButton type="primary" :loading="loading" @click="triggerAvatarUpload">
                  {{ userStore.user?.avatar ? '更换头像' : '上传头像' }}
                </NButton>
              </div>
            </NFormItem>
            <NFormItem label="用户名">
              <NInput :value="userStore.user?.username" disabled>
                <template #prefix>
                  <UserOutlined />
                </template>
              </NInput>
            </NFormItem>
            <NFormItem label="邮箱">
              <NInput :value="userStore.user?.email" disabled>
                <template #prefix>
                  <MailOutlined />
                </template>
              </NInput>
            </NFormItem>
          </NForm>
        </NTabPane>
        <NTabPane name="password" tab="修改密码">
          <NForm ref="passwordFormRef" :model="passwordForm" :rules="passwordRules" label-placement="left" label-width="100" @submit.prevent>
            <NFormItem label="当前密码" path="oldPassword">
              <NInput type="password" v-model:value="passwordForm.oldPassword" show-password-on="click" placeholder="请输入当前密码">
                <template #prefix>
                  <LockOutlined />
                </template>
              </NInput>
            </NFormItem>
            <NFormItem label="新密码" path="newPassword">
              <NInput type="password" v-model:value="passwordForm.newPassword" show-password-on="click" placeholder="请输入新密码">
                <template #prefix>
                  <LockOutlined />
                </template>
              </NInput>
            </NFormItem>
            <NFormItem label="确认密码" path="confirmPassword">
              <NInput type="password" v-model:value="passwordForm.confirmPassword" show-password-on="click" placeholder="请确认新密码">
                <template #prefix>
                  <LockOutlined />
                </template>
              </NInput>
            </NFormItem>
            <NFormItem>
              <NButton
                type="primary"
                :disabled="!passwordForm.oldPassword || !passwordForm.newPassword || !passwordForm.confirmPassword"
                :loading="loading"
                @click="handlePasswordSubmit"
              >
                修改密码
              </NButton>
            </NFormItem>
          </NForm>
        </NTabPane>
        <NTabPane name="email" tab="修改邮箱">
          <NForm ref="emailFormRef" :model="emailForm" :rules="emailRules" label-placement="left" label-width="100" @submit.prevent>
            <NFormItem label="新邮箱" path="newEmail">
              <NInput v-model:value="emailForm.newEmail" placeholder="请输入新邮箱">
                <template #prefix>
                  <MailOutlined />
                </template>
              </NInput>
            </NFormItem>
            <NFormItem label="验证码" path="code">
              <div class="code-row">
                <NInput v-model:value="emailForm.code" placeholder="请输入验证码">
                  <template #prefix>
                    <SafetyOutlined />
                  </template>
                </NInput>
                <NButton :disabled="!!countdown || !emailForm.newEmail" @click="handleSendCode">
                  {{ countdown ? `${countdown}s后重试` : '获取验证码' }}
                </NButton>
              </div>
            </NFormItem>
            <NFormItem>
              <NButton type="primary" :disabled="!emailForm.newEmail || !emailForm.code" :loading="loading" @click="handleEmailSubmit">
                修改邮箱
              </NButton>
            </NFormItem>
          </NForm>
        </NTabPane>
        <NTabPane v-if="oauthEnabled" name="bind" tab="账号绑定">
          <div class="social-accounts">
            <h3 class="section-title">社交账号绑定</h3>
            <div class="accounts-grid">
              <div v-for="provider in enabledProviders" :key="provider.key" class="account-card" :class="provider.key">
                <div class="account-icon" />
                <div class="account-info">
                  <h4>{{ provider.label }}</h4>
                  <template v-if="oauthAccounts[provider.key]?.id">
                    <p class="account-name">{{ oauthAccounts[provider.key].username || oauthAccounts[provider.key].email }}</p>
                    <NButton size="small" type="error" quaternary @click="handleUnbind(provider.key)">解绑账号</NButton>
                  </template>
                  <template v-else>
                    <NButton size="small" type="primary" @click="handleBind(provider.key)">绑定账号</NButton>
                  </template>
                </div>
              </div>
            </div>
          </div>
        </NTabPane>
      </NTabs>
    </NCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onUnmounted, reactive, ref, watch } from 'vue';
import { UserOutlined, MailOutlined, LockOutlined, SafetyOutlined } from '@ant-design/icons-vue';
import type { FormInst, FormRules } from 'naive-ui';
import { useUserStore } from '@/stores/user';
import { resolveImageUrl } from '@/stores/formatDate';
import axios from '@/stores/axios';
import qs from 'qs';

interface OAuthAccount {
  id?: string;
  username?: string;
  email?: string;
}

const userStore = useUserStore();

const activeKey = ref('basic');
const loading = ref(false);
const countdown = ref(0);
const avatarInputRef = ref<HTMLInputElement>();
const passwordFormRef = ref<FormInst | null>(null);
const emailFormRef = ref<FormInst | null>(null);
let countdownTimer: ReturnType<typeof setInterval> | null = null;

const passwordForm = reactive({
  oldPassword: '',
  newPassword: '',
  confirmPassword: ''
});

const emailForm = reactive({
  newEmail: '',
  code: ''
});

const avatarUrl = computed(() => resolveImageUrl(userStore.config?.site?.url, userStore.user?.avatar));

const oauthEnabled = computed(() => !!(userStore.config as Record<string, any>)?.oauth?.enabled);

const oauthAccounts = computed<Record<string, OAuthAccount>>(() => ((userStore.user as Record<string, any>)?.oauth as Record<string, OAuthAccount>) || {});

const enabledProviders = computed(() => {
  const oauth = (userStore.config as Record<string, any>)?.oauth;
  if (!oauth) return [];
  return [
    { key: 'github', label: 'GitHub' },
    { key: 'google', label: 'Google' },
    { key: 'linuxdo', label: 'Linux DO' }
  ].filter(item => oauth[item.key]?.enabled);
});

const passwordRules: FormRules = {
  oldPassword: { required: true, message: '请输入当前密码', trigger: 'input' },
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'input' },
    { min: 6, message: '密码长度不能小于6位', trigger: 'input' }
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'input' },
    { validator: (_rule, value) => value === passwordForm.newPassword || new Error('两次输入的密码不一致'), trigger: 'input' }
  ]
};

const emailRules: FormRules = {
  newEmail: [
    { required: true, message: '请输入新邮箱', trigger: 'input' },
    { type: 'email', message: '请输入有效的邮箱地址', trigger: 'input' }
  ],
  code: { required: true, message: '请输入验证码', trigger: 'input' }
};

const triggerAvatarUpload = () => {
  avatarInputRef.value?.click();
};

const handleAvatarChange = async (event: Event) => {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    window.$message?.error('只能上传图片文件!');
    return;
  }
  if (file.size / 1024 / 1024 >= 2) {
    window.$message?.error('图片大小不能超过 2MB!');
    return;
  }
  try {
    loading.value = true;
    const formData = new FormData();
    formData.append('image', file);
    const { data } = await axios.post('/api/upload-avatar', formData);
    if (userStore.user) {
      userStore.user.avatar = data.avatar;
    }
    window.$message?.success('头像更新成功');
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '上传失败');
  } finally {
    loading.value = false;
  }
};

const handlePasswordSubmit = async () => {
  try {
    await passwordFormRef.value?.validate();
  } catch {
    return;
  }
  try {
    loading.value = true;
    await axios.post('/api/auth/change-password', qs.stringify(passwordForm));
    window.$message?.success('密码修改成功');
    passwordForm.oldPassword = '';
    passwordForm.newPassword = '';
    passwordForm.confirmPassword = '';
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '密码修改失败');
  } finally {
    loading.value = false;
  }
};

const handleSendCode = async () => {
  if (!(userStore.config as Record<string, any>)?.smtp?.enabled) {
    window.$message?.warning('SMTP功能未开启, 请联系管理员');
    return;
  }
  try {
    await axios.post('/api/auth/user/send-code', qs.stringify({ email: emailForm.newEmail, type: 'email' }));
    window.$message?.success('验证码已发送');
    countdown.value = 60;
    if (countdownTimer) clearInterval(countdownTimer);
    countdownTimer = setInterval(() => {
      countdown.value -= 1;
      if (countdown.value <= 0 && countdownTimer) {
        clearInterval(countdownTimer);
        countdownTimer = null;
      }
    }, 1000);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '发送验证码失败');
  }
};

const handleEmailSubmit = async () => {
  try {
    await emailFormRef.value?.validate();
  } catch {
    return;
  }
  try {
    loading.value = true;
    await axios.post('/api/auth/user/verify-code', qs.stringify({ email: emailForm.newEmail, code: emailForm.code }));
    window.$message?.success('邮箱修改成功');
    emailForm.newEmail = '';
    emailForm.code = '';
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '邮箱修改失败');
  } finally {
    loading.value = false;
  }
};

const handleBind = async (type: string) => {
  const oauth = (userStore.config as Record<string, any>)?.oauth;
  if (!oauth?.enabled) {
    window.$message?.error('社会化登录功能未启用');
    return;
  }
  try {
    const { data } = await axios.post('/oauth/bind', qs.stringify({ type, userId: userStore.user?._id, redirectUrl: location.href }));
    location.href = data.authUrl;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '绑定失败');
  }
};

const handleUnbind = async (type: string) => {
  try {
    await axios.post('/oauth/unbind', qs.stringify({ type, userId: userStore.user?._id }));
    window.$message?.success('解绑成功');
    location.reload();
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '解绑失败');
  }
};

watch(oauthEnabled, enabled => {
  if (!enabled && activeKey.value === 'bind') {
    activeKey.value = 'basic';
  }
}, { immediate: true });

onUnmounted(() => {
  if (countdownTimer) clearInterval(countdownTimer);
});
</script>

<style scoped>
.settings-page {
  max-width: 720px;
  margin: 0 auto;
}

.avatar-upload {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}

.code-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.social-accounts {
  padding: 8px 0;
}

.section-title {
  font-size: 1.25rem;
  color: var(--text-color, #1a1a1a);
  margin-bottom: 24px;
  font-weight: 600;
}

.accounts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 20px;
}

.account-card {
  display: flex;
  align-items: center;
  padding: 20px;
  border: 1px solid var(--border-color, #efeff5);
  border-radius: 8px;
  transition: all 0.3s ease;
}

.account-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgb(0 0 0 / 8%);
}

.account-icon {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  margin-right: 16px;
  background: #888;
}

.account-card.github .account-icon {
  background: #24292e;
}

.account-card.google .account-icon {
  background: #4285f4;
}

.account-card.linuxdo .account-icon {
  background: #fcc624;
}

.account-info {
  flex: 1;
}

.account-info h4 {
  margin: 0 0 8px;
  font-size: 1rem;
  color: var(--text-color, #1a1a1a);
}

.account-name {
  margin: 0 0 12px;
  color: var(--text-color-3, #666);
}
</style>
