<template>
  <div class="model-configs">
    <div class="mc-header">
      <h3>模型配置</h3>
      <a-button type="primary" @click="openCreate">
        <PlusOutlined /> 新建模型配置
      </a-button>
    </div>

    <a-spin :spinning="loading">
      <a-table
        :data-source="configs"
        :columns="columns"
        :pagination="false"
        row-key="_id"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'protocol'">
            <a-tag :color="record.protocol === 'openai' ? 'blue' : 'purple'">
              {{ record.protocol === 'openai' ? 'OpenAI 兼容接口' : '自定义 endpoint' }}
            </a-tag>
          </template>
          <template v-if="column.dataIndex === 'action'">
            <a-button type="link" @click="openEdit(record)">编辑</a-button>
            <a-button type="link" danger @click="confirmDelete(record)">删除</a-button>
          </template>
        </template>
      </a-table>
      <a-empty v-if="!loading && configs.length === 0" description="暂无模型配置，点击右上角新建" />
    </a-spin>

    <!-- 新建/编辑弹窗 -->
    <a-modal
      v-model:open="modalOpen"
      :title="editingId ? '编辑模型配置' : '新建模型配置'"
      :width="640"
      :confirm-loading="saving"
      @ok="saveConfig"
    >
      <a-form :model="formState" layout="vertical">
        <a-form-item label="名称" required>
          <a-input v-model:value="formState.name" placeholder="配置名称，同一名称不可重复" />
        </a-form-item>
        <a-form-item label="接口地址" required>
          <a-input v-model:value="formState.endpoint" placeholder="如 https://api.openai.com/v1/chat/completions" />
        </a-form-item>
        <a-form-item label="协议类型" required>
          <a-radio-group v-model:value="formState.protocol">
            <a-radio value="openai">OpenAI 兼容接口</a-radio>
            <a-radio value="custom">自定义 endpoint</a-radio>
          </a-radio-group>
        </a-form-item>
        <a-form-item label="API Key" required>
          <a-input-password
            v-model:value="formState.apiKey"
            :placeholder="editingId ? '已保存，留空保持不变' : '请输入 API Key'"
          />
          <div class="mc-key-hint" v-if="editingId && maskedKey">当前密钥：{{ maskedKey }}</div>
        </a-form-item>
        <a-form-item label="模型 ID" required>
          <div class="mc-model-row">
            <a-auto-complete
              v-model:value="formState.modelId"
              :options="modelOptions.map(m => ({ value: m }))"
              placeholder="输入或选择模型 ID，如 gpt-4o"
              style="flex: 1;"
              allow-clear
            />
            <a-button :loading="fetching" @click="fetchModels">获取模型列表</a-button>
          </div>
        </a-form-item>
        <a-form-item>
          <a-button :loading="testing" @click="testConnection">测试连接</a-button>
          <span class="mc-test-hint">保存前验证接口地址、密钥与模型是否可用</span>
        </a-form-item>
      </a-form>
    </a-modal>

    <!-- 删除确认 -->
    <a-modal
      v-model:open="deleteOpen"
      title="确认删除"
      @ok="deleteConfig"
    >
      <p>确定要删除模型配置「{{ deletingName }}」吗？引用该配置的智能体将提示重新选择。</p>
    </a-modal>
  </div>
</template>

<script setup>
import { ref, onMounted, reactive } from 'vue'
import { message } from 'ant-design-vue'
import { PlusOutlined } from '@ant-design/icons-vue'
import axios from '@/stores/axios'

const configs = ref([])
const loading = ref(false)

const modalOpen = ref(false)
const editingId = ref(null)
const saving = ref(false)
const deleteOpen = ref(false)
const deletingId = ref(null)
const deletingName = ref('')

const fetching = ref(false)
const testing = ref(false)
const modelOptions = ref([])
const maskedKey = ref('')

const formState = reactive({
  name: '',
  endpoint: '',
  protocol: 'openai',
  apiKey: '',
  modelId: ''
})

const columns = [
  { title: '名称', dataIndex: 'name' },
  { title: '接口地址', dataIndex: 'endpoint' },
  { title: '协议类型', dataIndex: 'protocol' },
  { title: '模型 ID', dataIndex: 'modelId' },
  { title: '更新时间', dataIndex: 'updatedAt' },
  { title: '操作', dataIndex: 'action', fixed: 'right', width: 120 }
]

const loadConfigs = async () => {
  loading.value = true
  try {
    const { data } = await axios.get('/api/admin/model-configs')
    configs.value = data.configs
  } catch (e) {
    message.error(e.response?.data?.error || '加载模型配置失败')
  } finally {
    loading.value = false
  }
}

const resetForm = () => {
  formState.name = ''
  formState.endpoint = ''
  formState.protocol = 'openai'
  formState.apiKey = ''
  formState.modelId = ''
  modelOptions.value = []
  maskedKey.value = ''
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
  formState.endpoint = record.endpoint
  formState.protocol = record.protocol
  formState.modelId = record.modelId
  maskedKey.value = record.apiKeyMasked || ''
  modalOpen.value = true
}

const fetchModels = async () => {
  if (!formState.endpoint.trim()) {
    message.error('请先填写接口地址')
    return
  }
  if (!formState.apiKey.trim() && !editingId.value) {
    message.error('请先填写 API Key')
    return
  }
  fetching.value = true
  try {
    const { data } = await axios.post('/api/admin/model-configs/fetch-models', {
      endpoint: formState.endpoint.trim(),
      protocol: formState.protocol,
      apiKey: formState.apiKey.trim(),
      id: editingId.value || undefined
    })
    modelOptions.value = data.models
    message.success(`获取成功，共 ${data.models.length} 个模型，请在模型 ID 下拉中选择`)
  } catch (e) {
    message.error(e.response?.data?.error || '获取模型列表失败')
  } finally {
    fetching.value = false
  }
}

const testConnection = async () => {
  if (!formState.endpoint.trim()) {
    message.error('请先填写接口地址')
    return
  }
  if (!formState.modelId.trim()) {
    message.error('请先填写模型 ID')
    return
  }
  if (!formState.apiKey.trim() && !editingId.value) {
    message.error('请先填写 API Key')
    return
  }
  testing.value = true
  try {
    const { data } = await axios.post('/api/admin/model-configs/test', {
      endpoint: formState.endpoint.trim(),
      protocol: formState.protocol,
      apiKey: formState.apiKey.trim(),
      modelId: formState.modelId.trim(),
      id: editingId.value || undefined
    })
    message.success(`连接成功（模型：${data.model}）`)
  } catch (e) {
    message.error(e.response?.data?.error || '测试失败')
  } finally {
    testing.value = false
  }
}

const saveConfig = async () => {
  if (!formState.name.trim()) {
    message.error('名称必填')
    return
  }
  if (!formState.endpoint.trim()) {
    message.error('接口地址必填')
    return
  }
  if (!formState.modelId.trim()) {
    message.error('模型 ID 必填')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await axios.put(`/api/admin/model-configs/${editingId.value}`, {
        name: formState.name,
        endpoint: formState.endpoint,
        protocol: formState.protocol,
        apiKey: formState.apiKey,
        modelId: formState.modelId
      })
      message.success('已保存')
    } else {
      await axios.post('/api/admin/model-configs', {
        name: formState.name,
        endpoint: formState.endpoint,
        protocol: formState.protocol,
        apiKey: formState.apiKey,
        modelId: formState.modelId
      })
      message.success('已创建')
    }
    modalOpen.value = false
    loadConfigs()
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

const deleteConfig = async () => {
  try {
    await axios.delete(`/api/admin/model-configs/${deletingId.value}`)
    message.success('已删除')
    deleteOpen.value = false
    loadConfigs()
  } catch (e) {
    message.error(e.response?.data?.error || '删除失败')
  }
}

onMounted(() => {
  loadConfigs()
})

defineExpose({ loadConfigs })
</script>

<style scoped>
.model-configs {
  padding: 4px 0;
}
.mc-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}
.mc-header h3 {
  margin: 0;
  font-size: 16px;
}
.mc-model-row {
  display: flex;
  gap: 8px;
}
.mc-key-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--stb-text-3);
}
.mc-test-hint {
  margin-left: 8px;
  font-size: 12px;
  color: var(--stb-text-3);
}
</style>
