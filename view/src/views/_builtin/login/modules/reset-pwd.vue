<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import { useFormRules, useNaiveForm } from '@/hooks/common/form';
import { useRouterPush } from '@/hooks/common/router';
import { useUserStore } from '@/stores/user';
import { fetchResetPassword, fetchSendResetCode, fetchVerifyResetCode } from '@/service/api';

defineOptions({
  name: 'ResetPwd'
});

const { toggleLoginModule } = useRouterPush();
const userStore = useUserStore();
const { formRef, validate } = useNaiveForm();

const currentStep = ref(0);
const loading = ref(false);
const resetToken = ref('');

const emailForm = reactive({ email: '' });
const codeForm = reactive({ code: '' });
const resetForm = reactive({ password: '', confirmPassword: '' });

const smtpEnabled = computed(() => !!(userStore.config?.smtp as { enabled?: boolean } | undefined)?.enabled);

function ensureSmtpEnabled() {
  if (!smtpEnabled.value) {
    window.$message?.warning('SMTP功能未开启, 请联系管理员');
    return false;
  }
  return true;
}

const codeRules = computed<Partial<Record<keyof typeof codeForm, App.Global.FormRule[]>>>(() => {
  const { createRequiredRule } = useFormRules();
  return { code: [createRequiredRule('请输入验证码')] };
});

const resetRules = computed<Partial<Record<keyof typeof resetForm, App.Global.FormRule[]>>>(() => {
  const { createRequiredRule } = useFormRules();
  const confirmRule: App.Global.FormRule = {
    validator: (_rule, value: string) => value === resetForm.password,
    trigger: ['input', 'blur'],
    message: '两次输入的密码不一致'
  };
  return {
    password: [createRequiredRule('请输入新密码'), { min: 6, message: '密码长度不能小于6位', trigger: ['input', 'blur'] }],
    confirmPassword: [createRequiredRule('请确认新密码'), confirmRule]
  };
});

async function handleEmailSubmit() {
  if (!ensureSmtpEnabled()) return;
  loading.value = true;
  const { error } = await fetchSendResetCode({ email: emailForm.email, type: 'reset' });
  loading.value = false;
  if (error) return;
  window.$message?.success('验证码已发送到您的邮箱');
  currentStep.value = 1;
}

async function handleCodeSubmit() {
  if (!ensureSmtpEnabled()) return;
  loading.value = true;
  const { data, error } = await fetchVerifyResetCode({ email: emailForm.email, code: codeForm.code });
  loading.value = false;
  if (error || !data) return;
  resetToken.value = data.token;
  currentStep.value = 2;
}

async function handleResetSubmit() {
  if (!ensureSmtpEnabled()) return;
  try {
    await validate();
  } catch {
    return;
  }
  loading.value = true;
  const { error } = await fetchResetPassword({ token: resetToken.value, password: resetForm.password });
  loading.value = false;
  if (error) return;
  window.$message?.success('您的密码已经重置成功，请使用新密码登录');
  await toggleLoginModule('pwd-login');
}
</script>

<template>
  <div>
    <!-- step 1: verify email -->
    <NForm v-if="currentStep === 0" :model="emailForm" size="large" :show-label="false" @keyup.enter="handleEmailSubmit">
      <NFormItem required>
        <NInput v-model:value="emailForm.email" placeholder="请输入注册邮箱" />
      </NFormItem>
      <NButton
        type="primary"
        size="large"
        round
        block
        :disabled="!emailForm.email"
        :loading="loading"
        @click="handleEmailSubmit"
      >
        发送验证码
      </NButton>
    </NForm>
    <!-- step 2: verify code -->
    <NForm
      v-else-if="currentStep === 1"
      ref="formRef"
      :model="codeForm"
      :rules="codeRules"
      size="large"
      :show-label="false"
      @keyup.enter="handleCodeSubmit"
    >
      <NFormItem path="code">
        <NInput v-model:value="codeForm.code" placeholder="请输入验证码" />
      </NFormItem>
      <NButton
        type="primary"
        size="large"
        round
        block
        :disabled="!codeForm.code"
        :loading="loading"
        @click="handleCodeSubmit"
      >
        验证
      </NButton>
    </NForm>
    <!-- step 3: reset password -->
    <NForm
      v-else
      ref="formRef"
      :model="resetForm"
      :rules="resetRules"
      size="large"
      :show-label="false"
      @keyup.enter="handleResetSubmit"
    >
      <NFormItem path="password">
        <NInput
          v-model:value="resetForm.password"
          type="password"
          show-password-on="click"
          placeholder="请输入新密码"
        />
      </NFormItem>
      <NFormItem path="confirmPassword">
        <NInput
          v-model:value="resetForm.confirmPassword"
          type="password"
          show-password-on="click"
          placeholder="请确认新密码"
        />
      </NFormItem>
      <NButton
        type="primary"
        size="large"
        round
        block
        :loading="loading"
        :disabled="!resetForm.password || !resetForm.confirmPassword"
        @click="handleResetSubmit"
      >
        重置密码
      </NButton>
    </NForm>
    <div class="flex-center mt-16px">
      <NButton text type="primary" @click="toggleLoginModule('pwd-login')">返回登录</NButton>
    </div>
  </div>
</template>

<style scoped></style>
