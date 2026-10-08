<template>
  <div class="agents">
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
        <a-form-item label="API 配置">
          <a-form-item label="Endpoint" style="margin-bottom: 8px;">
            <a-input v-model:value="formState.apiConfig.endpoint" placeholder="LLM 接口地址" />
          </a-form-item>
          <a-form-item label="API Key" style="margin-bottom: 8px;">
            <a-input-password v-model:value="formState.apiConfig.apiKey" placeholder="API Key" />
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
  </div>
</template>

<script setup>
import { ref, onMounted, reactive } from 'vue'
import { message } from 'ant-design-vue'
import { PlusOutlined } from '@ant-design/icons-vue'
import axios from '@/stores/axios'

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
  apiConfig: {
    endpoint: '',
    apiKey: '',
    model: 'gpt-4o',
    temperature: 0.7,
    maxTokens: 1024
  },
  enabled: true
})

const columns = [
  { title: '名称', dataIndex: 'name' },
  { title: '技能', dataIndex: 'skills' },
  { title: '状态', dataIndex: 'enabled' },
  { title: '创建时间', dataIndex: 'createdAt' },
  { title: '操作', dataIndex: 'action', fixed: 'right', width: 120 }
]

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
  formState.apiConfig = { endpoint: '', apiKey: '', model: 'gpt-4o', temperature: 0.7, maxTokens: 1024 }
  formState.enabled = true
}

const openCreate = () => {
  editingId.value = null
  resetForm()
  modalOpen.value = true
}

const openEdit = (record) => {
  editingId.value = record._id
  formState.name = record.name
  formState.skills = [...record.skills]
  formState.apiConfig = {
    endpoint: record.apiConfig?.endpoint || '',
    apiKey: record.apiConfig?.apiKey || '',
    model: record.apiConfig?.model || 'gpt-4o',
    temperature: record.apiConfig?.temperature ?? 0.7,
    maxTokens: record.apiConfig?.maxTokens ?? 1024
  }
  formState.enabled = record.enabled
  modalOpen.value = true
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
    if (editingId.value) {
      await axios.put(`/api/admin/agents/${editingId.value}`, {
        name: formState.name,
        skills: formState.skills,
        apiConfig: formState.apiConfig,
        enabled: formState.enabled
      })
      message.success('已更新')
    } else {
      await axios.post('/api/admin/agents', {
        name: formState.name,
        skills: formState.skills,
        apiConfig: formState.apiConfig,
        enabled: formState.enabled
      })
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
</style>