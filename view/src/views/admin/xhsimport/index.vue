<template>
  <div class="xhs-import">
    <NCard title="小红书导入" size="small">
      <template #header-extra>
        <NTag v-if="!config?.configured" type="error" size="small">XHS 服务未配置</NTag>
        <NTag v-else type="success" size="small">XHS 服务已连接</NTag>
      </template>

      <template v-if="config?.configured">
        <NSpace align="center" class="resolve-bar">
          <NInput
            v-model:value="inputUrl"
            placeholder="粘贴小红书笔记链接或用户主页链接"
            class="url-input"
            clearable
            @keyup.enter="handleResolve"
          />
          <NButton type="primary" :loading="resolving" :disabled="!inputUrl.trim()" @click="handleResolve">
            解析
          </NButton>
          <NCheckbox v-if="detectedKind === 'user'" v-model:checked="incremental">
            增量导入（跳过已导入笔记）
          </NCheckbox>
        </NSpace>
        <NP v-if="detectedKind" class="kind-hint">
          识别为：{{ detectedKind === 'user' ? '用户主页' : '笔记' }}
        </NP>

        <NDivider v-if="notes.length" />

        <template v-if="notes.length">
          <NSpace align="center" class="notes-meta">
            <NText depth="3">已加载 {{ notes.length }} 篇笔记，共 {{ totalImageCount }} 张图片</NText>
            <NButton v-if="hasMore" size="small" :loading="loadingMore" @click="loadNextPage">
              加载下一页
            </NButton>
            <NButton size="small" quaternary @click="selectAll">全选</NButton>
            <NButton size="small" quaternary @click="selectNone">清除选择</NButton>
          </NSpace>

          <div class="notes-grid">
            <div v-for="note in notes" :key="note.note_id" class="note-card card-hover">
              <div class="note-header">
                <NCheckbox
                  :checked="isNoteChecked(note)"
                  @update:checked="(v: boolean) => setNoteChecked(note, v)"
                >
                  <NText :title="note.title" class="note-title">{{ note.title || '(无标题)' }}</NText>
                </NCheckbox>
                <NText depth="3" class="note-author">{{ note.author_name }}</NText>
              </div>
              <div class="img-grid">
                <div
                  v-for="(img, imgIdx) in note.image_urls"
                  :key="img"
                  class="img-cell card-hover"
                  :class="{ checked: isImageChecked(img) }"
                  @click="toggleImage(img)"
                >
                  <img :src="img" :alt="`${note.title}_${imgIdx}`" loading="lazy" referrerpolicy="no-referrer" />
                  <NCheckbox
                    :checked="isImageChecked(img)"
                    class="img-check"
                    @click.stop
                    @update:checked="(v: boolean) => setImageChecked(img, v)"
                  />
                </div>
              </div>
            </div>
          </div>

          <NDivider />

          <div class="commit-bar">
            <NSpace align="center">
              <NSelect
                v-model:value="albumMode"
                :options="albumModeOptions"
                class="album-mode-select"
                size="small"
              />
              <NSelect
                v-if="albumMode === 'existing'"
                v-model:value="albumId"
                :options="albumOptions"
                placeholder="选择相册"
                filterable
                clearable
                class="album-select"
                size="small"
              />
              <NInput
                v-else
                v-model:value="albumName"
                placeholder="新相册名称（留空用博主名）"
                class="album-name-input"
                size="small"
                clearable
              />
              <NSelect
                v-model:value="storageMode"
                :options="storageModeOptions"
                class="storage-select"
                size="small"
              />
              <NSelect
                v-if="storageMode === 'backup'"
                v-model:value="backupSourceId"
                :options="backupSourceOptions"
                placeholder="选择备用存储源"
                class="backup-select"
                size="small"
              />
            </NSpace>
            <NSpace class="commit-actions">
              <NButton type="primary" :loading="importing" :disabled="checkedImages.size === 0" @click="commitImport('select')">
                导入所选（{{ checkedImages.size }}）
              </NButton>
              <NButton type="warning" :loading="importing" :disabled="totalImageCount === 0" @click="commitImport('all')">
                全部导入（{{ totalImageCount }}）
              </NButton>
            </NSpace>
          </div>
        </template>

        <NEmpty v-else-if="triedResolve && !resolving" description="未解析到内容，请检查链接" class="empty-tip" />
      </template>

      <NEmpty v-else description="请在服务端配置 XHS_API_BASE 与服务账号后使用" />
    </NCard>

    <NModal v-model:show="resultVisible" preset="card" title="导入结果" class="w-420px">
      <NSpace vertical>
        <NText>相册：{{ result?.albumName }}</NText>
        <NText type="success">成功：{{ result?.created ?? 0 }}</NText>
        <NText depth="3">跳过（已存在/重复）：{{ result?.skipped ?? 0 }}</NText>
        <NText :type="(result?.failed ?? 0) > 0 ? 'warning' : 'depth-3'">失败：{{ result?.failed ?? 0 }}</NText>
        <NText v-if="result?.failures?.length" depth="3" class="fail-list">
          <div v-for="(f, i) in result.failures.slice(0, 5)" :key="i">{{ f.error }}</div>
        </NText>
      </NSpace>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="resultVisible = false">关闭</NButton>
          <NButton v-if="result?.albumId" type="primary" tag="a" :href="`/my/albums/${result.albumId}/manage`" target="_blank">
            打开相册
          </NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  NButton, NCard, NCheckbox, NDivider, NEmpty, NInput, NModal, NP, NSelect, NSpace, NSpin, NTag, NText, useMessage
} from 'naive-ui';
import axios from '@/stores/axios';
import qs from 'qs';

interface XhsNote {
  note_id: string;
  note_url: string;
  title: string;
  content: string;
  author_name: string;
  author_id: string;
  tags: string[];
  image_urls: string[];
}

interface ResolveResp {
  kind: 'note' | 'user';
  notes: XhsNote[];
  next_cursor: string;
  has_more: boolean;
  incremental_filtered?: boolean;
}

interface CommitResp {
  albumId: string;
  albumName: string;
  created: number;
  skipped: number;
  failed: number;
  failures?: { url: string; error: string }[];
}

interface AlbumRow {
  _id: string;
  name: string;
}

interface StorageSourceOpt {
  id: string;
  name: string;
  type: string;
}

const message = useMessage();

const config = ref<{ configured: boolean; storageSources: StorageSourceOpt[] } | null>(null);
const inputUrl = ref('');
const incremental = ref(false);
const resolving = ref(false);
const loadingMore = ref(false);
const triedResolve = ref(false);
const notes = ref<XhsNote[]>([]);
const nextCursor = ref('');
const hasMore = ref(false);
const currentKind = ref<'note' | 'user'>('note');
const currentUrl = ref('');

const checkedImages = ref(new Set<string>());
const albumMode = ref<'auto' | 'existing' | 'new'>('auto');
const albumId = ref<string | null>(null);
const albumName = ref('');
const storageMode = ref<'link' | 'backup'>('link');
const backupSourceId = ref<string | null>(null);
const albums = ref<AlbumRow[]>([]);
const importing = ref(false);
const resultVisible = ref(false);
const result = ref<CommitResp | null>(null);

const detectedKind = computed<'note' | 'user' | ''>(() => {
  const u = inputUrl.value.trim();
  if (!u) return '';
  if (u.includes('/user/profile/') || u.includes('/user/')) return 'user';
  if (u.includes('/explore/') || u.includes('/discovery/item/')) return 'note';
  return '';
});

const totalImageCount = computed(() => notes.value.reduce((sum, n) => sum + n.image_urls.length, 0));

const albumModeOptions = [
  { label: '自动（博主名相册）', value: 'auto' },
  { label: '选择已有相册', value: 'existing' },
  { label: '新建相册', value: 'new' }
];

const storageModeOptions = [
  { label: '直链导入（推荐）', value: 'link' },
  { label: '备用存储下载', value: 'backup' }
];

const albumOptions = computed(() => albums.value.map(a => ({ label: a.name, value: a._id })));

const backupSourceOptions = computed(() =>
  (config.value?.storageSources || []).map(s => ({ label: `${s.name} (${s.type})`, value: s.id }))
);

const isImageChecked = (img: string) => checkedImages.value.has(img);

const isNoteChecked = (note: XhsNote) =>
  note.image_urls.length > 0 && note.image_urls.every(u => checkedImages.value.has(u));

const setImageChecked = (img: string, checked: boolean) => {
  const next = new Set(checkedImages.value);
  if (checked) next.add(img);
  else next.delete(img);
  checkedImages.value = next;
};

const toggleImage = (img: string) => setImageChecked(img, !checkedImages.value.has(img));

const setNoteChecked = (note: XhsNote, checked: boolean) => {
  const next = new Set(checkedImages.value);
  for (const u of note.image_urls) {
    if (checked) next.add(u);
    else next.delete(u);
  }
  checkedImages.value = next;
};

const selectAll = () => {
  const next = new Set<string>();
  for (const n of notes.value) for (const u of n.image_urls) next.add(u);
  checkedImages.value = next;
};

const selectNone = () => {
  checkedImages.value = new Set();
};

const fetchConfig = async () => {
  try {
    const { data } = await axios.get('/api/parse/xhs-import/config');
    config.value = data;
    if (data.configured) fetchAlbums();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载配置失败');
  }
};

const fetchAlbums = async () => {
  try {
    const { data } = await axios.post('/api/auth/albums/my', qs.stringify({}));
    albums.value = data.albums || [];
  } catch {
    /* 相册加载失败不阻断 */
  }
};

const applyResolveResp = (data: ResolveResp, append: boolean) => {
  currentKind.value = data.kind;
  currentUrl.value = inputUrl.value.trim();
  notes.value = append ? [...notes.value, ...data.notes] : data.notes;
  nextCursor.value = data.next_cursor || '';
  hasMore.value = Boolean(data.has_more);
  if (!append) checkedImages.value = new Set();
  if (data.incremental_filtered && append === false && !data.notes.length) {
    message.info('没有新增笔记');
  } else if (data.incremental_filtered) {
    message.info('已过滤已导入笔记');
  }
};

const handleResolve = async () => {
  const url = inputUrl.value.trim();
  if (!url) return;
  resolving.value = true;
  triedResolve.value = true;
  try {
    const kind = detectedKind.value || 'note';
    const { data } = await axios.post('/api/parse/xhs-import/resolve', {
      kind,
      url,
      incremental: kind === 'user' ? incremental.value : false
    });
    applyResolveResp(data, false);
    if (!data.notes.length && kind === 'user') {
      message.info('该页没有可导入笔记');
    }
  } catch (error: any) {
    notes.value = [];
    message.error(error?.response?.data?.error || '解析失败');
  } finally {
    resolving.value = false;
  }
};

const loadNextPage = async () => {
  if (!nextCursor.value || currentKind.value !== 'user') return;
  loadingMore.value = true;
  try {
    const { data } = await axios.post('/api/parse/xhs-import/resolve', {
      kind: 'user',
      url: currentUrl.value || inputUrl.value.trim(),
      cursor: nextCursor.value,
      incremental: false
    });
    applyResolveResp(data, true);
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加载下一页失败');
  } finally {
    loadingMore.value = false;
  }
};

const commitImport = async (mode: 'select' | 'all') => {
  let payloadNotes: XhsNote[];
  if (mode === 'all') {
    payloadNotes = notes.value;
  } else {
    const byNote = new Map<string, XhsNote>();
    for (const n of notes.value) {
      const picked = n.image_urls.filter(u => checkedImages.value.has(u));
      if (picked.length) byNote.set(n.note_id, { ...n, image_urls: picked });
    }
    payloadNotes = [...byNote.values()];
  }
  if (!payloadNotes.length) {
    message.warning(mode === 'select' ? '请至少选择一张图片' : '没有可导入的图片');
    return;
  }
  if (storageMode.value === 'backup' && !backupSourceId.value) {
    message.warning('请选择备用存储源');
    return;
  }
  if (albumMode.value === 'existing' && !albumId.value) {
    message.warning('请选择目标相册');
    return;
  }
  importing.value = true;
  try {
    const body: Record<string, unknown> = {
      kind: currentKind.value,
      url: currentUrl.value || inputUrl.value.trim(),
      notes: payloadNotes,
      mode,
      storageMode: storageMode.value
    };
    if (albumMode.value === 'existing' && albumId.value) body.albumId = albumId.value;
    if (albumMode.value === 'new' && albumName.value.trim()) body.albumName = albumName.value.trim();
    if (storageMode.value === 'backup' && backupSourceId.value) {
      body.backupSourceId = backupSourceId.value;
    }
    const { data } = await axios.post('/api/parse/xhs-import/commit', body);
    result.value = data;
    resultVisible.value = true;
    if (data.created > 0) fetchAlbums();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '导入失败');
  } finally {
    importing.value = false;
  }
};

onMounted(() => {
  fetchConfig();
});
</script>

<style scoped>
.xhs-import {
  padding: 16px;
}

.resolve-bar {
  width: 100%;
}

.url-input {
  min-width: 360px;
  flex: 1;
}

.kind-hint {
  margin: 8px 0 0;
  font-size: 12px;
}

.notes-meta {
  width: 100%;
  margin-bottom: 8px;
}

.notes-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
  max-height: 520px;
  overflow-y: auto;
}

.note-card {
  border: 1px solid var(--n-border-color, #eee);
  border-radius: 8px;
  padding: 10px;
}

.note-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.note-title {
  display: inline-block;
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}

.note-author {
  font-size: 12px;
  flex-shrink: 0;
}

.img-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.img-cell {
  position: relative;
  aspect-ratio: 1;
  border-radius: 4px;
  overflow: hidden;
  cursor: pointer;
  border: 2px solid transparent;
}

.img-cell.checked {
  border-color: #18a058;
}

.img-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.img-check {
  position: absolute;
  top: 4px;
  right: 4px;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 2px;
}

.commit-bar {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.album-mode-select {
  width: 180px;
}

.album-select,
.album-name-input {
  width: 220px;
}

.storage-select {
  width: 160px;
}

.backup-select {
  width: 200px;
}

.commit-actions {
  justify-content: flex-end;
}

.empty-tip {
  margin-top: 32px;
}

.fail-list {
  font-size: 12px;
  max-height: 120px;
  overflow-y: auto;
}
</style>
