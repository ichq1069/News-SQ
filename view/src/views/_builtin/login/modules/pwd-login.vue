<script setup lang="ts">
import { computed, reactive } from 'vue';
import { GithubOutlined, GoogleOutlined } from '@ant-design/icons-vue';
import linuxdoIcon from '@/assets/linuxdo.svg';
import { $t } from '@/locales';
import { useAuthStore } from '@/store/modules/auth';
import { useFormRules, useNaiveForm } from '@/hooks/common/form';
import { useRouterPush } from '@/hooks/common/router';
import { useUserStore } from '@/stores/user';

defineOptions({
  name: 'PwdLogin'
});

const authStore = useAuthStore();
const userStore = useUserStore();
const { toggleLoginModule } = useRouterPush();
const { formRef, validate } = useNaiveForm();

const LAST_USER_KEY = 'stb_last_username';

interface FormModel {
  userName: string;
  password: string;
  captcha: boolean;
}

function readLastUserName() {
  try {
    return localStorage.getItem(LAST_USER_KEY) || '';
  } catch {
    return '';
  }
}

const model: FormModel = reactive({
  userName: readLastUserName(),
  password: '',
  captcha: false
});

function handleUserNameInput(value: string) {
  if (!value) {
    try {
      localStorage.removeItem(LAST_USER_KEY);
    } catch {
      /* ignore storage errors */
    }
  }
}

const rules = computed<Record<keyof FormModel, App.Global.FormRule[]>>(() => {
  // required-only rules: the legacy login page has no client-side format check,
  // the backend returns the error message for invalid credentials
  const { createRequiredRule } = useFormRules();

  return {
    userName: [createRequiredRule($t('form.userName.required'))],
    password: [createRequiredRule($t('form.pwd.required'))],
    captcha: []
  };
});

const siteConfig = computed(() => userStore.config?.site);
const captchaShow = computed(() => !!siteConfig.value?.captcha);
// 注册入口开关：以 registration 为准，无该字段时回退旧 site.register
const showRegister = computed(() => {
  const registration = userStore.config?.registration;
  return registration ? !!registration.enabled : !!siteConfig.value?.register;
});

interface OAuthProviderConfig {
  enabled?: boolean;
}

type OAuthProvider = 'github' | 'google' | 'linuxdo';

const oauthLabelRecord: Record<OAuthProvider, string> = {
  github: 'GitHub',
  google: 'Google',
  linuxdo: 'Linux Do'
};

const oauthProviders = computed<OAuthProvider[]>(() => {
  const oauth = userStore.config?.oauth as Record<string, OAuthProviderConfig> | undefined;
  if (!oauth?.enabled) {
    return [];
  }
  return (['github', 'google', 'linuxdo'] as const).filter(type => oauth[type]?.enabled);
});

function handleOauth(type: OAuthProvider) {
  const oauth = userStore.config?.oauth as Record<string, OAuthProviderConfig> | undefined;
  const { site } = userStore.config || {};
  if (!oauth?.enabled) {
    window.$message?.error('社会化登录功能未启用');
    return;
  }
  if (!oauth[type]?.enabled) {
    window.$message?.error(`${oauthLabelRecord[type]}登录功能未启用`);
    return;
  }
  location.href = `${site?.url || ''}/oauth/${type}?redirectUrl=${encodeURIComponent(location.href)}`;
}

async function handleSubmit() {
  await validate();
  if (captchaShow.value && !model.captcha) {
    window.$message?.error('请完成安全验证');
    return;
  }
  await authStore.login(model.userName, model.password);
}
</script>

<template>
  <NForm ref="formRef" :model="model" :rules="rules" size="large" :show-label="true" @keyup.enter="handleSubmit">
    <NFormItem path="userName">
      <NInput
        v-model:value="model.userName"
        clearable
        :placeholder="$t('page.login.common.userNamePlaceholder')"
        @update:value="handleUserNameInput"
      />
    </NFormItem>
    <NFormItem path="password">
      <NInput
        v-model:value="model.password"
        type="password"
        show-password-on="click"
        :placeholder="$t('page.login.common.passwordPlaceholder')"
      />
    </NFormItem>
    <NFormItem v-if="captchaShow" required path="captcha" label="安全验证">
      <DragVerify v-model:value="model.captcha" />
    </NFormItem>
    <NSpace vertical :size="24">
      <div class="flex-y-center justify-end">
        <NButton quaternary type="primary" class="forgot-link" @click="toggleLoginModule('reset-pwd')">忘记密码？</NButton>
      </div>
      <NButton
        type="primary"
        size="large"
        round
        block
        :loading="authStore.loginLoading"
        :disabled="!model.userName || !model.password || (captchaShow && !model.captcha)"
        @click="handleSubmit"
      >
        登录账号
      </NButton>
      <NButton v-if="showRegister" size="large" round block @click="toggleLoginModule('register')">
        注册新账号
      </NButton>
      <template v-if="oauthProviders.length">
        <NDivider class="text-14px !my-12px">其他方式登录</NDivider>
        <NSpace justify="center" :size="12">
          <NButton v-for="item in oauthProviders" :key="item" @click="handleOauth(item)">
            <GithubOutlined v-if="item === 'github'" class="mr-6px" />
            <GoogleOutlined v-else-if="item === 'google'" class="mr-6px" />
            <img v-else class="linuxdo-icon mr-6px" :src="linuxdoIcon" alt="Linux Do" />
            {{ oauthLabelRecord[item] }}
          </NButton>
        </NSpace>
      </template>
    </NSpace>
  </NForm>
</template>

<style scoped>
.forgot-link {
  color: var(--stb-primary-text, #1668dc) !important;
}

.linuxdo-icon {
  width: 14px;
  height: 14px;
  vertical-align: -2px;
}
</style>
