<template>
  <div class="public-album-detail">
    <a-card>
      <template #title>
        <div class="card-title">
          <span>
            {{ user?.username === userStore?.user?.username ? '我' : user?.username }}的相册：{{ album?.name || accessInfo?.albumName || '...' }}
          </span>
          <a-button @click="router.go(-1)">返回</a-button>
        </div>
      </template>

      <!-- 私域授权面板 -->
      <div v-if="accessDenied" class="access-gate">
        <a-result status="lock" :sub-title="`相册「${accessInfo?.albumName || ''}」仅对授权用户开放`">
          <template #extra>
            <div class="gate-box" v-if="accessInfo?.hasPassword">
              <p>输入访问密码查看相册</p>
              <a-input-password
                v-model:value="unlockPassword"
                placeholder="访问密码"
                style="max-width: 260px; margin: 0 auto 10px;"
                @press-enter="handleUnlock"
              />
              <a-button type="primary" :loading="unlocking" @click="handleUnlock">解锁</a-button>
            </div>
            <div class="gate-box" v-if="userStore.token">
              <p v-if="accessInfo?.reason === 'request_pending'" class="pending-tip">申请已提交，等待相册创建者审批</p>
              <template v-else>
                <a-input
                  v-model:value="requestMessage"
                  placeholder="申请留言（可选）"
                  style="max-width: 260px; margin: 0 auto 10px;"
                  maxlength="200"
                />
                <a-button type="primary" :loading="requesting" @click="handleRequest">申请访问</a-button>
              </template>
            </div>
            <div class="gate-box" v-else>
              <a-button type="primary" @click="router.push('/login')">登录后申请访问</a-button>
            </div>
          </template>
        </a-result>
      </div>

      <a-spin v-else :spinning="loadingAlbum || loadingImages">
        <a-empty v-if="images.length === 0 && !loadingImages" description="暂无图片" />
        <div v-else class="image-grid">
          <div v-for="image in images" :key="image._id" class="image-item">
            <a-card hoverable>
              <template #cover>
                <a-image :src="resolveImageUrl(userStore?.config?.site?.url, image.thumb)" :preview="{ 
                  src: resolveImageUrl(userStore?.config?.site?.url, image.url)
                }" />
              </template>
              <a-card-meta>
                <template #title>{{ image.filename }}</template>
                <template #description>
                  <div class="image-tags">
                    <a-tag v-for="tag in image.tags" :key="tag">{{ tag }}</a-tag>
                  </div>
                </template>
              </a-card-meta>
            </a-card>
          </div>
        </div>
      </a-spin>
      <div class="pagination" v-if="!accessDenied && totalImages > pageSizeImages">
        <a-pagination v-model:current="currentImages" :total="totalImages" :page-size="pageSizeImages" @change="handleImagesPageChange" />
      </div>
    </a-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import { useUserStore } from '@/stores/user'
import axios from '@/stores/axios'
import { resolveImageUrl } from '@/stores/formatDate'
import qs from 'qs'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const userId = ref(null)
const albumId = ref(null)
const user = ref(null)
const album = ref(null)
const images = ref([])
const loadingAlbum = ref(false)
const loadingImages = ref(false)

// 图片列表分页状态
const currentImages = ref(1)
const pageSizeImages = ref(20)
const totalImages = ref(0)

// 私域授权状态
const accessDenied = ref(false)
const accessInfo = ref(null)
const unlockPassword = ref('')
const unlocking = ref(false)
const requestMessage = ref('')
const requesting = ref(false)

const tokenKey = () => `album_access_${albumId.value}`

const albumAccessHeaders = () => {
  const token = localStorage.getItem(tokenKey())
  return token ? { 'x-album-access-token': token } : {}
}

// 获取相册所属用户基本信息
const fetchUserInfo = async (id) => {
  try {
    const { data } = await axios.post(`/api/public/users/${id}`)
    user.value = data
  } catch ({ response }) {
    message.error(response?.data?.error)
  }
}


// 获取相册内的图片列表
const fetchImagesInAlbum = async (id) => {
  loadingImages.value = true
  images.value = []
  totalImages.value = 0
  accessDenied.value = false
  try {
    const { data } = await axios.post(`/api/public/albums/${id}/images`, qs.stringify({
      page: currentImages.value,
      limit: pageSizeImages.value
    }), { headers: albumAccessHeaders() })
    images.value = data.images
    totalImages.value = data.total
    album.value = data.album
  } catch ({ response }) {
    if (response?.status === 401) {
      accessDenied.value = true
      accessInfo.value = response.data
    } else {
      message.error(response?.data?.error)
    }
  } finally {
    loadingImages.value = false
  }
}

// 提交访问密码
const handleUnlock = async () => {
  if (!unlockPassword.value) {
    message.warning('请输入访问密码')
    return
  }
  unlocking.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/unlock`, {
      password: unlockPassword.value
    })
    localStorage.setItem(tokenKey(), data.token)
    unlockPassword.value = ''
    message.success('解锁成功')
    fetchImagesInAlbum(albumId.value)
  } catch ({ response }) {
    message.error(response?.data?.error || '解锁失败')
  } finally {
    unlocking.value = false
  }
}

// 提交访问申请
const handleRequest = async () => {
  requesting.value = true
  try {
    const { data } = await axios.post(`/api/public/albums/${albumId.value}/access-request`, {
      message: requestMessage.value
    })
    message.success(data.message)
    accessInfo.value = { ...(accessInfo.value || {}), reason: 'request_pending' }
    requestMessage.value = ''
  } catch ({ response }) {
    message.error(response?.data?.error || '申请失败')
  } finally {
    requesting.value = false
  }
}

// 处理图片列表分页变化
const handleImagesPageChange = (page) => {
  currentImages.value = page
  fetchImagesInAlbum(albumId.value)
}


onMounted(() => {
  userId.value = route.params.userId
  albumId.value = route.params.albumId
  currentImages.value = 1
  fetchUserInfo(userId.value)
  fetchImagesInAlbum(albumId.value)
})


</script>

<style scoped>
.public-album-detail {
  padding: 20px;
  max-width: 1000px;
  /* 可以适当放宽宽度 */
  margin: 0 auto;
}

.card-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
}

.card-title>span {
  flex-grow: 1;
  margin-right: 10px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.access-gate {
  padding: 30px 0 10px;
  text-align: center;
}

.gate-box {
  margin-top: 14px;
}

.gate-box p {
  margin-bottom: 8px;
}

.pending-tip {
  color: #faad14;
}


.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  /* 调整图片网格布局 */
  gap: 15px;
  margin-top: 15px;
}

.image-item .ant-card-cover {
  height: 150px;
  /* 调整图片封面高度 */
  overflow: hidden;
}

.image-item .ant-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-tags {
  margin-top: 8px;
}

.pagination {
  margin-top: 20px;
  text-align: center;
}

/* 可以从 My.vue 复制其他通用样式 */
/* ... existing styles from My.vue if needed ... */
</style>