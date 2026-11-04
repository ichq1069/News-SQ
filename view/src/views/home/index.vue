<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import type { Ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import type { AxiosRequestConfig } from 'axios';
import ClipboardJS from 'clipboard';
import {
  CloudUploadOutlined,
  CopyOutlined,
  DeleteOutlined,
  LinkOutlined,
  UploadOutlined
} from '@ant-design/icons-vue';
import axios from '@/stores/axios';
import { copyText, formatFileSize, resolveImageUrl } from '@/stores/formatDate';
import { useUserStore } from '@/stores/user';

defineOptions({
  name: 'HomePage'
});

const userStore = useUserStore();
const route = useRoute();
const router = useRouter();

interface Album {
  _id: string;
  name: string;
}

type FileStatus = 'waiting' | 'uploading' | 'success' | 'error';

interface FileItem {
  uid: string;
  name: string;
  size: number;
  type: string;
  file: File;
  preview: string;
  status: FileStatus;
  percent: number;
  error: string;
  url?: string;
  thumb?: string;
}

interface UploadResponse {
  url: string;
  type: string;
  filename: string;
  thumb?: string;
}

interface ParseResultData {
  title?: string;
  platform: string;
  author?: string;
  videoUrl?: string;
  coverUrl?: string;
  images: string[];
}

interface StoreFailedItem {
  error: string;
}

const fileList = ref<FileItem[]>([]);
const images = ref<UploadResponse[]>([]);
// 是否公开到图片广场
const uploadIsPublic = ref(true);
// 上传存入的相册（可选）
const uploadAlbumId = ref<string | null>(null);
const uploadEmail = ref('');
// 本次上传附加的标签（随每张图片入库）
const uploadTags = ref<string[]>([]);
const myAlbums = ref<Album[]>([]);

const uploadCfg = computed(() => userStore.config?.upload as Record<string, any> | undefined);

const fetchMyAlbums = async () => {
  if (!userStore.token) {
    myAlbums.value = [];
    return;
  }
  try {
    const { data } = await axios.post('/api/auth/albums/my');
    myAlbums.value = data.albums || [];
  } catch {
    myAlbums.value = [];
  }
};

const fetchTouristAlbums = async () => {
  // 登录用户的数据由 fetchMyAlbums 提供，此处只服务游客，不清空已有列表
  if (userStore.token) return;
  try {
    const { data } = await axios.get('/api/public/albums/allow-tourist-upload');
    myAlbums.value = data.albums || [];
  } catch {
    myAlbums.value = [];
  }
};

// 相册下拉：可搜索选择，也可输入新名称直接创建
const uploadPickerSearch = ref('');
const parsePickerSearch = ref('');

function useAlbumPicker(search: Ref<string>) {
  return {
    filtered: computed(() => {
      const q = search.value.trim().toLowerCase();
      if (!q) return myAlbums.value;
      return myAlbums.value.filter(a => (a.name || '').toLowerCase().includes(q));
    }),
    candidate: computed(() => {
      const name = search.value.trim();
      if (!name) return '';
      return myAlbums.value.some(a => a.name === name) ? '' : name;
    })
  };
}

const uploadPicker = useAlbumPicker(uploadPickerSearch);
const parsePicker = useAlbumPicker(parsePickerSearch);

function albumOptions(picker: ReturnType<typeof useAlbumPicker>) {
  const opts = picker.filtered.value.map(a => ({ label: a.name, value: a._id }));
  if (picker.candidate.value) {
    opts.push({ label: `创建新相册「${picker.candidate.value}」`, value: `__create__${picker.candidate.value}` });
  }
  return opts;
}

const uploadAlbumOptions = computed(() => albumOptions(uploadPicker));
const parseAlbumOptions = computed(() => albumOptions(parsePicker));

function onAlbumSearch(value: string, target: 'upload' | 'parse') {
  if (target === 'parse') {
    parsePickerSearch.value = value || '';
  } else {
    uploadPickerSearch.value = value || '';
  }
}

const handleAlbumSelect = async (value: string | null, target: 'upload' | 'parse') => {
  if (target === 'parse') {
    parsePickerSearch.value = '';
  } else {
    uploadPickerSearch.value = '';
  }
  if (typeof value !== 'string' || !value.startsWith('__create__')) return;
  const name = value.slice('__create__'.length).trim();
  if (!name) return;
  try {
    const { data } = await axios.post('/api/auth/albums', { name });
    myAlbums.value.unshift(data.album);
    if (target === 'parse') {
      parseAlbumId.value = data.album._id;
    } else {
      uploadAlbumId.value = data.album._id;
    }
    window.$message?.success(`已创建相册「${name}」并选中`);
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '创建相册失败');
    if (target === 'parse') {
      parseAlbumId.value = null;
    } else {
      uploadAlbumId.value = null;
    }
  }
};

onMounted(async () => {
  await fetchMyAlbums();
  await fetchTouristAlbums();
  // 相册页直达上传：?album=<id> 命中本人相册则预选，无效参数静默忽略
  const albumParam = route.query.album;
  if (typeof albumParam === 'string' && myAlbums.value.some(a => a._id === albumParam)) {
    uploadAlbumId.value = albumParam;
  }
  checkParseEnabled();
  fetchAdminSources();
  await resumeZipJob();
});

watch(
  () => userStore.token,
  () => {
    uploadAlbumId.value = null;
    fetchMyAlbums();
    fetchAdminSources();
  }
);

// ===== 链接解析存入 =====
const parseEnabled = ref(false);
const parseVisible = ref(false);
const parseUrl = ref('');
const parseLoading = ref(false);
const parseResult = ref<ParseResultData | null>(null);
const parseSelected = ref<string[]>([]);
const parseAlbumId = ref<string | null>(null);
const storing = ref(false);
const storeFailed = ref<StoreFailedItem[]>([]);

const checkParseEnabled = async () => {
  if (!userStore.token) {
    parseEnabled.value = false;
    return;
  }
  try {
    const { data } = await axios.get('/api/parse/config');
    parseEnabled.value = !!data.enabled;
  } catch {
    parseEnabled.value = false;
  }
};
watch(() => userStore.token, checkParseEnabled);

const selectionKey = (type: string, index?: number) => (type === 'image' ? `image:${index}` : type);
const isSel = (type: string, index?: number) => parseSelected.value.includes(selectionKey(type, index));
const toggleSel = (type: string, index?: number) => {
  const key = selectionKey(type, index);
  const at = parseSelected.value.indexOf(key);
  if (at > -1) {
    parseSelected.value.splice(at, 1);
  } else {
    parseSelected.value.push(key);
  }
};

const openParse = () => {
  parseAlbumId.value = uploadAlbumId.value;
  storeFailed.value = [];
  parseVisible.value = true;
};

const resetParse = () => {
  parseVisible.value = false;
  storeFailed.value = [];
};

// 从分享文案中提取链接（优先小红书域名，其次第一个 http(s) 链接）
const extractShareUrl = (text: string) => {
  const t = String(text || '').trim();
  if (!t) return '';
  if (/^https?:\/\//i.test(t) && !/\s/.test(t)) return t;
  const matches = t.match(/https?:\/\/[^\s"'`<>，。！？、；：）】」』]+/gi) || [];
  if (matches.length === 0) return t;
  const xhs = matches.find(u => /xhslink\.|xiaohongshu\.com/i.test(u));
  return xhs || matches[0];
};

const doParse = async () => {
  const extracted = extractShareUrl(parseUrl.value);
  if (!extracted) {
    window.$message?.warning('请粘贴分享链接');
    return;
  }
  if (extracted !== parseUrl.value.trim()) {
    parseUrl.value = extracted;
    window.$message?.info('已自动提取链接');
  }
  parseLoading.value = true;
  parseResult.value = null;
  parseSelected.value = [];
  try {
    const { data } = await axios.post('/api/parse', { url: extracted });
    parseResult.value = data;
    const keys: string[] = [];
    if (data.videoUrl) keys.push('video');
    data.images.forEach((_: string, i: number) => keys.push(`image:${i}`));
    parseSelected.value = keys;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '解析失败');
  } finally {
    parseLoading.value = false;
  }
};

const doStore = async () => {
  const items = parseSelected.value.map(key => {
    const [type, index] = key.split(':');
    return { type, index: index === undefined ? 0 : Number(index) };
  });
  storing.value = true;
  storeFailed.value = [];
  try {
    const { data } = await axios.post('/api/parse/store', {
      url: parseUrl.value.trim(),
      items,
      albumId: parseAlbumId.value || undefined,
      isPublic: uploadIsPublic.value
    });
    (data.succeeded || []).forEach((s: { type: string; url: string; name: string }) => {
      const link = s.type === 'local' ? (userStore.config?.site?.url || '') + s.url : s.url;
      onUploadSuccess(s.name, link);
    });
    storeFailed.value = data.failed || [];
    if ((data.succeeded || []).length > 0 && storeFailed.value.length === 0) {
      window.$message?.success(`已存入 ${data.succeeded.length} 项`);
      resetParse();
    } else if ((data.succeeded || []).length > 0) {
      window.$message?.warning(`已存入 ${data.succeeded.length} 项，${storeFailed.value.length} 项失败`);
    } else {
      window.$message?.error(storeFailed.value[0]?.error || '存入失败');
    }
  } catch (error: any) {
    const payload = error.response?.data;
    if (payload?.failed) storeFailed.value = payload.failed;
    window.$message?.error(payload?.error || '存入失败');
  } finally {
    storing.value = false;
  }
};

interface UploadedLinks {
  url: string[];
  html: string[];
  bbcode: string[];
  markdown: string[];
}

const uploadedImages = ref<UploadedLinks>({
  url: [],
  html: [],
  bbcode: [],
  markdown: []
});
const activeTab = ref('url');
const tabList = [
  { key: 'url', tab: 'URL' },
  { key: 'html', tab: 'HTML' },
  { key: 'bbcode', tab: 'BBCode' },
  { key: 'markdown', tab: 'Markdown' }
] as const;
const uploading = ref(false);

// 一键复制所有图片链接
const copyImages = () => {
  const clipboard = new ClipboardJS('.copyAll', {
    text: () => uploadedImages.value[activeTab.value as keyof UploadedLinks].join('\n')
  });
  clipboard.on('success', e => {
    images.value = [];
    fileList.value = [];
    uploadedImages.value = { url: [], html: [], bbcode: [], markdown: [] };
    e.clearSelection();
    window.$message?.success('链接已复制到剪贴板');
    clipboard.destroy();
  });
  clipboard.on('error', () => {
    window.$message?.error('复制失败, 请手动复制');
    clipboard.destroy();
  });
};

// 上传成功后调用此方法
const onUploadSuccess = (name: string, uri: string) => {
  const { url, html, bbcode, markdown } = uploadedImages.value;
  url.push(uri);
  html.push(`<img src="${uri}" alt="${name}" />`);
  bbcode.push(`[img]${uri}[/img]`);
  markdown.push(`![${name}](${uri})`);
};

// 当前生效的存储源（登录用户优先取 info 的按组解析结果，游客取站点默认源）
const activeStorageName = computed(() => {
  const source = (userStore.user?.storage as Record<string, any> | undefined) || (userStore.config?.storage as Record<string, any> | undefined);
  return source?.name || '';
});

// 管理员在上传区直接切换站点默认存储源
const isAdmin = computed(() => userStore.user?.role === 'admin');
// 是否允许上传：登录用户始终可传；游客仅在开启匿名上传时可传
const canUpload = computed(() => userStore.token || !!userStore.config?.site?.anonymousUpload);
const loginPrompt = () => {
  router.push({ path: '/login', query: { redirect: route.fullPath } });
};
const storageSources = ref<{ id: string; name: string }[]>([]);
const defaultSourceId = ref('');
const switchingSource = ref(false);

const fetchAdminSources = async () => {
  if (!isAdmin.value) {
    storageSources.value = [];
    defaultSourceId.value = '';
    return;
  }
  try {
    const { data } = await axios.post('/api/admin/config');
    storageSources.value = (data.storage?.sources || [])
      .filter((s: Record<string, any>) => s.enabled !== false)
      .map((s: Record<string, any>) => ({ id: s.id, name: s.name || s.type }));
    defaultSourceId.value = data.storage?.defaultSourceId || storageSources.value[0]?.id || '';
  } catch {
    storageSources.value = [];
  }
};

const handleDefaultSourceSwitch = async (sourceId: string | null) => {
  if (!sourceId) return;
  switchingSource.value = true;
  try {
    const { data } = await axios.patch('/api/admin/config/default-source', { sourceId, applyToSelf: true });
    defaultSourceId.value = data.source.id;
    const info = await axios.post('/api/auth/info');
    userStore.user = info.data;
    window.$message?.success(
      data.selfDetached
        ? `已切换为「${data.source.name}」并解除你的存储组绑定，即时生效`
        : `站点默认存储源已切换为「${data.source.name}」，即时生效`
    );
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '切换默认存储源失败');
  } finally {
    switchingSource.value = false;
  }
};

// 生成MIME类型字符串：图片扩展映射 image/*，视频扩展映射 video/*（否则微信等按 accept 过滤只剩图片）
const VIDEO_EXTS = new Set(['mp4', 'mov', 'webm', 'avi', 'mkv', 'm4v']);
const formats = computed(() => {
  const allowedFormats = uploadCfg.value?.allowedFormats;
  if (!allowedFormats?.length) {
    return 'image/*,video/*';
  }
  return allowedFormats
    .map((f: unknown) => {
      const ext = String(f).toLowerCase();
      return VIDEO_EXTS.has(ext) ? `video/${ext}` : `image/${ext}`;
    })
    .join(',');
});

// 生成文件扩展名字符串
const mimeTypes = computed(() => {
  const allowedFormats = uploadCfg.value?.allowedFormats;
  if (!allowedFormats?.length) {
    return 'all';
  }
  return allowedFormats.join(', ').toUpperCase();
});

const fileInputRef = ref<HTMLInputElement | null>(null);

function openFilePicker() {
  fileInputRef.value?.click();
}

function acceptFiles(files: File[]) {
  const maxConcurrent = Number(uploadCfg.value?.concurrentUploads) || fileList.value.length + files.length;
  for (const file of files) {
    const isImage = file.type.startsWith('image/');
    const isVideo = file.type.startsWith('video/');
    if (!isImage && !isVideo) {
      window.$message?.error('只支持图片或视频文件！');
      continue;
    }
    const waiting = fileList.value.filter(f => f.status === 'waiting').length;
    if (waiting >= maxConcurrent) {
      window.$message?.warning(`单次最多上传 ${maxConcurrent} 个文件`);
      break;
    }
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
    });
  }
}

function onInputChange(event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.files?.length) {
    acceptFiles(Array.from(input.files));
  }
  input.value = '';
}

function onDrop(event: DragEvent) {
  const files = Array.from(event.dataTransfer?.files || []);
  if (files.length) {
    acceptFiles(files);
  }
}

// 通用的上传函数
const uploadImage = async (file: File, onProgress?: (p: { percent: number }) => void) => {
  const { config, token } = userStore;
  const formData = new FormData();
  formData.append('image', file);
  formData.append('ip', userStore.ip?.ipv4 ? userStore.ip.ipv4 : userStore.ip?.ipv6 || '');
  formData.append('isPublic', String(uploadIsPublic.value));
  if (uploadTags.value.length) {
    formData.append('tags', JSON.stringify(uploadTags.value));
  }
  if (uploadAlbumId.value) {
    formData.append('albumId', uploadAlbumId.value);
  }
  if (!userStore.token && uploadEmail.value) {
    formData.append('email', uploadEmail.value);
  }
  const isTourist = config?.site?.anonymousUpload && !token ? '/api/tourist/upload' : '/api/upload';
  const { data } = await axios.post(isTourist, formData, {
    // 云端转存（telegram 等）可能超过全局 10s 超时，上传单独放宽到 120s
    timeout: 120000,
    // 并行上传：FormData 序列化相同会触发重复请求取消，此处放行
    allowConcurrent: true,
    onUploadProgress: e => {
      if (onProgress && e.total) {
        onProgress({ percent: Math.round((e.loaded / e.total) * 100) });
      }
    }
  } as AxiosRequestConfig);
  images.value.unshift(data);
  onUploadSuccess(data.filename, resolveImageUrl(config?.site?.url as string, data.url));
  if (data?.dedup === 'phash') {
    window.$message?.info('检测到相似图片已存在，已复用既有图片');
  }
  return data as UploadResponse;
};

// 处理粘贴上传
const handlePaste = async (event: ClipboardEvent) => {
  if (!canUpload.value) return;
  const items = event.clipboardData?.items || [];
  const imageFiles: File[] = [];
  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    if (item.kind === 'file' && (item.type.startsWith('image/') || item.type.startsWith('video/'))) {
      const file = item.getAsFile();
      if (file) imageFiles.push(file);
    }
  }
  if (imageFiles.length > 0) {
    acceptFiles(imageFiles);
  }
};

const isValidUploadEmail = (value: string) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value.trim());
// 游客上传到相册必须填写有效邮箱；返回 false 时前端直接提示，避免无反馈
const ensureAlbumEmail = () => {
  if (userStore.token || !uploadAlbumId.value) return true;
  if (isValidUploadEmail(uploadEmail.value)) return true;
  window.$message?.error('请先填写正确的邮箱，再上传到相册');
  return false;
};

// 开始上传：多文件并发传输，同一时间最多 4 个任务，单文件成败互不影响
const UPLOAD_CONCURRENCY = 4;
const startUpload = async () => {
  if (!ensureAlbumEmail()) return;
  const waitingFiles = fileList.value.filter(f => f.status === 'waiting' || f.status === 'error');
  if (waitingFiles.length === 0) return;
  // 失败文件在补充邮箱等信息后可直接重试
  waitingFiles.forEach(file => {
    if (file.status === 'error') {
      file.status = 'waiting';
      file.error = '';
      file.percent = 0;
    }
  });

  uploading.value = true;
  let cursor = 0;
  const worker = async () => {
    while (cursor < waitingFiles.length) {
      const file = waitingFiles[cursor];
      cursor += 1;
      await uploadSingleFile(file);
    }
  };
  await Promise.all(Array.from({ length: Math.min(UPLOAD_CONCURRENCY, waitingFiles.length) }, () => worker()));
  uploading.value = false;
  const failed = waitingFiles.filter(file => file.status === 'error');
  if (failed.length) {
    window.$message?.error(`${failed.length} 个文件上传失败：${failed[0].error || '请稍后重试'}`);
  }
};

// 移除文件
const removeFile = (file: FileItem) => {
  const index = fileList.value.findIndex(f => f.uid === file.uid);
  if (index > -1) {
    fileList.value.splice(index, 1);
  }
};

// 清空列表
const clearList = () => {
  fileList.value = fileList.value.filter(f => f.status === 'success' || f.status === 'error');
};

// ===== 压缩包异步导入 =====
const zipFileRef = ref<HTMLInputElement | null>(null);
const zipImportToken = ref<string | null>(null);
const zipUploading = ref(false);
const zipUploadPercent = ref(0);
const zipBackup = ref<{ status?: string; url?: string; error?: string } | null>(null);
type ZipJobStatus = 'pending' | 'processing' | 'done' | 'failed';
const zipImportStatus = ref<ZipJobStatus>('pending');
const zipImportTotal = ref(0);
const zipImportProcessed = ref(0);
const zipImportCounts = ref<Record<string, number>>({});
const zipImportFailureReason = ref('');
const zipImportErrors = ref<string[]>([]);
let zipImportTimer: ReturnType<typeof setInterval> | null = null;

const zipImportVisible = computed(() => !!zipImportToken.value || zipUploading.value);
const zipImportPercent = computed(() => {
  if (zipUploading.value) return zipUploadPercent.value;
  return zipImportTotal.value ? Math.round((zipImportProcessed.value / zipImportTotal.value) * 100) : 0;
});
const zipImportStatusText = computed(() => {
  if (zipUploading.value) return `上传中 ${zipUploadPercent.value}%`;
  switch (zipImportStatus.value) {
    case 'pending': return '后台排队中';
    case 'processing': return `解压导入 ${zipImportProcessed.value}/${zipImportTotal.value}`;
    case 'done': return '导入完成';
    case 'failed': return '导入失败';
  }
});
const zipBackupText = computed(() => {
  const status = zipBackup.value?.status;
  if (!status || status === 'pending') return 'R2 备份等待中';
  if (status === 'uploading') return 'R2 备份上传中';
  if (status === 'done') return 'R2 备份完成';
  if (status === 'skipped') return 'R2 未配置，已跳过备份';
  return 'R2 备份失败';
});
const zipBackupType = computed(() => {
  const status = zipBackup.value?.status;
  if (status === 'done') return 'success';
  if (status === 'failed') return 'error';
  if (status === 'skipped') return 'warning';
  return 'info';
});
const zipProgressStatus = computed(() => {
  if (zipImportStatus.value === 'done') return 'success';
  if (zipImportStatus.value === 'failed') return 'error';
  return 'info';
});
const zipTagType = computed(() => {
  if (zipUploading.value) return 'info';
  if (zipImportStatus.value === 'done') return 'success';
  if (zipImportStatus.value === 'failed') return 'error';
  return 'info';
});

const stopZipPolling = () => {
  if (zipImportTimer) {
    clearInterval(zipImportTimer);
    zipImportTimer = null;
  }
};

const showZipSummary = () => {
  const c = zipImportCounts.value;
  const parts: string[] = [];
  if (c.imported) parts.push(`成功导入 ${c.imported} 个`);
  if (c.md5Hits) parts.push(`MD5 秒传 ${c.md5Hits} 个`);
  if (c.phashHits) parts.push(`感知去重 ${c.phashHits} 个`);
  if (c.skippedNonImage) parts.push(`跳过非图片 ${c.skippedNonImage} 个`);
  if (c.skippedTooLarge) parts.push(`跳过超限 ${c.skippedTooLarge} 个`);
  if (c.skippedUnsafe) parts.push(`跳过不安全路径 ${c.skippedUnsafe} 个`);
  if (c.failed) parts.push(`失败 ${c.failed} 个`);
  if (zipImportStatus.value === 'done') {
    const msg = parts.length ? `压缩包导入完成：${parts.join('，')}` : '压缩包导入完成，无新增图片';
    window.$message?.success(msg);
  } else {
    window.$message?.error(zipImportFailureReason.value || '导入失败');
  }
};

const applyZipJob = (data: any) => {
  // 轮询接口不回传 token，仅在提交/恢复响应带 token 时更新，避免清空导致进度卡消失
  if (data.token) zipImportToken.value = data.token;
  zipImportTotal.value = data.total || 0;
  zipImportProcessed.value = data.processed || 0;
  zipImportCounts.value = data.counts || {};
  zipImportFailureReason.value = data.failureReason || '';
  zipImportErrors.value = Array.isArray(data.errors) ? data.errors.slice(0, 50) : [];
  zipBackup.value = data.backup || null;
  zipImportStatus.value = data.status;
  if (data.status === 'done' || data.status === 'failed') {
    stopZipPolling();
    if (typeof window !== 'undefined') sessionStorage.removeItem('zipImportToken');
    showZipSummary();
  }
};

const pollZipJob = async () => {
  if (!zipImportToken.value) return;
  try {
    const { data } = await axios.get(`/api/upload/zip/${zipImportToken.value}`);
    applyZipJob(data);
  } catch {
    // 404/403 不中断轮询，等待终态或超时
  }
};

const startZipPolling = () => {
  stopZipPolling();
  pollZipJob();
  zipImportTimer = setInterval(() => { pollZipJob(); }, 1500);
};

const openZipPicker = () => {
  zipFileRef.value?.click();
};

const onZipChange = async (e: Event) => {
  const input = e.target as HTMLInputElement;
  const file = input.files && input.files[0];
  input.value = ''; // 允许重复选择同一文件
  if (!file) return;
  if (!/\.zip$/i.test(file.name)) {
    window.$message?.error('请选择 .zip 压缩包');
    return;
  }
  if (!ensureAlbumEmail()) return;
  const { config, token } = userStore;
  const formData = new FormData();
  formData.append('zip', file);
  if (uploadAlbumId.value) formData.append('albumId', uploadAlbumId.value);
  if (!userStore.token && uploadEmail.value) formData.append('email', uploadEmail.value);
  formData.append('isPublic', String(uploadIsPublic.value));
  const isTourist = config?.site?.anonymousUpload && !token ? '/api/tourist/upload/zip' : '/api/upload/zip';
  stopZipPolling();
  zipImportToken.value = null;
  zipImportTotal.value = 0;
  zipImportProcessed.value = 0;
  zipImportCounts.value = {};
  zipImportErrors.value = [];
  zipImportFailureReason.value = '';
  zipBackup.value = null;
  zipUploadPercent.value = 0;
  zipUploading.value = true;
  try {
    const { data, status } = await axios.post(isTourist, formData, {
      // 大压缩包（数百 MB）需要较长上传时间，避免前端先超时
      timeout: 1800000,
      allowConcurrent: true,
      onUploadProgress: (event: any) => {
        if (!event.total) return;
        zipUploadPercent.value = Math.min(99, Math.round((event.loaded / event.total) * 100));
      }
    } as AxiosRequestConfig);
    if (status === 202 || status === 201) {
      zipUploadPercent.value = 100;
      zipUploading.value = false;
      applyZipJob(data);
      if (typeof window !== 'undefined') sessionStorage.setItem('zipImportToken', data.token);
      startZipPolling();
      window.$message?.success('压缩包已上传，后台解压导入中…');
    } else {
      zipUploading.value = false;
    }
  } catch (error: any) {
    zipUploading.value = false;
    const payload = error.response?.data;
    const respStatus = error.response?.status;
    if (respStatus === 409 && payload?.duplicateActive) {
      // 已有进行中的任务，恢复轮询
      zipImportToken.value = payload.duplicateActive;
      if (typeof window !== 'undefined') sessionStorage.setItem('zipImportToken', payload.duplicateActive);
      startZipPolling();
      window.$message?.warning('已恢复进行中的导入任务');
    } else if (respStatus === 403) {
      window.$message?.error(payload?.error || '无权限');
    } else if (respStatus === 413) {
      window.$message?.error('压缩包超过服务器上传体积限制，请压缩后重试');
    } else {
      window.$message?.error(payload?.error || '提交失败');
    }
  }
};

// 恢复进行中的导入任务
const resumeZipJob = async () => {
  if (typeof window === 'undefined') return;
  const token = sessionStorage.getItem('zipImportToken');
  if (!token) return;
  try {
    const { data } = await axios.get(`/api/upload/zip/${token}`);
    applyZipJob(data);
    if (zipImportStatus.value === 'pending' || zipImportStatus.value === 'processing') {
      startZipPolling();
    }
  } catch {
    sessionStorage.removeItem('zipImportToken');
  }
};

// 复制单个链接
const copySingleLink = (event: Event, link: string) => {
  copyText(event, link);
};

// 单个文件上传
const uploadSingleFile = async (file: FileItem) => {
  const index = fileList.value.findIndex(f => f.uid === file.uid);
  if (index === -1) return;
  fileList.value[index].status = 'uploading';
  fileList.value[index].percent = 0;
  try {
    const result = await uploadImage(file.file, progress => {
      const idx = fileList.value.findIndex(f => f.uid === file.uid);
      if (idx > -1) {
        fileList.value[idx].percent = progress.percent;
      }
    });
    const idx = fileList.value.findIndex(f => f.uid === file.uid);
    if (idx > -1) {
      fileList.value[idx].status = 'success';
      fileList.value[idx].url = resolveImageUrl(userStore.config?.site?.url as string, result.url);
      fileList.value[idx].thumb = resolveImageUrl(userStore.config?.site?.url as string, result.thumb || '');
      if ((result as any).status === 'pending') {
        window.$message?.success('已提交审核，通过后才会在相册中展示');
      }
    }
  } catch (error: any) {
    const idx = fileList.value.findIndex(f => f.uid === file.uid);
    if (idx > -1) {
      fileList.value[idx].status = 'error';
      fileList.value[idx].error = error.message || '上传失败';
    }
  }
};

function onTagsChange(value: string[]) {
  uploadTags.value = value.length > 20 ? value.slice(0, 20) : value;
}
</script>

<template>
  <div class="home-container" @paste="handlePaste">
    <section class="hero">
      <div class="hero-kicker">MODERN IMAGE HOSTING</div>
      <h1 class="hero-title">把灵感，<span>安放在云端</span></h1>
      <p class="hero-desc">
        拖拽即传，原图直链，多端随时分享。图片与视频一并托管，自动去重、相册归档、一键复制。
      </p>
      <div class="hero-points">
        <span>极速上传</span>
        <span>智能去重</span>
        <span>私有相册</span>
        <span>多格式直链</span>
      </div>
    </section>
    <NCard class="upload-card">
      <p class="upload-hint">
        您单次最多可以上传{{ uploadCfg?.concurrentUploads }}个图片或视频文件, 最大文件大小：{{ uploadCfg?.maxSize }}MB
        <span v-if="activeStorageName" class="storage-source-badge">存储源：{{ activeStorageName }}</span>
        <NSelect
          v-if="isAdmin && storageSources.length > 1"
          :value="defaultSourceId"
          size="small"
          class="storage-switch"
          :loading="switchingSource"
          :options="storageSources.map(s => ({ label: `默认源：${s.name}`, value: s.id }))"
          title="切换存储源：自己即时生效（会解除本人的存储组绑定），其他组绑定用户不受影响"
          @update:value="handleDefaultSourceSwitch"
        />
      </p>
      <!-- 上传区域 -->
      <div
        v-if="canUpload"
        class="dropzone"
        @click="openFilePicker"
        @dragover.prevent
        @drop.prevent="onDrop"
      >
        <p class="dropzone-icon">
          <CloudUploadOutlined />
        </p>
        <p class="dropzone-text">点击、拖拽或粘贴图片或视频上传</p>
        <p class="dropzone-hint">支持格式：{{ mimeTypes }}</p>
        <input
          ref="fileInputRef"
          type="file"
          hidden
          multiple
          :accept="formats"
          @change="onInputChange"
        />
        <div class="zip-import-row">
          <input
            ref="zipFileRef"
            type="file"
            hidden
            accept=".zip"
            @click.stop
            @change="onZipChange"
          />
          <NButton @click.stop="openZipPicker">
            <CloudUploadOutlined /> 导入压缩包
          </NButton>
        </div>
      </div>
      <div v-else class="upload-guest-disabled">
        <p class="dropzone-text">游客上传已关闭，请登录后上传</p>
        <NButton type="primary" @click="loginPrompt">登录后上传</NButton>
      </div>
      <NCard v-if="zipImportVisible" class="zip-import-card" size="small">
        <div class="zip-import-head">
          <span>压缩包导入</span>
          <NSpace align="center" size="small">
            <NTag v-if="!zipUploading" :type="zipBackupType" size="small">{{ zipBackupText }}</NTag>
            <NTag :type="zipTagType">{{ zipImportStatusText }}</NTag>
          </NSpace>
        </div>
        <NProgress :percent="zipImportPercent" :status="zipProgressStatus" />
        <div class="zip-import-counts">
          <span v-if="zipImportCounts.imported">成功 {{ zipImportCounts.imported }}</span>
          <span v-if="zipImportCounts.md5Hits">秒传 {{ zipImportCounts.md5Hits }}</span>
          <span v-if="zipImportCounts.phashHits">去重 {{ zipImportCounts.phashHits }}</span>
          <span v-if="zipImportCounts.skippedNonImage">非图片 {{ zipImportCounts.skippedNonImage }}</span>
          <span v-if="zipImportCounts.skippedTooLarge">超限 {{ zipImportCounts.skippedTooLarge }}</span>
          <span v-if="zipImportCounts.skippedUnsafe">不安全 {{ zipImportCounts.skippedUnsafe }}</span>
          <span v-if="zipImportCounts.failed">失败 {{ zipImportCounts.failed }}</span>
        </div>
        <div v-if="zipImportStatus === 'failed'" class="zip-import-error">{{ zipImportFailureReason }}</div>
        <div v-if="zipImportErrors.length" class="zip-import-errors">
          <div v-for="(err, i) in zipImportErrors" :key="i">{{ err }}</div>
        </div>
      </NCard>
      <div v-if="canUpload" class="upload-visibility">
        <div class="visibility-toggle">
          <NSwitch
            v-model:value="uploadIsPublic"
            checked-children="公开"
            unchecked-children="私密"
          />
          <span class="visibility-label">{{ uploadIsPublic ? '上传后公开到图片广场，随时可在"我的"里切换' : '上传后仅自己可见' }}</span>
        </div>
        <NSelect
          v-if="userStore.token || userStore.config?.site?.anonymousUpload"
          v-model:value="uploadAlbumId"
          class="album-select"
          placeholder="存入相册（可选）"
          title="游客仅可选择开启游客上传的相册"
          clearable
          filterable
          remote
          :options="uploadAlbumOptions"
          @search="val => onAlbumSearch(val, 'upload')"
          @update:value="val => handleAlbumSelect(val, 'upload')"
        />
        <NInput
          v-if="!userStore.token && uploadAlbumId"
          v-model:value="uploadEmail"
          class="album-select"
          placeholder="游客上传请填写邮箱"
          title="用于审核通知，审核通过后可登录关联"
        />
        <NSelect
          v-model:value="uploadTags"
          class="tags-select"
          multiple
          tag
          :options="[]"
          placeholder="添加标签，回车确认"
          title="最多添加 20 个标签"
          clearable
          :max-tag-count="3"
          @update:value="onTagsChange"
        />
        <NButton v-if="userStore.token && parseEnabled" class="parse-open-btn" @click="openParse">
          <LinkOutlined class="mr-4px" /> 链接解析
        </NButton>
      </div>
      <!-- 文件列表 -->
      <div v-if="fileList.length > 0" class="file-list">
        <div class="file-list-header">
          <span>文件列表 ({{ fileList.length }})</span>
          <div class="file-list-actions">
            <NButton
              type="primary"
              :loading="uploading"
              :disabled="!fileList.some(f => f.status === 'waiting')"
              @click="startUpload"
            >
              批量上传
            </NButton>
            <NButton
              :disabled="!fileList.some(f => f.status === 'waiting' || f.status === 'uploading')"
              @click="clearList"
            >
              清空列表
            </NButton>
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
                  <NProgress type="line" :percentage="file.percent" :show-indicator="false" :height="6" />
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
              <NButton v-if="file.status === 'waiting'" quaternary type="primary" title="上传" @click="uploadSingleFile(file)">
                <UploadOutlined />
              </NButton>
              <NButton
                quaternary
                type="error"
                title="删除"
                :disabled="file.status === 'uploading'"
                @click="removeFile(file)"
              >
                <DeleteOutlined />
              </NButton>
            </div>
          </div>
        </div>
      </div>
      <div v-if="uploadedImages[activeTab as keyof UploadedLinks].length > 0" class="result-panel">
        <NButton class="copyAll" type="primary" @click="copyImages">一键复制</NButton>
        <NTabs v-model:value="activeTab">
          <NTabPane v-for="item in tabList" :key="item.key" :name="item.key" :tab="item.tab">
            <div class="link-items">
              <div v-for="(img, idx) in uploadedImages[activeTab as keyof UploadedLinks]" :key="idx" class="link-item">
                <div class="link-content" @click="copySingleLink($event, img)">
                  {{ img }}
                </div>
                <NButton text type="primary" class="link" @click="copySingleLink($event, img)">
                  <CopyOutlined />
                </NButton>
              </div>
            </div>
          </NTabPane>
        </NTabs>
      </div>
      <NModal
        v-model:show="parseVisible"
        preset="card"
        title="链接解析存入"
        :style="{ width: 'min(760px, 92vw)' }"
        @after-leave="resetParse"
      >
        <div class="parse-box">
          <NInput
            v-model:value="parseUrl"
            type="textarea"
            :rows="3"
            placeholder="粘贴分享文案或链接（自动提取链接），例如 https://xhslink.cn/xxxx"
          />
          <div class="parse-actions">
            <NButton type="primary" :loading="parseLoading" @click="doParse">解析</NButton>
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
                <img v-img-fade :src="parseResult.coverUrl" alt="封面" />
                <span class="parse-tag">封面</span>
              </div>
              <div
                v-for="(img, i) in parseResult.images"
                :key="i"
                class="parse-item"
                :class="{ selected: isSel('image', i) }"
                @click="toggleSel('image', i)"
              >
                <img v-img-fade :src="img" :alt="`图集${i + 1}`" />
              </div>
            </div>
            <div class="parse-target">
              <NSelect
                v-model:value="parseAlbumId"
                class="album-select"
                placeholder="存入相册（可选，输入名称直接新建）"
                clearable
                filterable
                remote
                :options="parseAlbumOptions"
                @search="val => onAlbumSearch(val, 'parse')"
                @update:value="val => handleAlbumSelect(val, 'parse')"
              />
              <NSwitch
                v-model:value="uploadIsPublic"
                class="parse-visibility"
                checked-children="公开"
                unchecked-children="私密"
              />
              <span class="visibility-label">{{ uploadIsPublic ? '存入后公开到图片广场' : '存入后仅自己可见' }}</span>
            </div>
            <div class="parse-actions">
              <NButton type="primary" :loading="storing" :disabled="parseSelected.length === 0" @click="doStore">
                存入所选（{{ parseSelected.length }}）
              </NButton>
              <span v-if="storeFailed.length" class="error-text parse-fail">
                失败 {{ storeFailed.length }} 项：{{ storeFailed.map(f => f.error).join('；') }}
              </span>
            </div>
          </template>
        </div>
      </NModal>
    </NCard>
  </div>
</template>

<style scoped>
.home-container {
  padding: 48px 24px 40px;
  max-width: 1120px;
  margin: 0 auto;
}

.hero {
  text-align: center;
  max-width: 760px;
  margin: 0 auto 34px;
}

.hero-kicker {
  display: inline-block;
  font-size: 11px;
  letter-spacing: 0.22em;
  font-weight: 600;
  padding: 5px 12px;
  border-radius: 999px;
  color: #2f6ae0;
  background: rgba(79, 140, 255, 0.1);
  border: 1px solid rgba(79, 140, 255, 0.16);
}

.hero-title {
  margin: 18px 0 14px;
  font-size: clamp(30px, 4.6vw, 46px);
  line-height: 1.16;
  font-weight: 800;
  letter-spacing: -0.02em;
}

.hero-title span {
  background: linear-gradient(120deg, #4f8cff 0%, #7c5cff 55%, #12b5a5 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.hero-desc {
  margin: 0 auto;
  max-width: 620px;
  font-size: 15px;
  line-height: 1.8;
  color: rgba(0, 0, 0, 0.55);
}

.hero-points {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 20px;
}

.hero-points span {
  font-size: 12px;
  padding: 6px 14px;
  border-radius: 999px;
  color: rgba(0, 0, 0, 0.6);
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(15, 23, 42, 0.06);
  backdrop-filter: blur(6px);
}

.upload-card {
  margin-bottom: 24px;
  border-radius: 22px;
  border: 1px solid rgba(15, 23, 42, 0.06);
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 30px 70px -40px rgba(15, 23, 42, 0.35);
  backdrop-filter: blur(14px);
}

:global(html.dark .hero-desc ){
  color: rgba(255, 255, 255, 0.62);
}

:global(html.dark .hero-points span ){
  color: rgba(255, 255, 255, 0.72);
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.08);
}

:global(html.dark .upload-card ){
  background: rgba(21, 28, 45, 0.78);
  border-color: rgba(255, 255, 255, 0.08);
  box-shadow: 0 30px 70px -40px rgba(0, 0, 0, 0.8);
}

/* 手机 <768：收紧内边距，避免内容贴边或横向溢出 */
@media (max-width: 767.98px) {
  .home-container {
    padding: 26px 12px 28px;
  }

  .hero {
    margin-bottom: 22px;
  }

  .hero-title {
    margin: 14px 0 10px;
  }

  .hero-desc {
    font-size: 13px;
    line-height: 1.7;
  }

  .hero-points {
    gap: 8px;
    margin-top: 14px;
  }

  .upload-card {
    border-radius: 18px;
  }

  .upload-visibility {
    gap: 10px;
  }

  .album-select,
  .tags-select,
  .parse-open-btn {
    flex: 1 1 100%;
    width: 100%;
    max-width: none;
    min-width: 0;
  }

  .parse-open-btn {
    margin: 0;
  }
}

.upload-hint {
  color: var(--stb-text-3);
  margin-bottom: 10px;
}

.storage-source-badge {
  margin-left: 12px;
  padding: 1px 8px;
  font-size: 12px;
  color: #0958d9;
  background: #e6f4ff;
  border-radius: 10px;
}

:global(html.dark .hero-kicker ){
  color: #9cc0ff;
  background: rgba(79, 140, 255, 0.16);
  border-color: rgba(79, 140, 255, 0.32);
}

:global(html.dark .storage-source-badge ){
  color: #91caff;
  background: rgba(22, 119, 255, 0.18);
}

.storage-switch {
  margin-left: 8px;
  min-width: 150px;
  font-size: 12px;
  vertical-align: middle;
}

.dropzone {
  border: 1.5px dashed rgba(79, 140, 255, 0.35);
  border-radius: 18px;
  padding: 44px 16px;
  text-align: center;
  cursor: pointer;
  background:
    radial-gradient(520px 220px at 50% 0%, rgba(79, 140, 255, 0.08), transparent 70%),
    rgba(79, 140, 255, 0.02);
  transition: border-color 0.25s, background-color 0.25s, transform 0.25s, box-shadow 0.25s;
}

.dropzone:hover {
  border-color: rgba(79, 140, 255, 0.7);
  background-color: rgba(79, 140, 255, 0.05);
  transform: translateY(-1px);
  box-shadow: 0 18px 40px -30px rgba(79, 140, 255, 0.6);
}

:global(html.dark .dropzone ){
  border-color: rgba(124, 160, 255, 0.35);
  background:
    radial-gradient(520px 220px at 50% 0%, rgba(79, 140, 255, 0.14), transparent 70%),
    rgba(79, 140, 255, 0.04);
}

.dropzone-icon {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  margin: 0 auto 14px;
  font-size: 28px;
  color: #fff;
  border-radius: 20px;
  background: linear-gradient(135deg, #4f8cff 0%, #7c5cff 100%);
  box-shadow: 0 16px 32px -16px rgba(79, 140, 255, 0.85);
  transition: transform 0.25s ease;
}

.dropzone:hover .dropzone-icon {
  transform: translateY(-2px) scale(1.03);
}

.dropzone-text {
  font-size: 16px;
  font-weight: 600;
  margin: 8px 0;
}

.dropzone-hint {
  color: var(--stb-text-3);
  margin-bottom: 0;
}

:global(html.dark .dropzone-hint ){
  color: rgba(255, 255, 255, 0.45);
}

.upload-visibility {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid rgba(15, 23, 42, 0.06);
}

.visibility-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 100%;
  min-width: 0;
}

.upload-guest-disabled {
  padding: 32px 0;
  text-align: center;
}

.visibility-label {
  color: rgba(0, 0, 0, 0.65);
  font-size: 13px;
  line-height: 1.5;
}

.album-select {
  flex: 1 1 220px;
  width: auto;
  min-width: 180px;
  max-width: 320px;
}

.tags-select {
  flex: 1 1 220px;
  width: auto;
  min-width: 180px;
  max-width: 320px;
}

.parse-open-btn {
  flex: none;
}

:global(html.dark .upload-visibility ){
  border-top-color: rgba(255, 255, 255, 0.08);
}

:global(html.dark .visibility-label ){
  color: rgba(255, 255, 255, 0.65);
}

.file-list {
  margin-top: 16px;
  margin-bottom: 16px;
  border: 1px solid var(--stb-border-soft);
  border-radius: 4px;
}

.file-list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  background: var(--stb-surface-soft);
  border-bottom: 1px solid var(--stb-border-soft);
}

.file-list-actions {
  display: flex;
  gap: 10px;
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
  background-color: var(--stb-surface-soft);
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
  color: var(--stb-text-3);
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
  display: flex;
  gap: 4px;
}

.result-panel {
  margin-top: 10px;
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
  background: var(--stb-surface);
  border: 1px solid var(--stb-border);
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.link-content:hover {
  border-color: #40a9ff;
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
  color: var(--stb-text-2);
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
  background: var(--stb-surface-soft);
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

.parse-visibility {
  margin-left: 12px;
}

.parse-fail {
  font-size: 12px;
}

.zip-import-row {
  display: flex;
  justify-content: center;
  margin-top: 12px;
}

.zip-import-card {
  margin-top: 16px;
}

.zip-import-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.zip-import-counts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
  font-size: 13px;
  color: var(--stb-text-2);
}

.zip-import-error,
.zip-import-errors {
  margin-top: 8px;
  font-size: 13px;
  color: #ff4d4f;
}
</style>
