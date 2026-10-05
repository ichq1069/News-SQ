<template>
  <div class="images">
    <div class="header">
      <a-input-search v-model:value="searchQuery" placeholder="关键词：文件名/MD5/SHA-1/备注/IP/标签" style="width: 250px; margin-right: 10px;" @search="handleSearch" allow-clear />
      <a-select v-model:value="filterType" placeholder="存储类型" allow-clear style="width: 140px; margin-right: 10px;" @change="handleFilterChange">
        <a-select-option v-for="t in typeOptions" :key="t" :value="t">{{ imageStoreType[t] || t }}</a-select-option>
      </a-select>
      <a-select v-model:value="filterTags" mode="multiple" placeholder="标签" allow-clear style="width: 200px; margin-right: 10px;" :max-tag-count="2" @change="handleFilterChange">
        <a-select-option v-for="t in facets.tags" :key="t" :value="t">{{ t }}</a-select-option>
      </a-select>
      <a-select v-model:value="filterAlbum" placeholder="相册" allow-clear style="width: 170px; margin-right: 10px;" @change="handleFilterChange">
        <a-select-option value="none">无相册</a-select-option>
        <a-select-option v-for="album in facets.albums" :key="album._id" :value="album._id">{{ album.name }}</a-select-option>
      </a-select>
      <a-input v-model:value="filterUsername" placeholder="上传者用户名" allow-clear style="width: 150px; margin-right: 10px;" @press-enter="handleFilterChange" @change="handleUsernameChange" />
      <a-range-picker v-model:value="filterRange" style="margin-right: 10px;" @change="handleFilterChange" />
      <a-button @click="handleResetFilters">重置</a-button>
    </div>
    <a-spin :spinning="loading">
      <el-table :data="images" :scrollbar-always-on="true" fit>
        <el-table-column label="预览" fixed>
          <template #default="{ row }">
            <a-image :src="resolveImageUrl(userStore.config.site.url, row.thumb)" :fallback="resolveImageUrl(userStore.config.site.url, row.url)" :preview="{
              src: resolveImageUrl(userStore.config.site.url, row.url)
            }" />
          </template>
        </el-table-column>
        <el-table-column prop="name" label="文件名" />
        <el-table-column prop="md5" label="MD5" />
        <el-table-column prop="sha1" label="SHA-1" />
        <el-table-column sortable label="大小">
          <template #default="{ row }">
            {{ formatFileSize(row.size) }}
          </template>
        </el-table-column>
        <el-table-column prop="album" label="相册">
          <template #default="{ row }">
            {{ row.album?.name || '独立图片' }}
          </template>
        </el-table-column>
        <el-table-column label="标签" min-width="140">
          <template #default="{ row }">
            <a-tag v-for="tag in row.tags || []" :key="tag">{{ tag }}</a-tag>
            <span v-if="!row.tags || row.tags.length === 0" class="dim-text">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="remarks" label="备注">
          <template #default="{ row }">
            {{ row.remarks || '暂无备注' }}
          </template>
        </el-table-column>
        <el-table-column label="类型">
          <template #default="{ row }">
            {{ imageStoreType[row.type] }}
          </template>
        </el-table-column>
        <template v-if="userStore.config?.ai?.enabled">
          <el-table-column label="健康状态">
            <template #default="{ row }">
              <a-tag :color="imageHealthStatus[row.safe]?.color">
                {{ imageHealthStatus[row.safe]?.text }}
              </a-tag>
            </template>
          </el-table-column>
          <el-table-column label="检测结果">
            <template #default="{ row }">
              <a-tag :color="imageCheckResult[row.label] ? imageCheckResult[row.label]?.color : imageHealthStatus[row.safe]?.color">
                {{ imageCheckResult[row.label] ? imageCheckResult[row.label]?.text : row.label }}
              </a-tag>
            </template>
          </el-table-column>
        </template>
        <el-table-column label="存储目录">
          <template #default="{ row }">
            {{ row.filePath }}
          </template>
        </el-table-column>
        <el-table-column label="上传者">
          <template #default="{ row }">
            {{ !row.user ? '游客' : row.user.username }}
          </template>
        </el-table-column>
        <el-table-column prop="ip" label="IP地址" />
        <el-table-column sortable label="上传时间">
          <template #default="{ row }">
            {{ formatDate(row.date) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="150">
          <template #default="{ row }">
            <a-button type="link" @click="copyImages($event, row, userStore)">
              复制
            </a-button>
            <a-button type="link" @click="showEditModal(row)">
              编辑
            </a-button>
            <a-button type="link" danger @click="handleDelete(row._id)">
              删除
            </a-button>
          </template>
        </el-table-column>
      </el-table>
    </a-spin>
    <a-pagination class="pagination" v-model:current="current" v-model:page-size="pageSizeRef" :total="total" show-size-changer @change="fetchImages" />
    <!-- 编辑图片弹窗 -->
    <a-modal v-model:open="editModalVisible" title="编辑图片" @ok="handleUpdateImage" @cancel="editModalVisible = false">
      <a-form :model="editForm" :rules="editRules" layout="vertical" ref="editFormRef">
        <a-form-item label="备注" name="remarks">
          <a-textarea v-model:value="editForm.remarks" placeholder="添加图片备注" :rows="4" />
        </a-form-item>
        <a-form-item label="标签" name="tags">
          <a-select
            v-model:value="editForm.tags"
            mode="tags"
            style="width: 100%"
            placeholder="输入后回车添加标签，最多20个"
            :options="facets.tags.map(t => ({ value: t }))"
          />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import axios from '@/stores/axios'
import { message, Modal } from 'ant-design-vue'
import { useUserStore } from '@/stores/user'
import {
  formatDate, imageStoreType, formatFileSize,
  imageHealthStatus, imageCheckResult, copyImages, resolveImageUrl
} from '@/stores/formatDate'
import qs from 'qs'

const userStore = useUserStore()
const images = ref([])
const loading = ref(false)
const current = ref(1)
const pageSizeRef = ref(10)
const total = ref(0)

// 搜索和过滤相关的状态
const searchQuery = ref('')
const filterType = ref(undefined)
const filterTags = ref([])
const filterAlbum = ref(undefined)
const filterUsername = ref('')
const filterRange = ref(null)
const facets = ref({ tags: [], albums: [], types: [] })

const typeOptions = computed(() => {
  const keys = facets.value.types?.length ? facets.value.types : Object.keys(imageStoreType).filter(k => k !== 'get')
  return keys
})

// 筛选面板数据源
const fetchFacets = async () => {
  try {
    const { data } = await axios.post('/api/admin/images/facets')
    facets.value = { tags: data.tags || [], albums: data.albums || [], types: data.types || [] }
  } catch {
    // 面板数据获取失败时下拉降级为空，筛选仍可用
  }
}

// 编辑图片相关的状态
const editModalVisible = ref(false)
const editFormRef = ref(null)
const editForm = ref({
  _id: '',
  remarks: '',
  tags: []
})

// 编辑表单的验证规则
const editRules = {
  remarks: [
    { max: 500, message: '备注不能超过500个字符', trigger: 'blur' } // 可选的长度限制
  ],
  tags: [
    {
      validator: (_rule, value) => (!value || value.length <= 20) || Promise.reject(new Error('标签数量不能超过 20 个')),
      trigger: 'change'
    }
  ]
}


// 获取图片列表（关键词与多级筛选条件以 AND 组合）
const fetchImages = async () => {
  loading.value = true
  images.value = []
  try {
    const params = {
      page: current.value,
      limit: pageSizeRef.value,
      searchQuery: searchQuery.value
    }
    if (filterType.value) params.type = filterType.value
    if (filterTags.value?.length) params.tags = filterTags.value
    if (filterAlbum.value) params.albumId = filterAlbum.value
    if (filterUsername.value?.trim()) params.username = filterUsername.value.trim()
    if (filterRange.value && filterRange.value.length === 2) {
      params.dateFrom = filterRange.value[0].format('YYYY-MM-DD')
      params.dateTo = filterRange.value[1].format('YYYY-MM-DD')
    }
    const { data } = await axios.post('/api/admin/images', qs.stringify(params))
    total.value = data.total
    images.value.push(...data.images)
  } catch ({ response }) {
    message.error(response?.data?.error)
  } finally {
    loading.value = false
  }
}

// 处理搜索
const handleSearch = () => {
  current.value = 1
  fetchImages()
}

// 结构化筛选变化：回到第一页重查
const handleFilterChange = () => {
  current.value = 1
  fetchImages()
}

// 用户名输入防抖交给回车/查询按钮，输入清空时立即重查
const handleUsernameChange = (e) => {
  if (!e?.target?.value) handleFilterChange()
}

const handleResetFilters = () => {
  searchQuery.value = ''
  filterType.value = undefined
  filterTags.value = []
  filterAlbum.value = undefined
  filterUsername.value = ''
  filterRange.value = null
  current.value = 1
  fetchImages()
}


const handleDelete = (id) => {
  Modal.confirm({
    title: '确认删除',
    content: '确定要删除这张图片吗？',
    async onOk () {
      try {
        await axios.delete(`/api/admin/images/${id}`)
        message.success('删除成功')
        fetchImages()
      } catch ({ response }) {
        message.error(response?.data?.error)
      }
    }
  })
}

// 显示编辑图片弹窗并填充数据
const showEditModal = (record) => {
  editForm.value = {
    _id: record._id,
    remarks: record.remarks,
    tags: [...(record.tags || [])]
  }
  editModalVisible.value = true
  // 重置表单验证状态
  if (editFormRef.value) {
    editFormRef.value.resetFields()
  }
}

// 处理更新图片数据
const handleUpdateImage = async () => {
  try {
    await editFormRef.value.validate() // 验证编辑表单
    const imageId = editForm.value._id
    await axios.patch(`/api/admin/images/${imageId}`, {
      remarks: editForm.value.remarks,
      tags: editForm.value.tags || []
    })
    message.success('图片数据更新成功')
    editModalVisible.value = false
    fetchImages()
  } catch (error) {
    if (error?.response) {
      message.error(error.response.data?.error || '图片更新失败')
    }
  }
}


onMounted(() => {
  fetchImages()
  fetchFacets()
})
</script>

<style scoped>
.images {
  padding: 20px;
  margin-bottom: 100px;
}

.header {
  margin-bottom: 20px;
  display: flex;
  /* justify-content: flex-end; */
  /* 可以根据需要调整对齐方式 */
  align-items: center;
  flex-wrap: wrap;
  /* 防止在小屏幕上溢出 */
}

.header>* {
  margin-bottom: 10px;
  /* 给header内的元素添加底部间距 */
}


.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

.dim-text {
  color: #bbb;
}
</style>