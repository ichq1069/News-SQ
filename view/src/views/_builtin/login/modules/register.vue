<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { useFormRules, useNaiveForm } from '@/hooks/common/form';
import { useRouterPush } from '@/hooks/common/router';
import { useAuthStore } from '@/store/modules/auth';
import { useUserStore } from '@/stores/user';
import { fetchRegister, fetchRegisterSendCode } from '@/service/api';

defineOptions({
  name: 'Register'
});

const { routerPush, toggleLoginModule } = useRouterPush();
const authStore = useAuthStore();
const userStore = useUserStore();
const { formRef, validate } = useNaiveForm();

const loading = ref(false);
const countdown = ref(0);

interface FormModel {
  username: string;
  email: string;
  code: string;
  password: string;
  confirmPassword: string;
  inviteCode: string;
}

const model: FormModel = reactive({
  username: '',
  email: '',
  code: '',
  password: '',
  confirmPassword: '',
  inviteCode: ''
});

const siteConfig = computed(() => userStore.config?.site);
const smtpEnabled = computed(() => !!userStore.config?.smtp?.enabled);
// 注册方式：以 registration.mode 为准，无该字段时按旧配置回退
const registrationMode = computed<'direct' | 'verify_code' | 'invite_code'>(() => {
  const mode = userStore.config?.registration?.mode;
  if (mode) return mode;
  return siteConfig.value?.inviteCodeRequired ? 'invite_code' : 'verify_code';
});
// 需要邮箱验证码：verify_code 模式且 SMTP 可用（与后端校验一致）
const needCode = computed(() => registrationMode.value === 'verify_code' && smtpEnabled.value);
const inviteCodeRequired = computed(() => registrationMode.value === 'invite_code');

// password strength: length / case / digit / symbol, same four factors as legacy
const pwdScore = computed(() => {
  const p = model.password;
  if (!p) return 0;
  let s = 0;
  if (p.length >= 8) s += 1;
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s += 1;
  if (/\d/.test(p)) s += 1;
  if (/[^a-zA-Z0-9]/.test(p)) s += 1;
  return s;
});
const pwdLabel = computed(() => ['', '弱', '中', '中', '强'][pwdScore.value] || '弱');
const pwdPercent = computed(() => [0, 25, 55, 80, 100][pwdScore.value] || 0);
const pwdColor = computed(() => ['#e5e7eb', '#ef4444', '#f59e0b', '#f59e0b', '#22c55e'][pwdScore.value] || '#ef4444');

const isSubmitDisabled = computed(() => {
  let disabled = !model.username || !model.email || !model.password || !model.confirmPassword;
  if (needCode.value) {
    disabled = disabled || !model.code;
  }
  if (inviteCodeRequired.value) {
    disabled = disabled || !model.inviteCode;
  }
  return disabled;
});

const rules = computed<Partial<Record<keyof FormModel, App.Global.FormRule[]>>>(() => {
  const { createRequiredRule } = useFormRules();

  const confirmRule: App.Global.FormRule = {
    validator: (_rule, value: string) => value === model.password,
    trigger: ['input', 'blur'],
    message: '两次输入的密码不一致'
  };

  return {
    username: [
      createRequiredRule('请输入用户名'),
      { min: 3, max: 20, message: '用户名长度应在3-20个字符之间', trigger: ['input', 'blur'] }
    ],
    email: [createRequiredRule('请输入邮箱'), { type: 'email', message: '请输入有效的邮箱地址', trigger: ['input', 'blur'] }],
    code: needCode.value ? [createRequiredRule('请输入验证码')] : [],
    password: [createRequiredRule('请输入密码'), { min: 6, message: '密码长度不能小于6位', trigger: ['input', 'blur'] }],
    confirmPassword: [createRequiredRule('请确认密码'), confirmRule],
    inviteCode: inviteCodeRequired.value ? [createRequiredRule('请输入邀请码')] : []
  };
});

async function handleSendCode() {
  if (!model.email) {
    window.$message?.error('请先输入邮箱');
    return;
  }
  const { error } = await fetchRegisterSendCode({ email: model.email, username: model.username });
  if (error) return;
  window.$message?.success('验证码已发送到您的邮箱');
  countdown.value = 60;
  const timer = window.setInterval(() => {
    countdown.value -= 1;
    if (countdown.value <= 0) {
      window.clearInterval(timer);
    }
  }, 1000);
}

async function handleSubmit() {
  try {
    await validate();
  } catch {
    return;
  }
  loading.value = true;
  const { data, error } = await fetchRegister({
    username: model.username,
    password: model.password,
    email: model.email,
    code: model.code,
    inviteCode: model.inviteCode,
    ip: userStore.ip ?? undefined
  });
  loading.value = false;
  if (error || !data) return;
  await authStore.loginByToken(data);
  window.$message?.success('注册成功');
  await routerPush('/');
}

onMounted(() => {
  const params = new URLSearchParams(location.search);
  if (params.get('oauth')) {
    history.replaceState({}, document.title, location.pathname);
    window.$message?.error('请注册后再使用本功能');
  }
});
</script>

<template>
  <NForm ref="formRef" :model="model" :rules="rules" size="large" :show-label="false" @keyup.enter="handleSubmit">
    <NFormItem path="username">
      <NInput v-model:value="model.username" placeholder="请输入用户名" />
    </NFormItem>
    <NFormItem path="email">
      <NInput v-model:value="model.email" placeholder="请输入邮箱" />
    </NFormItem>
    <NFormItem v-if="needCode" path="code">
      <div class="w-full flex-y-center gap-8px">
        <NInput v-model:value="model.code" placeholder="请输入验证码" />
        <NButton
          class="w-120px shrink-0"
          size="large"
          :disabled="!model.email || countdown > 0"
          @click="handleSendCode"
        >
          {{ countdown ? `${countdown}s后重试` : '获取验证码' }}
        </NButton>
      </div>
    </NFormItem>
    <NFormItem path="password">
      <NInput
        v-model:value="model.password"
        type="password"
        show-password-on="click"
        placeholder="请输入密码"
      />
      <div v-if="model.password" class="pwd-strength">
        <NProgress
          class="flex-1"
          type="line"
          :percentage="pwdPercent"
          :show-indicator="false"
          :color="pwdColor"
          :rail-color="pwdColor === '#e5e7eb' ? '#e5e7eb' : '#f3f4f6'"
          :height="6"
        />
        <span class="pwd-label" :style="{ color: pwdColor }">{{ pwdLabel }}</span>
      </div>
    </NFormItem>
    <NFormItem path="confirmPassword">
      <NInput
        v-model:value="model.confirmPassword"
        type="password"
        show-password-on="click"
        placeholder="请确认密码"
      />
    </NFormItem>
    <NFormItem v-if="inviteCodeRequired" path="inviteCode">
      <NInput v-model:value="model.inviteCode" placeholder="请输入邀请码" />
    </NFormItem>
    <NSpace vertical :size="18">
      <NButton
        type="primary"
        size="large"
        round
        block
        :loading="loading"
        :disabled="isSubmitDisabled"
        @click="handleSubmit"
      >
        注册
      </NButton>
      <div class="flex-center gap-8px text-14px">
        <NButton text type="primary" @click="toggleLoginModule('pwd-login')">已有账号？去登录</NButton>
        <span class="text-#cbd5e1">·</span>
        <NButton text type="primary" @click="toggleLoginModule('reset-pwd')">找回密码</NButton>
      </div>
    </NSpace>
  </NForm>
</template>

<style scoped>
.pwd-strength {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  margin-top: 6px;
}

.pwd-label {
  font-size: 12px;
  min-width: 16px;
}
</style>
