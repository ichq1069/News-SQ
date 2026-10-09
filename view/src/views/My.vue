<template>
  <div class="my-images">
    <a-card>
      <template #title>
        <div class="card-title">
          <span>我的图片</span>
          <div>
            <a-button style="margin-right: 10px;" @click="showCreateAlbumModal">创建相册</a-button>
            <a-button type="primary">
              <router-link to="/">
                <upload-outlined />
                上传图片
              </router-link>
            </a-button>
          </div>
        </div>
      </template>
      <a-spin :spinning="loadingImages || loadingAlbums">
        <div class="album-list-overview">
          <a-card hoverable @click="selectAlbum(null)">
            <a-card-meta title="独立图片">
              <template #description>
                共 {{ standaloneCount }} 张
              </template>
            </a-card-meta>
          </a-card>
          <a-card hoverable v-for="album in albums" :key="album._id" @click="selectAlbum(album)">
            <template #cover>
              <a-image v-if="album.coverImage || album.coverFallback" :src="resolveImageUrl(userStore.config.site.url, (album.coverImage || album.coverFallback).thumb)" :preview="false" />
              <div v-else class="none-cover">无封面</div>
            </template>
            <a-card-meta :title="album.name">
              <template #description>
                <div>{{ permissionText(album.permission) }} · {{ album.imageCount || 0 }} 张</div>
                <div class="album-updated">{{ formatDate(album.updatedAt) }}更新</div>
              </template>
            </a-card-meta>
            <template #actions>
              <a-button v-if="album.permission !== 'private'" type="link" @click.stop="copyAlbumShare($event, album)">分享</a-button>
              <a-button type="link" @click.stop>
                <router-link :to="`/my/albums/${album._id}/manage`">管理</router-link>
              </a-button>
              <a-button type="link" @click.stop="showEditAlbumModal(album)">编辑</a-button>
              <a-button type="link" danger @click.stop="deleteAlbum(album)">删除</a-button>
            </template>
          </a-card>
        </div>
        <h2 class="album-heading">
          <span>
            {{ selectedAlbum ? selectedAlbum.name : '独立图片' }}
            <small v-if="selectedAlbum">({{ permissionText(selectedAlbum.permission) }})</small>
          </span>
          <span v-if="selectedAlbum" class="heading-actions">
            <a-button>
              <router-link :to="{ path: '/', query: { album: selectedAlbum._id } }">上传到此相册</router-link>
            </a-button>
            <a-button @click="showAddImagesModal">添加图片</a-button>
            <a-button :type="manageMode ? 'default' : 'primary'" :danger="manageMode" @click="toggleManageMode">
              {{ manageMode ? '退出管理' : '管理图片' }}
            </a-button>
          </span>
        </h2>
        <div v-if="manageMode" class="manage-toolbar">
          <a-checkbox :checked="isAllSelected" @change="onSelectAllChange">全选本页</a-checkbox>
          <span class="manage-count">已选 {{ selectedIds.length }} / {{ images.length }} 张</span>
          <a-space wrap>
            <a-button size="small" :disabled="!selectedIds.length" @click="batchMoveOut">移出相册</a-button>
            <a-dropdown>
              <a-button size="small" :disabled="!selectedIds.length">移动到<DownOutlined /></a-button>
              <template #overlay>
                <a-menu @click="handleBatchMoveMenu">
                  <a-menu-item v-for="al in moveTargetAlbums" :key="al._id">{{ al.name }}</a-menu-item>
                </a-menu>
              </template>
            </a-dropdown>
            <a-button size="small" :disabled="!selectedIds.length" @click="batchSetPublic(true)">公开</a-button>
            <a-button size="small" :disabled="!selectedIds.length" @click="batchSetPublic(false)">私密</a-button>
            <a-button size="small" danger :disabled="!selectedIds.length" @click="batchDeleteImages">删除</a-button>
            <a-button size="small" :disabled="!selectedIds.length" @click="clearSelect">取消选择</a-button>
          </a-space>
        </div>
        <a-empty v-if="images.length === 0 && !loadingImages" description="暂无图片" />
        <div v-else class="image-grid">
          <div v-for="image in images" :key="image._id" class="image-item" :class="{ 'is-selected': selectedIds.includes(image._id) }">
            <a-card hoverable>
              <template #cover>
                <div class="cover-wrap" @click="manageMode && toggleSelect(image)">
                  <a-checkbox
                    v-if="manageMode"
                    class="select-check"
                    :checked="selectedIds.includes(image._id)"
                    @click.stop
                    @change="toggleSelect(image)"
                  />
                  <MediaCell v-if="!manageMode" :item="image" @click="showImageInfo(image)" />
                  <img v-else :src="resolveImageUrl(userStore.config.site.url, image.thumb)" :alt="image.filename" class="cover-img" />
                </div>
              </template>
              <a-card-meta>
                <template #title>{{ image.filename }}</template>
                <template #description>
                  <div class="image-info">
                    <span>{{ formatFileSize(image.size) }}</span>
                    <span>{{ formatDate(image.date) }}</span>
                  </div>
                  <div class="image-tags">
                    <a-tag v-if="image.isPublic === false" color="red">私密</a-tag>
                    <a-tag v-for="tag in image.tags" :key="tag">{{ tag }}</a-tag>
                  </div>
                </template>
              </a-card-meta>
              <template #actions>
                <a-button type="link" @click="copyImages($event, image, userStore)">
                  <LinkOutlined />
                  复制
                </a-button>
                <a-dropdown>
                  <a class="ant-dropdown-link" @click.prevent>
                    <DownOutlined />
                    更多
                  </a>
                  <template #overlay>
                    <a-menu>
                      <a-sub-menu key="album" title="修改相册">
                        <a-menu-item :disabled="!image.album" @click="handleMoveImage(image._id, null)">独立图片</a-menu-item>
                        <a-menu-item v-for="album in albums" :key="album._id" :disabled="image.album === album._id" @click="handleMoveImage(image._id, album._id)">
                          {{ album.name }}
                        </a-menu-item>
                      </a-sub-menu>
                      <a-menu-item @click="showEditImageTagsModal(image)">
                        {{ image.tags.length ? '修改标签' : '添加标签' }}
                      </a-menu-item>
                      <a-menu-item @click="toggleImagePublic(image)">
                        {{ (image.isPublic ?? true) ? '设为私密' : '公开到图片广场' }}
                      </a-menu-item>
                      <a-menu-item @click="deleteImage(image)">
                        删除图片
                      </a-menu-item>
                    </a-menu>
                  </template>
                </a-dropdown>
              </template>
            </a-card>
          </div>
        </div>
        <div class="pagination">
          <a-pagination v-model:current="current" :total="total" :page-size="pageSize" @change="handlePageChange" />
        </div>
      </a-spin>
    </a-card>
    <ImageInfoModal v-model="modalOpen" v-model:imageInfo="imageInfo" v-model:imageKey="imageKey" :images="images" />
    <a-modal v-model:open="albumModalVisible" :title="isEditAlbum ? '编辑相册' : '创建相册'" @ok="handleSaveAlbum" @cancel="albumModalVisible = false">
      <a-form :model="albumForm" :rules="albumRules" ref="albumFormRef" layout="vertical">
        <a-form-item label="相册名称" name="name">
          <a-input v-model:value="albumForm.name" placeholder="请输入相册名称" />
        </a-form-item>
        <a-form-item label="权限" name="permission">
          <a-select v-model:value="albumForm.permission" placeholder="请选择相册权限">
            <a-select-option value="public">公开</a-select-option>
            <a-select-option value="private">私有</a-select-option>
            <a-select-option value="restricted">私域</a-select-option>
          </a-select>
        </a-form-item>
        <a-form-item v-if="albumForm.permission === 'restricted'" label="访问密码" name="accessPassword">
          <a-input-password
            v-model:value="albumForm.accessPassword"
            :placeholder="isEditAlbum ? '设置或修改访问密码，留空保持不变' : '私域访问密码（可选）'"
          />
          <div class="form-hint">访客可凭密码解锁，也可由你审批申请或加入白名单</div>
        </a-form-item>
        <a-form-item v-if="isEditAlbum" label="封面图片">
          <a-button type="primary" style="margin-right: 10px;" @click="showImageSelectModal">选择图片</a-button>
          <a-button type="primary" danger @click="removeCoverImage" v-if="albumForm.coverImage">移除封面</a-button>
          <div v-if="albumForm.coverImage" style="margin-top: 10px;">
            <a-image :src="resolveImageUrl(userStore.config.site.url, albumForm.coverImage.thumb)" :height="96" />
          </div>
        </a-form-item>
        <a-form-item v-if="isEditAlbum" label="相册图片">
          <a-button @click="enterAlbumManage">管理图片（多选移出/移动/公开/删除）</a-button>
        </a-form-item>

        <template v-if="isEditAlbum && albumForm.permission === 'restricted'">
          <a-divider orientation="left" style="margin: 8px 0;">白名单成员</a-divider>
          <div class="whitelist-add">
            <a-input v-model:value="whitelistUsername" placeholder="输入注册用户名" style="width: 200px;" />
            <a-button type="primary" :loading="whitelistLoading" @click="addWhitelist" style="margin-left: 8px;">添加</a-button>
          </div>
          <div class="whitelist-list" v-if="albumDetail?.whitelist?.length">
            <a-tag v-for="u in albumDetail.whitelist" :key="u._id" closable @close.prevent="removeWhitelist(u)">
              {{ u.username }}
            </a-tag>
          </div>
          <a-empty v-else description="白名单为空" :image-style="{ height: '40px' }" />

          <a-divider orientation="left" style="margin: 12px 0 8px;">访问申请</a-divider>
          <a-spin :spinning="requestsLoading">
            <div v-if="pendingRequests.length" class="request-list">
              <div v-for="r in pendingRequests" :key="r._id" class="request-item">
                <span class="request-user">{{ r.user?.username || '未知用户' }}</span>
                <span class="request-msg" v-if="r.message">{{ r.message }}</span>
                <span class="request-time">{{ formatDate(r.createdAt) }}</span>
                <a-space>
                  <a-button size="small" type="primary" @click="approveRequest(r)">通过</a-button>
                  <a-button size="small" danger @click="rejectRequest(r)">驳回</a-button>
                </a-space>
              </div>
            </div>
            <a-empty v-else description="暂无待审批申请" :image-style="{ height: '40px' }" />
          </a-spin>
        </template>
      </a-form>
    </a-modal>
    <a-modal v-model:open="editImageTagsModalVisible" title="标签" @ok="handleUpdateImageTags" @cancel="editImageTagsModalVisible = false">
      <a-select v-model:value="imageToEditTags.tags" mode="tags" placeholder="输入标签，按回车键添加" style="width: 100%" />
    </a-modal>
    <a-modal v-model:open="imageSelectModalVisible" title="选择相册封面" width="80%" :footer="null">
      <a-spin :spinning="loadingImagesSelect">
        <a-empty v-if="imagesSelect.length === 0 && !loadingImagesSelect" description="暂无图片可选" />
        <div v-else class="image-select-grid">
          <div v-for="image in imagesSelect" :key="image._id" class="image-select-item" @click="selectCoverImage(image)">
            <a-card hoverable :bodyStyle="{ padding: '5px' }">
              <img :src="resolveImageUrl(userStore.config.site.url, image.thumb)" :alt="image.filename" style="width: 100%; height: 120px; object-fit: cover;" />
              <p style="text-align: center; margin-top: 5px; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ image.filename }}</p>
            </a-card>
          </div>
        </div>
        <div class="pagination" style="margin-top: 20px;">
          <a-pagination v-model:current="currentSelect" :total="totalSelect" :page-size="pageSizeSelect" @change="fetchImagesSelect" />
        </div>
      </a-spin>
    </a-modal>
    <a-modal
      v-model:open="addImagesModalVisible"
      :title="selectedAlbum ? `添加图片到「${selectedAlbum.name}」` : '添加图片'"
      width="80%"
      :ok-text="`加入 ${selectedAddIds.length} 张`"
      :ok-button-props="{ disabled: selectedAddIds.length === 0 }"
      @ok="confirmAddImages"
      @cancel="addImagesModalVisible = false"
    >
      <a-spin :spinning="loadingAddImages">
        <a-empty v-if="addImagesList.length === 0 && !loadingAddImages" description="没有可加入的图片（独立图片与其他相册的图片会显示在这里）" />
        <div v-else class="image-select-grid">
          <div
            v-for="image in addImagesList"
            :key="image._id"
            class="image-select-item"
            :class="{ 'is-selected': selectedAddIds.includes(image._id) }"
            @click="toggleAddImage(image)"
          >
            <a-card hoverable :bodyStyle="{ padding: '5px' }">
              <img :src="resolveImageUrl(userStore.config.site.url, image.thumb)" :alt="image.filename" style="width: 100%; height: 120px; object-fit: cover;" />
              <p style="text-align: center; margin-top: 5px; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ image.filename }}</p>
            </a-card>
          </div>
        </div>
        <div class="pagination" style="margin-top: 20px;">
          <a-pagination v-model:current="currentAddPage" :total="totalAdd" :page-size="pageSizeAdd" @change="fetchAddImages" />
        </div>
      </a-spin>
    </a-modal>
  </div>
</template>

<script setup>
import qs from 'qs'
import { ref, onMounted, computed } from 'vue'
import { message, Modal } from 'ant-design-vue'
import { formatDate, formatFileSize, copyImages, copyText, resolveImageUrl } from '@/stores/formatDate'
import { UploadOutlined, DeleteOutlined, LinkOutlined, DownOutlined } from '@ant-design/icons-vue'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import { encodeAlbumId } from '@/stores/url'
import ImageInfoModal from '@/components/ImageInfoModal.vue'
import MediaCell from '@/components/MediaCell.vue'

const userStore = useUserStore()
const loadingImages = ref(false)
const loadingAlbums = ref(false)
const images = ref([])
const total = ref(0)
const current = ref(1)
const pageSize = ref(12)
const modalOpen = ref(false)
const imageInfo = ref({})
const imageKey = ref(0)

const albums = ref([])
const standaloneCount = ref(0)
const selectedAlbum = ref(null)

const albumModalVisible = ref(false)
const isEditAlbum = ref(false)
const albumFormRef = ref(null)
const albumForm = ref({
  _id: null,
  name: '',
  permission: 'public',
  coverImage: null
})
const albumRules = {
  name: [{ required: true, message: '请输入相册名称', trigger: 'blur' }],
  permission: [{ required: true, message: '请选择权限', trigger: 'change' }],
}
const editImageTagsModalVisible = ref(false)
const imageToEditTags = ref(null)

const imageSelectModalVisible = ref(false)
const loadingImagesSelect = ref(false)
const imagesSelect = ref([])
const totalSelect = ref(0)
const currentSelect = ref(1)
const pageSizeSelect = ref(20)

const getMyImages = async () => {
  loadingImages.value = true
  try {
    const params = {
      page: current.value,
      limit: pageSize.value
    }
    if (selectedAlbum.value !== undefined && selectedAlbum.value !== null) {
      params.albumId = selectedAlbum.value._id
    } else {
      params.albumId = 'standalone'
    }
    const { data } = await axios.post('/api/auth/my', qs.stringify(params))
    images.value = data.images
    total.value = data.total
  } catch ({ response }) {
    message.error(response?.data?.error)
  } finally {
    loadingImages.value = false
  }
}

const getMyAlbums = async () => {
  loadingAlbums.value = true
  try {
    const { data } = await axios.post('/api/auth/albums/my')
    albums.value = data.albums || []
    standaloneCount.value = data.standaloneCount || 0
  } catch ({ response }) {
    message.error(response?.data?.error)
  } finally {
    loadingAlbums.value = false
  }
}

const fetchImagesSelect = async () => {
  loadingImagesSelect.value = true
  try {
    const { data } = await axios.post('/api/auth/my', qs.stringify({
      page: currentSelect.value,
      limit: pageSizeSelect.value
    }))
    imagesSelect.value = data.images
    totalSelect.value = data.total
  } catch ({ response }) {
    message.error(response?.data?.error)
  } finally {
    loadingImagesSelect.value = false
  }
}

const addImagesModalVisible = ref(false)
const loadingAddImages = ref(false)
const addImagesList = ref([])
const totalAdd = ref(0)
const currentAddPage = ref(1)
const pageSizeAdd = ref(20)
const selectedAddIds = ref([])

const fetchAddImages = async () => {
  loadingAddImages.value = true
  try {
    const { data } = await axios.post('/api/auth/my', qs.stringify({
      page: currentAddPage.value,
      limit: pageSizeAdd.value
    }))
    // 排除已在当前相册的图片
    addImagesList.value = (data.images || []).filter(img => img.album !== selectedAlbum.value._id)
    totalAdd.value = data.total
  } catch ({ response }) {
    message.error(response?.data?.error)
  } finally {
    loadingAddImages.value = false
  }
}

const showAddImagesModal = () => {
  if (!selectedAlbum.value) return
  currentAddPage.value = 1
  addImagesList.value = []
  totalAdd.value = 0
  selectedAddIds.value = []
  fetchAddImages()
  addImagesModalVisible.value = true
}

const toggleAddImage = (image) => {
  const idx = selectedAddIds.value.indexOf(image._id)
  if (idx === -1) {
    selectedAddIds.value.push(image._id)
  } else {
    selectedAddIds.value.splice(idx, 1)
  }
}

const confirmAddImages = async () => {
  if (selectedAddIds.value.length === 0) return
  try {
    const { data } = await axios.patch('/api/auth/images/album/batch', {
      imageIds: selectedAddIds.value,
      albumId: selectedAlbum.value._id
    })
    message.success(data.message)
    addImagesModalVisible.value = false
    getMyImages()
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

const deleteImage = async (image) => {
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除图片 "${image.filename}" 吗？`,
    async onOk () {
      try {
        await axios.delete(`/api/auth/images/${image._id}`)
        message.success('删除成功')
        getMyImages()
        if (!selectedAlbum.value) {
          getMyAlbums()
        }
      } catch ({ response }) {
        message.error(response?.data?.error)
      }
    }
  })
}

const showImageInfo = (image) => {
  imageInfo.value = image
  modalOpen.value = true
}

const handlePageChange = (page) => {
  current.value = page
  getMyImages()
}

const selectAlbum = (album) => {
  selectedAlbum.value = album
  current.value = 1
  total.value = 0
  images.value = []
  manageMode.value = false
  selectedIds.value = []
  getMyImages()
}

// 相册图片管理模式：多选增删改查
const manageMode = ref(false)
const selectedIds = ref([])
const isAllSelected = computed(() => images.value.length > 0 && images.value.every(img => selectedIds.value.includes(img._id)))
const moveTargetAlbums = computed(() => albums.value.filter(al => al._id !== selectedAlbum.value?._id))

const toggleManageMode = () => {
  manageMode.value = !manageMode.value
  selectedIds.value = []
}

const toggleSelect = (image) => {
  if (!manageMode.value) return
  const idx = selectedIds.value.indexOf(image._id)
  if (idx === -1) {
    selectedIds.value.push(image._id)
  } else {
    selectedIds.value.splice(idx, 1)
  }
}

const onSelectAllChange = (e) => {
  const pageIds = images.value.map(img => img._id)
  if (e.target.checked) {
    selectedIds.value = Array.from(new Set([...selectedIds.value, ...pageIds]))
  } else {
    const pageSet = new Set(pageIds)
    selectedIds.value = selectedIds.value.filter(id => !pageSet.has(id))
  }
}

const clearSelect = () => {
  selectedIds.value = []
}

const runBatchAction = async (request) => {
  try {
    const { data } = await request
    message.success(data.message)
    selectedIds.value = []
    getMyImages()
    getMyAlbums()
  } catch ({ response }) {
    message.error(response?.data?.error || '操作失败')
  }
}

const batchMoveOut = () => {
  if (!selectedIds.value.length) return
  runBatchAction(axios.patch('/api/auth/images/album/batch', {
    imageIds: selectedIds.value,
    albumId: null
  }))
}

const handleBatchMoveMenu = ({ key }) => {
  if (!selectedIds.value.length) return
  runBatchAction(axios.patch('/api/auth/images/album/batch', {
    imageIds: selectedIds.value,
    albumId: key
  }))
}

const batchSetPublic = (isPublic) => {
  if (!selectedIds.value.length) return
  runBatchAction(axios.patch('/api/auth/images/public/batch', {
    imageIds: selectedIds.value,
    isPublic
  }))
}

const batchDeleteImages = () => {
  if (!selectedIds.value.length) return
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除选中的 ${selectedIds.value.length} 张图片吗？删除后不可恢复。`,
    async onOk () {
      await runBatchAction(axios.post('/api/auth/images/delete/batch', {
        imageIds: selectedIds.value
      }))
    }
  })
}

const copyAlbumShare = (event, album) => {
  const shareUrl = `${userStore.config.site.url}/a/${encodeAlbumId(album._id)}`
  copyText(event, shareUrl)
}

const permissionText = (permission) => {
  return { public: '公开', private: '私有', restricted: '私域' }[permission] || permission
}

const showCreateAlbumModal = () => {
  isEditAlbum.value = false
  albumForm.value = { _id: null, name: '', permission: 'public', tags: [], coverImage: null, accessPassword: '' }
  albumModalVisible.value = true
  if (albumFormRef.value) {
    albumFormRef.value.resetFields()
  }
}

// 私域管理状态（白名单 + 审批）
const whitelistUsername = ref('')
const whitelistLoading = ref(false)
const albumDetail = ref(null)
const pendingRequests = ref([])
const requestsLoading = ref(false)

const fetchAlbumPrivateDetail = async (albumId) => {
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}`)
    albumDetail.value = data.album
  } catch {
    albumDetail.value = null
  }
}

const fetchPendingRequests = async (albumId) => {
  requestsLoading.value = true
  try {
    const { data } = await axios.get(`/api/auth/albums/${albumId}/access-requests`, {
      params: { status: 'pending' }
    })
    pendingRequests.value = data.requests || []
  } catch {
    pendingRequests.value = []
  } finally {
    requestsLoading.value = false
  }
}

const addWhitelist = async () => {
  if (!whitelistUsername.value.trim()) {
    message.warning('请输入用户名')
    return
  }
  whitelistLoading.value = true
  try {
    const { data } = await axios.post(`/api/auth/albums/${albumForm.value._id}/whitelist`, {
      username: whitelistUsername.value.trim()
    })
    message.success(data.message)
    whitelistUsername.value = ''
    await fetchAlbumPrivateDetail(albumForm.value._id)
    await fetchPendingRequests(albumForm.value._id)
  } catch ({ response }) {
    message.error(response?.data?.error || '添加失败')
  } finally {
    whitelistLoading.value = false
  }
}

const removeWhitelist = async (user) => {
  try {
    await axios.delete(`/api/auth/albums/${albumForm.value._id}/whitelist/${user._id}`)
    message.success('已移出白名单')
    await fetchAlbumPrivateDetail(albumForm.value._id)
  } catch ({ response }) {
    message.error(response?.data?.error || '移除失败')
  }
}

const approveRequest = async (request) => {
  try {
    await axios.patch(`/api/auth/access-requests/${request._id}`, { action: 'approve' })
    message.success('已通过申请')
    await fetchAlbumPrivateDetail(albumForm.value._id)
    await fetchPendingRequests(albumForm.value._id)
  } catch ({ response }) {
    message.error(response?.data?.error || '操作失败')
  }
}

const rejectRequest = async (request) => {
  try {
    await axios.patch(`/api/auth/access-requests/${request._id}`, { action: 'reject' })
    message.success('已驳回申请')
    await fetchPendingRequests(albumForm.value._id)
  } catch ({ response }) {
    message.error(response?.data?.error || '操作失败')
  }
}

const showEditAlbumModal = (album) => {
  isEditAlbum.value = true
  albumForm.value = {
    _id: album._id,
    name: album.name,
    permission: album.permission,
    tags: album.tags || [],
    coverImage: album.coverImage || null,
    accessPassword: ''
  }
  albumModalVisible.value = true
  if (albumFormRef.value) {
    albumFormRef.value.resetFields()
  }
  if (album.permission === 'restricted') {
    fetchAlbumPrivateDetail(album._id)
    fetchPendingRequests(album._id)
  } else {
    albumDetail.value = null
    pendingRequests.value = []
  }
}

const enterAlbumManage = () => {
  const target = albums.value.find(al => al._id === albumForm.value._id)
  albumModalVisible.value = false
  if (!target) return
  if (selectedAlbum.value?._id !== target._id) {
    selectAlbum(target)
  }
  manageMode.value = true
}

const handleSaveAlbum = async () => {
  try {
    await albumFormRef.value.validate()
    const submitData = {
      name: albumForm.value.name,
      permission: albumForm.value.permission,
      coverImage: albumForm.value.coverImage ? albumForm.value.coverImage._id : null
    }
    // 访问密码：创建时填写即设置；编辑时填写才修改（留空保持不变）
    if (albumForm.value.permission === 'restricted' && albumForm.value.accessPassword) {
      submitData.accessPassword = albumForm.value.accessPassword
    }
    if (isEditAlbum.value) {
      await axios.patch(`/api/auth/albums/${albumForm.value._id}`, submitData)
      message.success('相册更新成功')
    } else {
      await axios.post('/api/auth/albums', submitData)
      message.success('相册创建成功')
    }
    albumModalVisible.value = false
    getMyAlbums()
    if (isEditAlbum.value && selectedAlbum.value && selectedAlbum.value._id === albumForm.value._id) {
      const index = albums.value.findIndex(a => a._id === albumForm.value._id)
      if (index !== -1) {
        getMyAlbums()
      }
    }
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

const deleteAlbum = (album) => {
  Modal.confirm({
    title: '确认删除相册',
    content: `确定要删除相册 "${album.name}" 吗？相册内的图片将被移出相册，但不会被删除。`,
    async onOk () {
      try {
        await axios.delete(`/api/auth/albums/${album._id}`)
        message.success('相册已删除，图片已移出')
        getMyAlbums()
        if (selectedAlbum.value && selectedAlbum.value._id === album._id) {
          selectAlbum(null)
        }
      } catch ({ response }) {
        message.error(response?.data?.error)
      }
    }
  })
}

const handleMoveImage = async (imageId, albumId) => {
  try {
    await axios.patch(`/api/auth/images/${imageId}/album`, { albumId })
    message.success(albumId ? '图片已添加到相册' : '图片已移出相册')
    getMyImages()
    getMyAlbums()
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

const toggleImagePublic = async (image) => {
  try {
    const next = !(image.isPublic ?? true)
    const { data } = await axios.patch(`/api/auth/images/${image._id}/public`, { isPublic: next })
    image.isPublic = data.isPublic
    message.success(data.message)
  } catch ({ response }) {
    message.error(response?.data?.error || '操作失败')
  }
}

const showEditImageTagsModal = (image) => {
  imageToEditTags.value = image
  editImageTagsModalVisible.value = true
}

const handleUpdateImageTags = async () => {
  if (!imageToEditTags.value) return
  try {
    const imageId = imageToEditTags.value._id
    await axios.patch(`/api/auth/images/${imageId}/tags`, {
      tags: imageToEditTags.value.tags
    })
    message.success('图片标签更新成功')
    editImageTagsModalVisible.value = false
    getMyImages()
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}

const showImageSelectModal = () => {
  currentSelect.value = 1
  imagesSelect.value = []
  totalSelect.value = 0
  fetchImagesSelect()
  imageSelectModalVisible.value = true
}

const selectCoverImage = (image) => {
  albumForm.value.coverImage = image
  imageSelectModalVisible.value = false
}

const removeCoverImage = () => {
  albumForm.value.coverImage = null
}

onMounted(() => {
  getMyAlbums()
  selectAlbum(null)
})
</script>

<style scoped>
.my-images {
  padding: 20px;
}

.card-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
}

.card-title>* {
  margin-bottom: 5px;
}

.album-list-overview,
.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 20px;
  margin-bottom: 20px;
}

.album-list-overview .ant-card {
  width: 200px;
  margin-bottom: 20px;
  display: inline-block;
  margin-right: 10px;
}

.none-cover {
  height: 100px;
  background-color: #f0f0f0;
  text-align: center;
  line-height: 100px;
}

.image-tags {
  margin-top: 8px;
}

.image-item {
  width: 100%;
}

.image-item.is-selected :deep(.ant-card) {
  border-color: #1677ff;
  box-shadow: 0 0 0 1px #1677ff;
}

.cover-wrap {
  position: relative;
  height: 100%;
}

.cover-wrap .cover-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.select-check {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 3;
  padding: 2px 4px;
  background: #fff;
  border-radius: 4px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
}

.manage-toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 10px 14px;
  margin-bottom: 14px;
  background: #fafafa;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
}

.manage-count {
  color: rgba(0, 0, 0, 0.45);
  font-size: 13px;
}

.heading-actions {
  display: flex;
  gap: 8px;
}

.image-info {
  display: flex;
  justify-content: space-between;
  color: rgba(0, 0, 0, 0.45);
}

:deep(.ant-card-cover),
:deep(.ant-image-img) {
  height: 150px;
}

.image-item :deep(.ant-card-meta-description) {
  white-space: normal;
}

.pagination {
  text-align: center;
  margin-top: 20px;
}

:deep(.ant-image) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

:deep(.ant-image-mask) {
  border-radius: 8px 8px 0 0;
}

.image-select-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
  max-height: 50vh;
  overflow-y: auto;
  padding-right: 10px;
}

.image-select-item {
  cursor: pointer;
}

.image-select-item.is-selected :deep(.ant-card) {
  border-color: #1890ff;
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.25);
}

.album-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.form-hint {
  font-size: 12px;
  color: rgba(0, 0, 0, 0.45);
  margin-top: 4px;
}

.whitelist-add {
  margin-bottom: 8px;
}

.whitelist-list {
  margin-bottom: 6px;
}

.request-list {
  max-height: 180px;
  overflow-y: auto;
}

.request-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px dashed rgba(0, 0, 0, 0.12);
}

.request-user {
  font-weight: 500;
  min-width: 70px;
}

.request-msg {
  flex: 1;
  color: rgba(0, 0, 0, 0.65);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.request-time {
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
}

.album-updated {
  color: rgba(0, 0, 0, 0.45);
  font-size: 12px;
}

/* 平板 768-1199 */
@media (min-width: 768px) and (max-width: 1199.98px) {
  .my-images {
    padding: 16px;
  }
}

/* 手机 <768 */
@media (max-width: 767.98px) {
  .my-images {
    padding: 12px 10px;
  }

  .album-list-overview,
  .image-grid,
  .image-select-grid {
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 12px;
  }

  .album-list-overview .ant-card {
    width: 100%;
    display: block;
    margin-right: 0;
  }

  .card-title {
    flex-direction: column;
    align-items: stretch;
  }

  .album-heading {
    flex-wrap: wrap;
    gap: 8px;
  }

  .manage-toolbar {
    gap: 10px;
    padding: 10px;
  }

  .manage-toolbar :deep(.ant-btn),
  .heading-actions :deep(.ant-btn),
  .pagination :deep(.ant-btn),
  .image-item :deep(.ant-dropdown-trigger) {
    min-height: 40px;
  }

  :deep(.ant-card-cover),
  :deep(.ant-image-img) {
    height: 120px;
  }

  .request-item {
    flex-wrap: wrap;
    gap: 4px;
  }
}
</style>