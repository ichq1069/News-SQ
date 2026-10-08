<template>
  <div class="agents">
    <a-tabs v-model:activeKey="activeTab">
      <a-tab-pane key="agents" tab="智能体">
        <div class="agents-header">
          <h2>AI 智能体</h2>
          <a-button type="primary" @click="openCreate">
            <PlusOutlined /> 新建智能体
          </a-button>
        </div>

        <a-input-search
          v-model:value="searchQuery"
          placeholder="搜索智能体名称"
          style="width: 300px; margin-bottom: 16px;"
          allow-clear
          @search="loadAgents"
        />

        <a-spin :spinning="loading">
          <a-table
            :data-source="agents"
            :columns="columns"
            :pagination="{ current: page, pageSize: limit, total, showSizeChanger: true }"
            row-key="_id"
            @change="handleTableChange"
          >
            <template #bodyCell="{ column, record }">
              <template v-if="column.dataIndex === 'enabled'">
                <a-tag :color="record.enabled ? 'green' : 'red'">
                  {{ record.enabled ? '已启用' : '已禁用' }}
                </a-tag>
              </template>
              <template v-if="column.dataIndex === 'modelConfig'">
                <a-tag v-if="record.modelConfigId" color="blue">{{ modelConfigName(record.modelConfigId) }}</a-tag>
                <span v-else style="color: #999;">手填配置</span>
              </template>
              <template v-if="column.dataIndex === 'skills'">
                <a-tag v-for="s in record.skills" :key="s" style="margin: 2px;">
                  {{ s }}
                </a-tag>
              </template>
              <template v-if="column.dataIndex === 'action'">
                <a-button type="link" @click="openEdit(record)">编辑</a-button>
                <a-button type="link" danger @click="confirmDelete(record)">删除</a-button>
              </template>
            </template>
          </a-table>
        </a-spin>

        <!-- 新建/编辑弹窗 -->
        <a-modal
          v-model:open="modalOpen"
          :title="editingId ? '编辑智能体' : '新建智能体'"
          :width="620"
          @ok="saveAgent"
          :confirm-loading="saving"
        >
          <a-form :model="formState" layout="vertical">
            <a-form-item label="名称" required>
              <a-input v-model:value="formState.name" placeholder="智能体名称，同一名称不可重复" />
            </a-form-item>
            <a-form-item label="技能列表" required>
              <a-select v-model:value="formState.skills" mode="multiple" placeholder="选择技能" style="width: 100%;">
                <a-select-option v-for="s in skillOptions" :key="s.value" :value="s.value">
                  {{ s.label }}
                </a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="模型配置">
              <a-select
                v-model:value="formState.modelConfigId"
                placeholder="选择后优先生效，留空使用手填参数"
                style="width: 100%;"
                allow-clear
                show-search
                :options="modelConfigSelectOptions"
              />
              <div class="mc-field-hint">选择模型配置后，下方接口地址 / 密钥 / 模型将被覆盖，Temperature 与 Max Tokens 仍按下方取值</div>
            </a-form-item>
            <a-form-item label="API 配置">
              <a-form-item label="Endpoint" style="margin-bottom: 8px;">
                <a-input v-model:value="formState.apiConfig.endpoint" placeholder="LLM 接口地址" />
              </a-form-item>
              <a-form-item label="API Key" style="margin-bottom: 8px;">
                <a-input-password
                  v-model:value="formState.apiConfig.apiKey"
                  :placeholder="apiKeyPlaceholder"
                />
              </a-form-item>
              <a-form-item label="模型" style="margin-bottom: 8px;">
                <a-input v-model:value="formState.apiConfig.model" placeholder="如 gpt-4o" />
              </a-form-item>
              <a-form-item label="Temperature" style="margin-bottom: 8px;">
                <a-input-number v-model:value="formState.apiConfig.temperature" :min="0" :max="2" :step="0.1" style="width: 100%;" />
              </a-form-item>
              <a-form-item label="Max Tokens">
                <a-input-number v-model:value="formState.apiConfig.maxTokens" :min="1" :max="8192" style="width: 100%;" />
              </a-form-item>
            </a-form-item>
            <a-form-item label="状态">
              <a-switch v-model:checked="formState.enabled" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
          </a-form>
        </a-modal>

        <!-- 删除确认 -->
        <a-modal
          v-model:open="deleteOpen"
          title="确认删除"
          @ok="deleteAgent"
        >
          <p>确定要删除智能体「{{ deletingName }}」吗？此操作为软删除，30 天后彻底清除。</p>
        </a-modal>
      </a-tab-pane>

      <a-tab-pane key="models" tab="模型配置">
        <ModelConfigManager ref="modelConfigManagerRef" />
      </a-tab-pane>
    </a-tabs>
  </div>
</template>

<script setup>
import { ref, onMounted, reactive, computed, watch, nextTick } from 'vue'
import { message } from 'ant-design-vue'
import { PlusOutlined } from '@ant-design/icons-vue'
import axios from '@/stores/axios'
import ModelConfigManager from '@/components/ModelConfigManager.vue'

const activeTab = ref('agents')
const modelConfigManagerRef = ref(null)

watch(activeTab, (key) => {
  if (key === 'models' && modelConfigManagerRef.value) {
    nextTick(() => modelConfigManagerRef.value.loadConfigs())
  }
})

const agents = ref([])
const loading = ref(false)
const searchQuery = ref('')
const page = ref(1)
const limit = ref(20)
const total = ref(0)

const modalOpen = ref(false)
const editingId = ref(null)
const saving = ref(false)
const deleteOpen = ref(false)
const deletingId = ref(null)
const deletingName = ref('')

const modelConfigs = ref([])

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
  { value: 'notion_update', label: 'Notion-更新' }
]

const formState = reactive({
  name: '',
  skills: [],
  modelConfigId: null,
  apiKeyMasked: '',
  apiConfig: {
    endpoint: '',
    apiKey: '',
    model: 'gpt-4o',
    temperature: 0.7,
    maxTokens: 1024
  },
  enabled: true
})

const modelConfigSelectOptions = computed(() =>
  modelConfigs.value.map((c) => ({ label: c.name, value: c._id }))
)

const modelConfigName = (id) =>
  modelConfigs.value.find((c) => c._id === id)?.name || '模型配置'

const apiKeyPlaceholder = computed(() => {
  if (formState.modelConfigId) return '已选择模型配置，此项不生效'
  return formState.apiKeyMasked ? `已保存（${formState.apiKeyMasked}），留空保持不变` : 'API Key'
})

const columns = [
  { title: '名称', dataIndex: 'name' },
  { title: '模型配置', dataIndex: 'modelConfig' },
  { title: '技能', dataIndex: 'skills' },
  { title: '状态', dataIndex: 'enabled' },
  { title: '创建时间', dataIndex: 'createdAt' },
  { title: '操作', dataIndex: 'action', fixed: 'right', width: 120 }
]

const loadModelConfigs = async () => {
  try {
    const { data } = await axios.get('/api/admin/model-configs')
    modelConfigs.value = data.configs
  } catch (e) {
    message.error(e.response?.data?.error || '加载模型配置失败')
  }
}

const loadAgents = async () => {
  loading.value = true
  try {
    const { data } = await axios.get('/api/admin/agents', {
      params: { page: page.value, limit: limit.value, search: searchQuery.value }
    })
    agents.value = data.agents
    total.value = data.total
    page.value = data.page
    limit.value = data.limit
  } catch (e) {
    message.error(e.response?.data?.error || '加载失败')
  } finally {
    loading.value = false
  }
}

const handleTableChange = (pagination) => {
  page.value = pagination.current
  limit.value = pagination.pageSize
  loadAgents()
}

const resetForm = () => {
  formState.name = ''
  formState.skills = []
  formState.modelConfigId = null
  formState.apiKeyMasked = ''
  formState.apiConfig = { endpoint: '', apiKey: '', model: 'gpt-4o', temperature: 0.7, maxTokens: 1024 }
  formState.enabled = true
}

const openCreate = () => {
  editingId.value = null
  resetForm()
  modalOpen.value = true
}

const openEdit = async (record) => {
  editingId.value = record._id
  resetForm()
  formState.name = record.name
  formState.skills = [...record.skills]
  formState.modelConfigId = record.modelConfigId || null
  formState.enabled = record.enabled
  modalOpen.value = true
  try {
    // 列表不含密钥与完整配置，编辑时拉取详情（密钥脱敏回显）
    const { data } = await axios.get(`/api/admin/agents/${record._id}`)
    formState.name = data.name
    formState.skills = [...data.skills]
    formState.modelConfigId = data.modelConfigId || null
    formState.apiKeyMasked = data.apiConfig?.apiKeyMasked || ''
    formState.apiConfig = {
      endpoint: data.apiConfig?.endpoint || '',
      apiKey: data.apiConfig?.apiKey || '',
      model: data.apiConfig?.model || 'gpt-4o',
      temperature: data.apiConfig?.temperature ?? 0.7,
      maxTokens: data.apiConfig?.maxTokens ?? 1024
    }
    formState.enabled = data.enabled
  } catch (e) {
    message.error(e.response?.data?.error || '加载智能体详情失败')
  }
}

const saveAgent = async () => {
  if (!formState.name.trim()) {
    message.error('名称必填')
    return
  }
  if (formState.skills.length === 0) {
    message.error('请选择至少一个技能')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: formState.name,
      skills: formState.skills,
      modelConfigId: formState.modelConfigId || null,
      apiConfig: formState.apiConfig,
      enabled: formState.enabled
    }
    if (editingId.value) {
      await axios.put(`/api/admin/agents/${editingId.value}`, payload)
      message.success('已更新')
    } else {
      await axios.post('/api/admin/agents', payload)
      message.success('已创建')
    }
    modalOpen.value = false
    loadAgents()
  } catch (e) {
    message.error(e.response?.data?.error || '保存失败')
  } finally {
    saving.value = false
  }
}

const confirmDelete = (record) => {
  deletingId.value = record._id
  deletingName.value = record.name
  deleteOpen.value = true
}

const deleteAgent = async () => {
  try {
    await axios.delete(`/api/admin/agents/${deletingId.value}`)
    message.success('已删除')
    deleteOpen.value = false
    loadAgents()
  } catch (e) {
    message.error(e.response?.data?.error || '删除失败')
  }
}

onMounted(() => {
  loadAgents()
  loadModelConfigs()
})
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
.mc-field-hint {
  margin-top: 4px;
  font-size: 12px;
  color: #999;
}
</style>