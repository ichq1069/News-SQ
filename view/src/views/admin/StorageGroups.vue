<template>
  <div class="storage-groups">
    <div class="header">
      <a-button type="primary" @click="showCreateModal">新建存储组</a-button>
    </div>
    <a-spin :spinning="loading">
      <el-table :data="groups" :scrollbar-always-on="true" fit :scroll="{ x: true }">
        <el-table-column prop="name" label="组名" />
        <el-table-column label="绑定存储源">
          <template #default="{ row }">
            {{ row.storageSourceName }}{{ row.storageSourceType ? `（${storageTypeLabel(row.storageSourceType)}）` : '' }}
          </template>
        </el-table-column>
        <el-table-column label="存储源状态">
          <template #default="{ row }">
            <a-tag v-if="!row.storageSourceType" color="red">源已删除</a-tag>
            <a-tag v-else-if="!row.storageSourceEnabled" color="orange">源已停用</a-tag>
            <a-tag v-else color="green">正常</a-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态">
          <template #default="{ row }">
            <a-tag :color="row.enabled ? 'green' : 'red'">
              {{ row.enabled ? '启用' : '停用' }}
            </a-tag>
          </template>
        </el-table-column>
        <el-table-column label="默认">
          <template #default="{ row }">
            <a-tag v-if="row.isDefault" color="blue">站点默认</a-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="createdAt" sortable label="创建时间">
          <template #default="{ row }">
            {{ formatDate(row.createdAt) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="220">
          <template #default="{ row }">
            <a-button type="link" @click="showEditModal(row)">编辑</a-button>
            <a-button type="link" @click="handleToggle(row)">{{ row.enabled ? '停用' : '启用' }}</a-button>
            <a-button type="link" danger @click="handleDelete(row)">删除</a-button>
          </template>
        </el-table-column>
      </el-table>
    </a-spin>
    <p class="tips">存储组与权限相互独立：组只决定用户上传时使用的存储源，一组绑定一个启用中的存储源。游客、未分组用户与源失效时使用站点默认存储源；删除存储组后组内用户自动回到默认存储源。</p>
    <a-modal v-model:open="modalVisible" :title="editingId ? '编辑存储组' : '新建存储组'" @ok="handleSubmit"
      @cancel="modalVisible = false">
      <a-form :model="form" :rules="rules" layout="vertical" ref="formRef">
        <a-form-item label="组名" name="name">
          <a-input v-model:value="form.name" placeholder="请输入存储组名称" />
        </a-form-item>
        <a-form-item label="绑定存储源" name="storageSourceId">
          <a-select v-model:value="form.storageSourceId" placeholder="选择存储源">
            <a-select-option v-for="s in sources" :key="s.id" :value="s.id" :disabled="!s.enabled">
              {{ s.name }}（{{ storageTypeLabel(s.type) }}{{ s.enabled ? '' : '，已停用' }}）
            </a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item label="状态" name="enabled">
          <a-switch v-model:checked="form.enabled" checked-children="启用" un-checked-children="停用" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import axios from '@/stores/axios'
import { formatDate, imageStoreType } from '@/stores/formatDate'
import { message, Modal } from 'ant-design-vue'

const groups = ref([])
const sources = ref([])
const loading = ref(false)
const modalVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref({
  name: '',
  storageSourceId: '',
  enabled: true
})

const rules = {
  name: [{ required: true, message: '请输入存储组名称', trigger: 'blur' }],
  storageSourceId: [{ required: true, message: '请选择绑定存储源', trigger: 'change' }]
}

const storageTypeLabel = (type) => imageStoreType[type] || type

const fetchGroups = async () => {
  loading.value = true
  try {
    const { data } = await axios.get('/api/admin/storage-groups')
    groups.value = data
  } catch {
    message.error('获取存储组列表失败')
  } finally {
    loading.value = false
  }
}

const fetchSources = async () => {
  try {
    const { data } = await axios.post('/api/admin/config')
    sources.value = data.storage?.sources || []
  } catch {
    message.error('获取存储源列表失败')
  }
}

const showCreateModal = () => {
  editingId.value = ''
  form.value = { name: '', storageSourceId: '', enabled: true }
  modalVisible.value = true
}

const showEditModal = (row) => {
  editingId.value = row._id
  form.value = {
    name: row.name,
    storageSourceId: row.storageSourceId,
    enabled: row.enabled
  }
  modalVisible.value = true
}

const handleSubmit = async () => {
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  try {
    if (editingId.value) {
      const { data } = await axios.patch(`/api/admin/storage-groups/${editingId.value}`, form.value)
      message.success(data.message)
    } else {
      const { data } = await axios.post('/api/admin/storage-groups', form.value)
      message.success(data.message)
    }
    modalVisible.value = false
    fetchGroups()
  } catch (error) {
    message.error(error.response?.data?.error || '保存存储组失败')
  }
}

const handleToggle = async (row) => {
  try {
    const { data } = await axios.patch(`/api/admin/storage-groups/${row._id}`, { enabled: !row.enabled })
    message.success(data.message)
    fetchGroups()
  } catch (error) {
    message.error(error.response?.data?.error || '操作失败')
  }
}

const handleDelete = (row) => {
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除存储组 "${row.name}" 吗？组内用户将回到站点默认存储源。`,
    async onOk() {
      try {
        const { data } = await axios.delete(`/api/admin/storage-groups/${row._id}`)
        message.success(data.message)
        fetchGroups()
      } catch (error) {
        message.error(error.response?.data?.error || '删除存储组失败')
      }
    }
  })
}

onMounted(() => {
  fetchGroups()
  fetchSources()
})
</script>

<style scoped>
.storage-groups {
  padding: 20px;
  margin-bottom: 100px;
}

.header {
  margin-bottom: 20px;
  display: flex;
  justify-content: flex-end;
}

.tips {
  margin-top: 16px;
  color: rgba(0, 0, 0, 0.45);
}

@media (min-width: 768px) and (max-width: 1199.98px) {
  .storage-groups {
    padding: 16px;
  }
}

@media (max-width: 767.98px) {
  .storage-groups {
    padding: 12px 10px;
  }

  .header {
    justify-content: stretch;
  }

  .header .ant-btn {
    width: 100%;
    min-height: 40px;
  }
}
</style>
