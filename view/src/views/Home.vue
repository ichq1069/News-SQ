<template>
  <div class="home-container" @paste="handlePaste">
    <!-- 上传区域 -->
    <a-card class="upload-card">
      <p class="ant-upload-hint">
        您单次最多可以上传{{ userStore.config?.upload?.concurrentUploads }}个图片或视频文件, 最大文件大小：{{ userStore.config?.upload?.maxSize }}MB
        <span v-if="activeStorageName" class="storage-source-badge">存储源：{{ activeStorageName }}</span>
        <a-select
          v-if="isAdmin && storageSources.length > 1"
          :value="defaultSourceId"
          size="small"
          class="storage-switch"
          :loading="switchingSource"
          title="切换存储源：自己即时生效（会解除本人的存储组绑定），其他组绑定用户不受影响"
          @change="handleDefaultSourceSwitch"
        >
          <a-select-option v-for="s in storageSources" :key="s.id" :value="s.id">
            默认源：{{ s.name }}
          </a-select-option>
        </a-select>
      </p>
      <!-- 上传区域 -->
      <a-upload-dragger v-if="canUpload" :beforeUpload="beforeUpload" :accept="formats" multiple :maxCount="userStore.config?.upload?.concurrentUploads" :showUploadList="false">
        <p class="ant-upload-drag-icon">
          <CloudUploadOutlined />
        </p>
        <p class="ant-upload-text">点击、拖拽或粘贴图片或视频上传</p>
        <p class="ant-upload-hint">
          支持格式：{{ mimeTypes }}
        </p>
      </a-upload-dragger>
      <div v-else class="upload-guest-disabled">
        <p class="ant-upload-text">游客上传已关闭，请登录后上传</p>
        <a-button type="primary" @click="loginPrompt">登录后上传</a-button>
      </div>
      <div v-if="canUpload" class="upload-visibility">
        <a-switch v-model:checked="uploadIsPublic" checked-children="公开" un-checked-children="私密" />
        <span class="visibility-label">{{ uploadIsPublic ? '上传后公开到图片广场，随时可在"我的"里切换' : '上传后仅自己可见' }}</span>
        <a-select
          v-if="userStore.token || userStore.config?.site?.anonymousUpload"
          v-model:value="uploadAlbumId"
          placeholder="存入相册（可选，游客仅可选开启游客上传的相册）"
          allow-clear
          show-search
          :filter-option="false"
          style="width: 240px; margin-left: 12px;"
          @search="uploadPicker.search = $event || ''"
          @change="handleAlbumSelect($event, 'upload')"
        >
          <a-select-option v-for="album in uploadPicker.filtered" :key="album._id" :value="album._id">
            {{ album.name }}
          </a-select-option>
          <a-select-option v-if="uploadPicker.candidate" :value="`__create__${uploadPicker.candidate}`">
            创建新相册「{{ uploadPicker.candidate }}」
          </a-select-option>
        </a-select>
        <a-input
          v-if="!userStore.token && uploadAlbumId"
          v-model:value="uploadEmail"
          placeholder="游客上传请填写邮箱（用于审核通知与登录后关联）"
          style="width: 240px; margin-left: 12px;"
        />
        <a-select
          v-model:value="uploadTags"
          mode="tags"
          placeholder="添加标签（最多20个，回车确认）"
          allow-clear
          style="width: 260px; margin-left: 12px;"
          :max-tag-count="3"
        />
        <a-button
          v-if="userStore.token && parseEnabled"
          style="margin-left: 12px;"
          @click="openParse"
        >
          <LinkOutlined /> 链接解析
        </a-button>
      </div>
      <!-- 文件列表 -->
      <div class="file-list" v-if="fileList.length > 0">
        <div class="file-list-header">
          <span>文件列表 ({{ fileList.length }})</span>
          <div class="file-list-actions">
            <a-button type="primary" @click="startUpload" :loading="uploading" :disabled="!fileList.some(f => f.status === 'waiting')">
              批量上传
            </a-button>
            <a-button @click="clearList" :disabled="!fileList.some(f => f.status === 'waiting' || f.status === 'uploading')">
              清空列表
            </a-button>
          </div>
        </div>
        <div class="file-items">
          <div v-for="file in fileList" :key="file.uid" class="file-item">
            <div class="file-preview">
              <video v-if="file.type?.startsWith('video/')" :src="file.preview" muted preload="metadata"></video>
              <img v-else :src="file.preview" :alt="file.name" />
            </div>
            <div class="file-info">
              <div class="file-name">{{ file.name }}</div>
              <div class="file-size">{{ formatFileSize(file.size) }}</div>
              <div class="file-status">
                <template v-if="file.status === 'uploading'">
                  <a-progress :percent="file.percent" size="small" />
                </template>
                <template v-else-if="file.status === 'success'">
                  <span class="success-text">上传成功</span>
                </template>
                <template v-else-if="file.status === 'error'">
                  <span class="error-text">{{ file.error }}</span>
                </template>
              </div>
            </div>
            <div class="file-actions">
              <a-tooltip title="上传" v-if="file.status === 'waiting'">
                <a-button type="text" @click="uploadSingleFile(file)">
                  <UploadOutlined />
                </a-button>
              </a-tooltip>
              <a-tooltip title="删除">
                <a-button type="text" danger @click="removeFile(file)" :disabled="file.status === 'uploading'">
                  <DeleteOutlined />
                </a-button>
              </a-tooltip>
            </div>
          </div>
        </div>
      </div>
    <div v-if="uploadedImages[activeTab].length > 0" class="result-panel">
      <!-- 复制按钮 -->
      <a-button class="copyAll" type="primary" @click="copyImages">一键复制</a-button>
      <!-- 格式切换 -->
      <a-tabs v-model:activeKey="activeTab">
        <a-tab-pane v-for="item in tabList" :key="item.key" :tab="item.tab" class="link-items">
          <div v-for="(img, idx) in uploadedImages[activeTab]" :key="idx" class="link-item">
            <div class="link-content" @click="copySingleLink('.link-content', img)">
              {{ img }}
            </div>
            <a-tooltip title="复制">
              <a-button type="link" class="link" @click="copySingleLink('.link', img)">
                <template #icon>
                  <CopyOutlined />
                </template>
              </a-button>
            </a-tooltip>
          </div>
        </a-tab-pane>
      </a-tabs>
    </div>
    <a-modal
      v-model:open="parseVisible"
      title="链接解析存入"
      :footer="null"
      width="760px"
      @cancel="resetParse"
    >
      <div class="parse-box">
        <a-textarea
          v-model:value="parseUrl"
          :rows="3"
          placeholder="粘贴分享文案或链接（自动提取链接），例如 https://xhslink.cn/xxxx"
        />
        <div class="parse-actions">
          <a-button type="primary" :loading="parseLoading" @click="doParse">解析</a-button>
        </div>
        <template v-if="parseResult">
          <div class="parse-meta">
            {{ parseResult.title || '未命名内容' }} · {{ parseResult.platform }}
            <span v-if="parseResult.author"> · {{ parseResult.author }}</span>
          </div>
          <div class="parse-media">
            <div
              v-if="parseResult.videoUrl"
              class="parse-item"
              :class="{ selected: isSel('video') }"
              @click="toggleSel('video')"
            >
              <video :src="parseResult.videoUrl" muted preload="metadata"></video>
              <span class="parse-tag">视频</span>
            </div>
            <div
              v-if="parseResult.coverUrl"
              class="parse-item"
              :class="{ selected: isSel('cover') }"
              @click="toggleSel('cover')"
            >
              <img :src="parseResult.coverUrl" alt="封面" />
              <span class="parse-tag">封面</span>
            </div>
            <div
              v-for="(img, i) in parseResult.images"
              :key="i"
              class="parse-item"
              :class="{ selected: isSel('image', i) }"
              @click="toggleSel('image', i)"
            >
              <img :src="img" :alt="`图集${i + 1}`" />
            </div>
          </div>
          <div class="parse-target">
            <a-select
              v-model:value="parseAlbumId"
              placeholder="存入相册（可选，输入名称直接新建）"
              allow-clear
              show-search
              :filter-option="false"
              style="width: 240px;"
              @search="parsePicker.search = $event || ''"
              @change="handleAlbumSelect($event, 'parse')"
            >
              <a-select-option v-for="album in parsePicker.filtered" :key="album._id" :value="album._id">
                {{ album.name }}
              </a-select-option>
              <a-select-option v-if="parsePicker.candidate" :value="`__create__${parsePicker.candidate}`">
                创建新相册「{{ parsePicker.candidate }}」
              </a-select-option>
            </a-select>
            <a-switch
              v-model:checked="uploadIsPublic"
              checked-children="公开"
              un-checked-children="私密"
              style="margin-left: 12px;"
            />
            <span class="visibility-label">{{ uploadIsPublic ? '存入后公开到图片广场' : '存入后仅自己可见' }}</span>
          </div>
          <div class="parse-actions">
            <a-button
              type="primary"
              :loading="storing"
              :disabled="parseSelected.length === 0"
              @click="doStore"
            >
              存入所选（{{ parseSelected.length }}）
            </a-button>
            <span v-if="storeFailed.length" class="error-text parse-fail">
              失败 {{ storeFailed.length }} 项：{{ storeFailed.map(f => f.error).join('；') }}
            </span>
          </div>
        </template>
      </div>
    </a-modal>
    </a-card>
  </div>
</template>

<script setup>
import { ref, computed, reactive, onMounted, watch } from 'vue'
import ClipboardJS from 'clipboard'
import {
  CloudUploadOutlined,
  DeleteOutlined,
  CheckOutlined,
  CopyOutlined,
  UploadOutlined,
  LinkOutlined
} from '@ant-design/icons-vue'
import { message } from 'ant-design-vue'
import { useUserStore } from '@/stores/user'
import { useRoute, useRouter } from 'vue-router'
import axios from '@/stores/axios'
import { formatFileSize, resolveImageUrl } from '@/stores/formatDate'

const userStore = useUserStore()
const route = useRoute()
const fileList = ref([])
const images = ref([])
// 是否公开到图片广场
const uploadIsPublic = ref(true)
// 上传存入的相册（可选）
const uploadAlbumId = ref(undefined)
const uploadEmail = ref('')
// 本次上传附加的标签（随每张图片入库）
const uploadTags = ref([])
const myAlbums = ref([])

const fetchMyAlbums = async () => {
  if (!userStore.token) {
    myAlbums.value = []
    return
  }
  try {
    const { data } = await axios.post('/api/auth/albums/my')
    myAlbums.value = data.albums || []
  } catch {
    myAlbums.value = []
  }
}

const fetchTouristAlbums = async () => {
  // 登录用户的数据由 fetchMyAlbums 提供，此处只服务游客，不清空已有列表
  if (userStore.token) return
  try {
    const { data } = await axios.get('/api/public/albums/allow-tourist-upload')
    myAlbums.value = data.albums || []
  } catch {
    myAlbums.value = []
  }
}

// 相册下拉：可搜索选择，也可输入新名称直接创建
const uploadPicker = reactive({
  search: '',
  filtered: computed(() => {
    const q = uploadPicker.search.trim().toLowerCase()
    if (!q) return myAlbums.value
    return myAlbums.value.filter(a => (a.name || '').toLowerCase().includes(q))
  }),
  candidate: computed(() => {
    const name = uploadPicker.search.trim()
    if (!name) return ''
    return myAlbums.value.some(a => a.name === name) ? '' : name
  })
})
const parsePicker = reactive({
  search: '',
  filtered: computed(() => {
    const q = parsePicker.search.trim().toLowerCase()
    if (!q) return myAlbums.value
    return myAlbums.value.filter(a => (a.name || '').toLowerCase().includes(q))
  }),
  candidate: computed(() => {
    const name = parsePicker.search.trim()
    if (!name) return ''
    return myAlbums.value.some(a => a.name === name) ? '' : name
  })
})
const handleAlbumSelect = async (value, target) => {
  const picker = target === 'parse' ? parsePicker : uploadPicker
  picker.search = ''
  if (typeof value !== 'string' || !value.startsWith('__create__')) return
  const name = value.slice('__create__'.length).trim()
  if (!name) return
  try {
    const { data } = await axios.post('/api/auth/albums', { name })
    myAlbums.value.unshift(data.album)
    if (target === 'parse') {
      parseAlbumId.value = data.album._id
    } else {
      uploadAlbumId.value = data.album._id
    }
    message.success(`已创建相册「${name}」并选中`)
  } catch (error) {
    message.error(error.response?.data?.error || '创建相册失败')
    if (target === 'parse') {
      parseAlbumId.value = undefined
    } else {
      uploadAlbumId.value = undefined
    }
  }
}

onMounted(async () => {
  await fetchMyAlbums()
  await fetchTouristAlbums()
  // 相册页直达上传：?album=<id> 命中本人相册则预选，无效参数静默忽略
  const albumParam = route.query.album
  if (typeof albumParam === 'string' && myAlbums.value.some((a) => a._id === albumParam)) {
    uploadAlbumId.value = albumParam
  }
  checkParseEnabled()
  fetchAdminSources()
})
watch(() => userStore.token, () => {
  uploadAlbumId.value = undefined
  fetchMyAlbums()
  fetchAdminSources()
})

// ===== 链接解析存入 =====
const parseEnabled = ref(false)
const parseVisible = ref(false)
const parseUrl = ref('')
const parseLoading = ref(false)
const parseResult = ref(null)
const parseSelected = ref([])
const parseAlbumId = ref(undefined)
const storing = ref(false)
const storeFailed = ref([])

const checkParseEnabled = async () => {
  if (!userStore.token) return
  try {
    const { data } = await axios.get('/api/parse/config')
    parseEnabled.value = !!data.enabled
  } catch {
    parseEnabled.value = false
  }
}
watch(() => userStore.token, checkParseEnabled)

const selectionKey = (type, index) => (type === 'image' ? `image:${index}` : type)
const isSel = (type, index) => parseSelected.value.includes(selectionKey(type, index))
const toggleSel = (type, index) => {
  const key = selectionKey(type, index)
  const at = parseSelected.value.indexOf(key)
  if (at > -1) {
    parseSelected.value.splice(at, 1)
  } else {
    parseSelected.value.push(key)
  }
}

const openParse = () => {
  parseAlbumId.value = uploadAlbumId.value
  storeFailed.value = []
  parseVisible.value = true
}

const resetParse = () => {
  parseVisible.value = false
  storeFailed.value = []
}

// 从分享文案中提取链接（优先小红书域名，其次第一个 http(s) 链接）
const extractShareUrl = (text) => {
  const t = String(text || '').trim()
  if (!t) return ''
  if (/^https?:\/\//i.test(t) && !/\s/.test(t)) return t
  const matches = t.match(/https?:\/\/[^\s"'`<>，。！？、；：）】」』]+/gi) || []
  if (matches.length === 0) return t
  const xhs = matches.find(u => /xhslink\.|xiaohongshu\.com/i.test(u))
  return xhs || matches[0]
}

const doParse = async () => {
  const extracted = extractShareUrl(parseUrl.value)
  if (!extracted) {
    message.warning('请粘贴分享链接')
    return
  }
  if (extracted !== parseUrl.value.trim()) {
    parseUrl.value = extracted
    message.info('已自动提取链接')
  }
  parseLoading.value = true
  parseResult.value = null
  parseSelected.value = []
  try {
    const { data } = await axios.post('/api/parse', { url: extracted })
    parseResult.value = data
    const keys = []
    if (data.videoUrl) keys.push('video')
    data.images.forEach((_, i) => keys.push(`image:${i}`))
    parseSelected.value = keys
  } catch (error) {
    message.error(error.response?.data?.error || '解析失败')
  } finally {
    parseLoading.value = false
  }
}

const doStore = async () => {
  const items = parseSelected.value.map((key) => {
    const [type, index] = key.split(':')
    return { type, index: index === undefined ? 0 : Number(index) }
  })
  storing.value = true
  storeFailed.value = []
  try {
    const { data } = await axios.post('/api/parse/store', {
      url: parseUrl.value.trim(),
      items,
      albumId: parseAlbumId.value || undefined,
      isPublic: uploadIsPublic.value
    })
    ;(data.succeeded || []).forEach((s) => {
      const link = s.type === 'local'
        ? (userStore.config?.site?.url || '') + s.url
        : s.url
      onUploadSuccess(s.name, link)
    })
    storeFailed.value = data.failed || []
    if ((data.succeeded || []).length > 0 && storeFailed.value.length === 0) {
      message.success(`已存入 ${data.succeeded.length} 项`)
      resetParse()
    } else if ((data.succeeded || []).length > 0) {
      message.warning(`已存入 ${data.succeeded.length} 项，${storeFailed.value.length} 项失败`)
    } else {
      message.error(storeFailed.value[0]?.error || '存入失败')
    }
  } catch (error) {
    const payload = error.response?.data
    if (payload?.failed) storeFailed.value = payload.failed
    message.error(payload?.error || '存入失败')
  } finally {
    storing.value = false
  }
}
const uploadedImages = ref({
  url: [],
  html: [],
  bbcode: [],
  markdown: []
})
const currentIndex = ref(0)
const activeTab = ref('url')
const tabList = [
  {
    key: 'url',
    tab: 'URL'
  },
  {
    key: 'html',
    tab: 'HTML'
  },
  {
    key: 'bbcode',
    tab: 'BBCode'
  },
  {
    key: 'markdown',
    tab: 'Markdown'
  }
]
const uploading = ref(false)

// 一键复制所有图片链接
const copyImages = () => {
  const clipboard = new ClipboardJS('.copyAll', {
    text: () => {
      return uploadedImages.value[activeTab.value].join('\n')
    }
  })
  clipboard.on('success', (e) => {
    images.value = []
    fileList.value = []
    uploadedImages.value = {
      url: [],
      html: [],
      bbcode: [],
      markdown: []
    }
    currentIndex.value = 0
    e.clearSelection()
    message.success('链接已复制到剪贴板')
    clipboard.destroy()
  })
  clipboard.on('error', (e) => {
    message.error('复制失败, 请手动复制')
    clipboard.destroy()
  })
}

// 上传成功后调用此方法
const onUploadSuccess = (name, uri) => {
  const { url, html, bbcode, markdown } = uploadedImages.value
  url.push(uri)
  html.push(`<img src="${uri}" alt="${name}" />`)
  bbcode.push(`[img]${uri}[/img]`)
  markdown.push(`![${name}](${uri})`)
  currentIndex.value = uploadedImages.value[activeTab.value].length - 1
}

// 当前生效的存储源（登录用户优先取 info 的按组解析结果，游客取站点默认源）
const activeStorageName = computed(() => {
  const source = userStore.user?.storage || userStore.config?.storage
  return source?.name || ''
})

// 管理员在上传区直接切换站点默认存储源
const isAdmin = computed(() => userStore.user?.role === 'admin')
// 是否允许上传：登录用户始终可传；游客仅在开启匿名上传时可传
const canUpload = computed(() => userStore.token || !!userStore.config?.site?.anonymousUpload)
const router = useRouter()
const loginPrompt = () => {
  router.push({ path: '/login', query: { redirect: route.fullPath } })
}
const storageSources = ref([])
const defaultSourceId = ref('')
const switchingSource = ref(false)

const fetchAdminSources = async () => {
  if (!isAdmin.value) {
    storageSources.value = []
    defaultSourceId.value = ''
    return
  }
  try {
    const { data } = await axios.post('/api/admin/config')
    storageSources.value = (data.storage?.sources || [])
      .filter(s => s.enabled !== false)
      .map(s => ({ id: s.id, name: s.name || s.type }))
    defaultSourceId.value = data.storage?.defaultSourceId || storageSources.value[0]?.id || ''
  } catch {
    storageSources.value = []
  }
}

const handleDefaultSourceSwitch = async (sourceId) => {
  switchingSource.value = true
  try {
    const { data } = await axios.patch('/api/admin/config/default-source', { sourceId, applyToSelf: true })
    defaultSourceId.value = data.source.id
    const info = await axios.post('/api/auth/info')
    userStore.user = info.data
    message.success(data.selfDetached
      ? `已切换为「${data.source.name}」并解除你的存储组绑定，即时生效`
      : `站点默认存储源已切换为「${data.source.name}」，即时生效`)
  } catch (error) {
    message.error(error.response?.data?.error || '切换默认存储源失败')
  } finally {
    switchingSource.value = false
  }
}

// 生成MIME类型字符串：图片扩展映射 image/*，视频扩展映射 video/*（否则微信等按 accept 过滤只剩图片）
const VIDEO_EXTS = new Set(['mp4', 'mov', 'webm', 'avi', 'mkv', 'm4v'])
const formats = computed(() => {
  const allowedFormats = userStore.config?.upload?.allowedFormats
  if (!allowedFormats?.length) {
    return 'image/*,video/*'
  }
  return allowedFormats.map((f) => {
    const ext = String(f).toLowerCase()
    return VIDEO_EXTS.has(ext) ? `video/${ext}` : `image/${ext}`
  }).join(',')
})

// 生成文件扩展名字符串
const mimeTypes = computed(() => {
  const allowedFormats = userStore.config?.upload?.allowedFormats
  if (!allowedFormats?.length) {
    return 'all'
  }
  return allowedFormats.join(', ').toUpperCase()
})

const beforeUpload = (file) => {
  const isImage = file.type.startsWith('image/')
  const isVideo = file.type.startsWith('video/')
  if (!isImage && !isVideo) {
    message.error('只支持图片或视频文件！')
    return false
  }
  // 创建文件预览
  fileList.value.push({
    uid: Date.now() + Math.random().toString(36).slice(2),
    name: file.name,
    size: file.size,
    type: file.type,
    file,
    preview: URL.createObjectURL(file),
    status: 'waiting',
    percent: 0,
    error: ''
  })
  return false // 阻止自动上传
}

// 通用的上传函数
const uploadImage = async (file, onProgress) => {
  try {
    const { ip, config, token } = userStore
    const formData = new FormData()
    formData.append('image', file)
    formData.append('ip', ip?.ipv4 ? ip?.ipv4 : ip?.ipv6)
    formData.append('isPublic', String(uploadIsPublic.value))
    if (uploadTags.value.length) {
      formData.append('tags', JSON.stringify(uploadTags.value))
    }
    if (uploadAlbumId.value) {
      formData.append('albumId', uploadAlbumId.value)
    }
    if (!userStore.token && uploadEmail.value) {
      formData.append('email', uploadEmail.value)
    }
    const isTourist = config?.site?.anonymousUpload && !token ? '/api/tourist/upload' : '/api/upload'
    const { data } = await axios.post(isTourist, formData, {
      // 云端转存（telegram 等）可能超过全局 10s 超时，上传单独放宽到 120s
      timeout: 120000,
      // 并行上传：FormData 序列化相同会触发重复请求取消，此处放行
      allowConcurrent: true,
      onUploadProgress: (e) => {
        if (onProgress) {
          onProgress({ percent: Math.round((e.loaded / e.total) * 100) })
        }
      }
    })
    const { url, type, filename } = data
    images.value.unshift(data)
    onUploadSuccess(filename, resolveImageUrl(config?.site?.url, url))
    return data
  } catch (error) {
    throw error
  }
}

// 处理粘贴上传
const handlePaste = async (event) => {
  if (!canUpload.value) return
  const items = (event.clipboardData || window.Clipboard).items
  const imageFiles = []
  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    if (item.kind === 'file' && (item.type.startsWith('image/') || item.type.startsWith('video/'))) {
      const file = item.getAsFile()
      const preview = URL.createObjectURL(file)
      imageFiles.push({
        uid: Date.now() + i,
        name: file.name,
        size: file.size,
        type: file.type,
        file,
        preview
      })
    }
  }
  if (imageFiles.length > 0) {
    fileList.value.push(...imageFiles)
  }
}

// 开始上传：多文件并发传输，同一时间最多 4 个任务，单文件成败互不影响
const UPLOAD_CONCURRENCY = 4
const startUpload = async () => {
  const waitingFiles = fileList.value.filter(f => f.status === 'waiting')
  if (waitingFiles.length === 0) return

  uploading.value = true
  let cursor = 0
  const worker = async () => {
    while (cursor < waitingFiles.length) {
      const file = waitingFiles[cursor]
      cursor += 1
      await uploadSingleFile(file)
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(UPLOAD_CONCURRENCY, waitingFiles.length) }, () => worker())
  )
  uploading.value = false
}

// 移除文件
const removeFile = (file) => {
  const index = fileList.value.findIndex(f => f.uid === file.uid)
  if (index > -1) {
    fileList.value.splice(index, 1)
  }
}

// 清空列表
const clearList = () => {
  fileList.value = fileList.value.filter(f => f.status === 'success' || f.status === 'error')
}

// 复制单个链接
const copySingleLink = (event, link) => {
  const clipboard = new ClipboardJS(event, {
    text: () => link
  })
  clipboard.on('success', (e) => {
    e.clearSelection()
    message.success('链接已复制到剪贴板')
    clipboard.destroy()
  })
  clipboard.on('error', (e) => {
    message.error('复制失败, 请手动复制')
    clipboard.destroy()
  })
}

// 单个文件上传
const uploadSingleFile = async (file) => {
  const index = fileList.value.findIndex(f => f.uid === file.uid)
  if (index === -1) return
  fileList.value[index].status = 'uploading'
  fileList.value[index].percent = 0
  try {
    const result = await uploadImage(file.file, (progress) => {
      const idx = fileList.value.findIndex(f => f.uid === file.uid)
      if (idx > -1) {
        fileList.value[idx].percent = progress.percent
      }
    })
    fileList.value[index].status = 'success'
    fileList.value[index].url = resolveImageUrl(userStore.config?.site?.url, result.url)
    fileList.value[index].thumb = resolveImageUrl(userStore.config?.site?.url, result.thumb)
  } catch (error) {
    fileList.value[index].status = 'error'
    fileList.value[index].error = error.message || '上传失败'
  }
}
</script>

<style scoped>
.home-container {
  padding: 24px;
  max-width: 1200px;
  margin: 0 auto;
}

.upload-card {
  margin-bottom: 24px;
}

.storage-source-badge {
  margin-left: 12px;
  padding: 1px 8px;
  font-size: 12px;
  color: #1677ff;
  background: #e6f4ff;
  border-radius: 10px;
}

.storage-switch {
  margin-left: 8px;
  min-width: 150px;
  font-size: 12px;
  vertical-align: middle;
}

.upload-visibility {
  margin-top: 12px;
}

.upload-guest-disabled {
  padding: 32px 0;
  text-align: center;
}

.upload-guest-disabled .ant-upload-text {
  margin-bottom: 12px;
}

.visibility-label {
  margin-left: 8px;
  color: rgba(0, 0, 0, 0.65);
  font-size: 13px;
}

.gallery-card {
  margin-top: 24px;
}

.ant-upload-drag-icon {
  font-size: 48px;
  color: #40a9ff;
}

.ant-upload-text {
  font-size: 16px;
  margin: 8px 0;
}

.ant-upload-hint {
  color: rgba(0, 0, 0, 0.45);
  margin-bottom: 10px;
}

.custom-upload-item {
  display: flex;
  align-items: center;
  padding: 8px;
  border: 1px solid #f0f0f0;
  border-radius: 4px;
  margin-bottom: 8px;
}

.upload-item-preview {
  width: 48px;
  height: 48px;
  margin-right: 12px;
  border-radius: 4px;
  overflow: hidden;
  background: #fafafa;
  display: flex;
  align-items: center;
  justify-content: center;
}

.upload-item-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.upload-item-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #999;
  font-size: 20px;
}

.upload-item-info {
  flex: 1;
  min-width: 0;
}

.upload-item-name {
  font-size: 14px;
  color: #333;
  margin-bottom: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.upload-item-status {
  font-size: 12px;
  color: #999;
}

.upload-item-actions {
  margin-left: 12px;
}

:deep(.ant-upload-list) {
  margin-top: 16px;
}

:deep(.ant-upload-list-item) {
  padding: 0;
  border: none;
  margin-bottom: 8px;
}

:deep(.ant-upload-list-item-info) {
  padding: 0;
}

:deep(.ant-upload-list-item-actions) {
  display: none;
}

:deep(.ant-btn) {
  margin-right: 10px;
}

.link-items {
  max-height: 220px;
  overflow: auto;
}

.link-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 0;
  margin-bottom: 8px;
  border-radius: 4px;
}

.link-content {
  flex: 1;
  margin-right: 12px;
  padding: 4px 8px;
  background: #fff;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.link-content:hover {
  border-color: #40a9ff;
}

:deep(.ant-btn-link) {
  padding: 4px 8px;
  height: auto;
}

:deep(.ant-btn-link:hover) {
  background: #f0f0f0;
  border-radius: 4px;
}

.file-list {
  margin-top: 16px;
  margin-bottom: 16px;
  border: 1px solid #f0f0f0;
  border-radius: 4px;
}

.file-list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  background: #fafafa;
  border-bottom: 1px solid #f0f0f0;
}

.file-list-actions {
  display: flex;
}

.file-items {
  padding: 8px;
  max-height: 340px;
  overflow: auto;
}

.file-item {
  display: flex;
  align-items: center;
  padding: 8px;
  border-radius: 4px;
  transition: background-color 0.3s;
}

.file-item:hover {
  background-color: #f5f5f5;
}

.file-preview {
  width: 48px;
  height: 48px;
  margin-right: 12px;
  border-radius: 4px;
  overflow: hidden;
}

.file-preview img,
.file-preview video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  background: #000;
}

.file-info {
  flex: 1;
  min-width: 0;
}

.file-name {
  font-size: 14px;
  margin-bottom: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.file-size {
  font-size: 12px;
  color: #999;
  margin-bottom: 4px;
}

.file-status {
  font-size: 12px;
}

.success-text {
  color: #52c41a;
}

.error-text {
  color: #ff4d4f;
}

.file-actions {
  margin-left: 12px;
}

.result-panel {
  margin-top: 10px;
}

.parse-box {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.parse-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.parse-meta {
  color: #666;
  font-size: 13px;
}

.parse-media {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 10px;
  max-height: 320px;
  overflow-y: auto;
}

.parse-item {
  position: relative;
  border: 2px solid transparent;
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  aspect-ratio: 3 / 4;
  background: #f5f5f5;
}

.parse-item.selected {
  border-color: #1677ff;
}

.parse-item img,
.parse-item video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.parse-tag {
  position: absolute;
  left: 4px;
  bottom: 4px;
  padding: 0 6px;
  font-size: 12px;
  color: #fff;
  background: rgba(0, 0, 0, 0.65);
  border-radius: 4px;
}

.parse-target {
  display: flex;
  align-items: center;
}

.parse-fail {
  font-size: 12px;
}
</style>