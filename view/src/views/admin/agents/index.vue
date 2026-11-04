<template>
  <div class="agents">
    <NTabs v-model:value="activeTab" type="line" @update:value="handleTabChange">
      <NTabPane name="agents" tab="智能体">
        <div class="agents-header">
          <h2>AI 智能体</h2>
          <NButton type="primary" @click="openCreate">新建智能体</NButton>
        </div>

        <NInput
          v-model:value="searchQuery"
          clearable
          placeholder="搜索智能体名称"
          style="width: 300px; margin-bottom: 16px"
          @press-enter="handleSearch"
          @clear="handleSearch"
        />

        <NDataTable
          :columns="columns"
          :data="agents"
          :loading="loading"
          :row-key="(row: AgentRow) => row._id"
          :scroll-x="900"
          size="small"
        />
        <div class="pagination">
          <NPagination
            v-model:page="page"
            v-model:page-size="limit"
            :item-count="total"
            show-size-picker
            :page-sizes="[20, 50, 100]"
            @update:page="loadAgents"
            @update:page-size="onPageSizeChange"
          />
        </div>

        <NModal
          v-model:show="modalOpen"
          preset="card"
          :title="editingId ? '编辑智能体' : '新建智能体'"
          style="width: 620px"
        >
          <NForm label-placement="top">
            <NFormItem label="名称" required>
              <NInput v-model:value="formState.name" placeholder="智能体名称，同一名称不可重复" />
            </NFormItem>
            <NFormItem label="技能列表" required>
              <NSelect v-model:value="formState.skills" multiple placeholder="选择技能" :options="skillOptions" />
            </NFormItem>
            <NFormItem label="模型配置">
              <NSelect
                v-model:value="formState.modelConfigId"
                clearable
                filterable
                placeholder="选择后优先生效，留空使用手填参数"
                :options="modelConfigSelectOptions"
              />
              <div class="mc-field-hint">选择模型配置后，下方接口地址 / 密钥 / 模型将被覆盖，Temperature 与 Max Tokens 仍按下方取值</div>
            </NFormItem>
            <NFormItem label="API 配置">
              <div class="api-config-box">
                <NFormItem label="Endpoint" class="api-field">
                  <NInput v-model:value="formState.apiConfig.endpoint" placeholder="LLM 接口地址" />
                </NFormItem>
                <NFormItem label="API Key" class="api-field">
                  <NInput v-model:value="formState.apiConfig.apiKey" type="password" show-password-on="click" :placeholder="apiKeyPlaceholder" />
                </NFormItem>
                <NFormItem label="模型" class="api-field">
                  <NInput v-model:value="formState.apiConfig.model" placeholder="如 gpt-4o" />
                </NFormItem>
                <NFormItem label="Temperature" class="api-field">
                  <NInputNumber v-model:value="formState.apiConfig.temperature" :min="0" :max="2" :step="0.1" style="width: 100%" />
                </NFormItem>
                <NFormItem label="Max Tokens" class="api-field">
                  <NInputNumber v-model:value="formState.apiConfig.maxTokens" :min="1" :max="8192" style="width: 100%" />
                </NFormItem>
              </div>
            </NFormItem>
            <NFormItem label="状态">
              <NSwitch v-model:value="formState.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
          </NForm>
          <template #footer>
            <NSpace justify="end">
              <NButton @click="modalOpen = false">取消</NButton>
              <NButton type="primary" :loading="saving" @click="saveAgent">保存</NButton>
            </NSpace>
          </template>
        </NModal>

        <NModal v-model:show="deleteOpen" preset="card" title="确认删除" style="width: 420px">
          <p>确定要删除智能体「{{ deletingName }}」吗？此操作为软删除，30 天后彻底清除。</p>
          <template #footer>
            <NSpace justify="end">
              <NButton @click="deleteOpen = false">取消</NButton>
              <NButton type="error" :loading="deleting" @click="deleteAgent">删除</NButton>
            </NSpace>
          </template>
        </NModal>
      </NTabPane>

      <NTabPane name="models" tab="模型配置">
        <ModelConfigManager ref="modelConfigManagerRef" />
      </NTabPane>
    </NTabs>
  </div>
</template>

<script setup lang="ts">
import { h, ref, reactive, computed, onMounted, nextTick } from 'vue';
import { NButton, NTag, NSpace } from 'naive-ui';
import type { DataTableColumns } from 'naive-ui';
import { useMessage } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate } from '@/stores/formatDate';
import ModelConfigManager from '@/components/ModelConfigManager.vue';

interface AgentRow {
  _id: string;
  name: string;
  skills: string[];
  modelConfigId?: string | null;
  enabled: boolean;
  createdAt?: string;
}

interface ModelConfigRow {
  _id: string;
  name: string;
}

const message = useMessage();

const activeTab = ref<'agents' | 'models'>('agents');
const modelConfigManagerRef = ref<{ loadConfigs: () => Promise<void> } | null>(null);

const handleTabChange = (key: string) => {
  if (key === 'models' && modelConfigManagerRef.value) {
    nextTick(() => modelConfigManagerRef.value?.loadConfigs());
  }
};

const agents = ref<AgentRow[]>([]);
const loading = ref(false);
const searchQuery = ref('');
const page = ref(1);
const limit = ref(20);
const total = ref(0);

const modalOpen = ref(false);
const editingId = ref<string | null>(null);
const saving = ref(false);
const deleteOpen = ref(false);
const deleting = ref(false);
const deletingId = ref<string | null>(null);
const deletingName = ref('');

const modelConfigs = ref<ModelConfigRow[]>([]);

const skillOptions = [
  { value: 'image_audit', label: '图片审核' },
  { value: 'tag_generate', label: '标签生成' },
  { value: 'desc_translate', label: '描述翻译' },
  { value: 'ocr', label: 'OCR' },
  { value: 'nsfw_check', label: 'NSFW 检测' },
  { value: 'browser_navigate', label: '浏览器-导航' },
  { value: 'browser_screenshot', label: '浏览器-截图' },
  { value: 'browser_extract', label: '浏览器-提取图片' },
  { value: 'notion_query', label: 'Notion-查询' },
  { value: 'notion_update', label: 'Notion-更新' },
  { value: 'db_query', label: '数据库-只读查询' }
];

const formState = reactive({
  name: '',
  skills: [] as string[],
  modelConfigId: null as string | null,
  apiKeyMasked: '',
  apiConfig: {
    endpoint: '',
    apiKey: '',
    model: 'gpt-4o',
    temperature: 0.7,
    maxTokens: 1024
  },
  enabled: true
});

const modelConfigSelectOptions = computed(() =>
  modelConfigs.value.map(c => ({ label: c.name, value: c._id }))
);

const modelConfigName = (id: string) =>
  modelConfigs.value.find(c => c._id === id)?.name || '模型配置';

const apiKeyPlaceholder = computed(() => {
  if (formState.modelConfigId) return '已选择模型配置，此项不生效';
  return formState.apiKeyMasked ? `已保存（${formState.apiKeyMasked}），留空保持不变` : 'API Key';
});

const columns = computed<DataTableColumns<AgentRow>>(() => [
  { title: '名称', key: 'name', minWidth: 150 },
  {
    title: '模型配置',
    key: 'modelConfig',
    minWidth: 130,
    render: row =>
      row.modelConfigId
        ? h(NTag, { size: 'small', bordered: false, type: 'info' }, () => modelConfigName(row.modelConfigId as string))
        : h('span', { style: 'color: #999' }, '手填配置')
  },
  {
    title: '技能',
    key: 'skills',
    minWidth: 220,
    render: row =>
      h(NSpace, { size: 4, wrap: true }, () => (row.skills || []).map(s => h(NTag, { size: 'small', key: s }, () => s)))
  },
  {
    title: '状态',
    key: 'enabled',
    width: 90,
    render: row =>
      h(
        NTag,
        { size: 'small', bordered: false, type: row.enabled ? 'success' : 'error' },
        () => (row.enabled ? '已启用' : '已禁用')
      )
  },
  { title: '创建时间', key: 'createdAt', width: 170, render: row => formatDate(row.createdAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 130,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => openEdit(row) }, () => '编辑'),
        h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => confirmDelete(row) }, () => '删除')
      ])
  }
]);

const loadModelConfigs = async () => {
  try {
    const { data } = await axios.get('/api/admin/model-configs');
    modelConfigs.value = data.configs || [];
  } catch (error: any) {
    message.error(error.response?.data?.error || '加载模型配置失败');
  }
};

const loadAgents = async () => {
  loading.value = true;
  try {
    const { data } = await axios.get('/api/admin/agents', {
      params: { page: page.value, limit: limit.value, search: searchQuery.value }
    });
    agents.value = data.agents || [];
    total.value = data.total || 0;
    page.value = data.page || page.value;
    limit.value = data.limit || limit.value;
  } catch (error: any) {
    message.error(error.response?.data?.error || '加载失败');
  } finally {
    loading.value = false;
  }
};

const handleSearch = () => {
  page.value = 1;
  loadAgents();
};

const onPageSizeChange = () => {
  page.value = 1;
  loadAgents();
};

const resetForm = () => {
  formState.name = '';
  formState.skills = [];
  formState.modelConfigId = null;
  formState.apiKeyMasked = '';
  formState.apiConfig = { endpoint: '', apiKey: '', model: 'gpt-4o', temperature: 0.7, maxTokens: 1024 };
  formState.enabled = true;
};

const openCreate = () => {
  editingId.value = null;
  resetForm();
  modalOpen.value = true;
};

const openEdit = async (record: AgentRow) => {
  editingId.value = record._id;
  resetForm();
  formState.name = record.name;
  formState.skills = [...record.skills];
  formState.modelConfigId = record.modelConfigId || null;
  formState.enabled = record.enabled;
  modalOpen.value = true;
  try {
    const { data } = await axios.get(`/api/admin/agents/${record._id}`);
    formState.name = data.name;
    formState.skills = [...data.skills];
    formState.modelConfigId = data.modelConfigId || null;
    formState.apiKeyMasked = data.apiConfig?.apiKeyMasked || '';
    formState.apiConfig = {
      endpoint: data.apiConfig?.endpoint || '',
      apiKey: data.apiConfig?.apiKey || '',
      model: data.apiConfig?.model || 'gpt-4o',
      temperature: data.apiConfig?.temperature ?? 0.7,
      maxTokens: data.apiConfig?.maxTokens ?? 1024
    };
    formState.enabled = data.enabled;
  } catch (error: any) {
    message.error(error.response?.data?.error || '加载智能体详情失败');
  }
};

const saveAgent = async () => {
  if (!formState.name.trim()) {
    message.error('名称必填');
    return;
  }
  if (formState.skills.length === 0) {
    message.error('请选择至少一个技能');
    return;
  }
  saving.value = true;
  try {
    const payload = {
      name: formState.name,
      skills: formState.skills,
      modelConfigId: formState.modelConfigId || null,
      apiConfig: formState.apiConfig,
      enabled: formState.enabled
    };
    if (editingId.value) {
      await axios.put(`/api/admin/agents/${editingId.value}`, payload);
      message.success('已更新');
    } else {
      await axios.post('/api/admin/agents', payload);
      message.success('已创建');
    }
    modalOpen.value = false;
    loadAgents();
  } catch (error: any) {
    message.error(error.response?.data?.error || '保存失败');
  } finally {
    saving.value = false;
  }
};

const confirmDelete = (record: AgentRow) => {
  deletingId.value = record._id;
  deletingName.value = record.name;
  deleteOpen.value = true;
};

const deleteAgent = async () => {
  deleting.value = true;
  try {
    await axios.delete(`/api/admin/agents/${deletingId.value}`);
    message.success('已删除');
    deleteOpen.value = false;
    loadAgents();
  } catch (error: any) {
    message.error(error.response?.data?.error || '删除失败');
  } finally {
    deleting.value = false;
  }
};

onMounted(() => {
  loadAgents();
  loadModelConfigs();
});
</script>

<style scoped>
.agents {
  padding: 16px;
}

.agents-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.pagination {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}

.mc-field-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--stb-text-3);
}

.api-config-box {
  width: 100%;
  padding: 12px;
  background: rgba(0, 0, 0, 0.03);
  border-radius: 6px;
}

.api-field {
  margin-bottom: 12px;
}

.api-field:last-child {
  margin-bottom: 0;
}
</style>
