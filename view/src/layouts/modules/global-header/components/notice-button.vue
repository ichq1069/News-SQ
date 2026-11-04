<script setup lang="ts">
import { ref, watch } from 'vue';
import { NBadge, NButton, NEmpty, NPagination, NSpin } from 'naive-ui';
import axios from '@/stores/axios';
import { formatDate } from '@/stores/formatDate';
import { useReviewStore } from '@/store/modules/review';
import { useUserStore } from '@/stores/user';
import { useRouterPush } from '@/hooks/common/router';

defineOptions({
  name: 'NoticeButton'
});

interface NoticeItem {
  _id: string;
  type: string;
  title: string;
  body: string;
  link?: { path?: string; query?: Record<string, string> };
  readBy?: string[];
  createdAt?: string;
}

const reviewStore = useReviewStore();
const userStore = useUserStore();
const { routerPush } = useRouterPush();

const open = ref(false);
const loading = ref(false);
const items = ref<NoticeItem[]>([]);
const total = ref(0);
const page = ref(1);
const limit = 10;

const isUnread = (item: NoticeItem) => {
  const myId = userStore.user?._id || '';
  return Boolean(myId) && !(item.readBy || []).includes(myId);
};

async function loadList() {
  loading.value = true;
  try {
    const { data } = await axios.get('/api/admin/notifications', {
      params: { page: page.value, limit }
    });
    items.value = data.items || [];
    total.value = data.total || 0;
    reviewStore.unread = data.unread || 0;
  } catch {
    // 列表加载失败保持上次内容，角标仍由轮询维护
  } finally {
    loading.value = false;
  }
}

function onShowChange(show: boolean) {
  if (show) {
    page.value = 1;
    loadList();
  }
}

async function markRead(item: NoticeItem) {
  if (!isUnread(item)) return;
  try {
    const { data } = await axios.patch(`/api/admin/notifications/${item._id}/read`);
    reviewStore.unread = data.unread || 0;
    item.readBy = [...(item.readBy || []), userStore.user?._id || ''];
  } catch {
    // 标记失败不阻塞跳转
  }
}

async function readAll() {
  try {
    const { data } = await axios.post('/api/admin/notifications/read-all');
    reviewStore.unread = data.unread || 0;
    items.value.forEach(item => {
      item.readBy = [...(item.readBy || []), userStore.user?._id || ''];
    });
  } catch {
    // ignore
  }
}

async function openItem(item: NoticeItem) {
  await markRead(item);
  open.value = false;
  const path = item.link?.path;
  if (path) {
    routerPush({ path, query: item.link?.query || {} });
  }
}

function onPageChange(next: number) {
  page.value = next;
  loadList();
}

watch(
  () => reviewStore.unread,
  () => {
    if (open.value) loadList();
  }
);
</script>

<template>
  <NPopover trigger="click" placement="bottom-end" :width="360" @update:show="onShowChange">
    <template #trigger>
      <NBadge :value="reviewStore.unread" :max="99" :show="reviewStore.unread > 0">
        <NButton quaternary circle aria-label="通知">
          <template #icon>
            <SvgIcon icon="mdi:bell-outline" />
          </template>
        </NButton>
      </NBadge>
    </template>

    <div class="notice-panel">
      <div class="notice-head">
        <span class="notice-title">通知</span>
        <NButton size="tiny" quaternary :disabled="!reviewStore.unread" @click="readAll">全部已读</NButton>
      </div>

      <NSpin :show="loading">
        <div v-if="items.length" class="notice-list">
          <div
            v-for="item in items"
            :key="item._id"
            class="notice-item"
            :class="{ unread: isUnread(item) }"
            @click="openItem(item)"
          >
            <div class="notice-item-title">{{ item.title }}</div>
            <div class="notice-item-body">{{ item.body }}</div>
            <div class="notice-item-time">{{ item.createdAt ? formatDate(item.createdAt) : '' }}</div>
          </div>
        </div>
        <NEmpty v-else description="暂无通知" size="small" style="margin: 24px 0" />
      </NSpin>

      <div v-if="total > limit" class="notice-foot">
        <NPagination
          size="small"
          :page="page"
          :page-count="Math.ceil(total / limit)"
          @update:page="onPageChange"
        />
      </div>
    </div>
  </NPopover>
</template>

<style scoped>
.notice-panel {
  display: flex;
  flex-direction: column;
  max-height: 420px;
}

.notice-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.notice-title {
  font-weight: 600;
}

.notice-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
}

.notice-item {
  padding: 8px 10px;
  border: 1px solid rgba(128, 128, 128, 0.25);
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.2s;
}

.notice-item:hover {
  background-color: rgba(128, 128, 128, 0.08);
}

.notice-item.unread {
  border-left: 3px solid #1890ff;
}

.notice-item-title {
  font-size: 13px;
  font-weight: 600;
}

.notice-item-body {
  margin-top: 2px;
  font-size: 12px;
  color: var(--stb-text-3);
}

.notice-item-time {
  margin-top: 4px;
  font-size: 11px;
  color: #aab1bf;
}

.notice-foot {
  display: flex;
  justify-content: center;
  margin-top: 10px;
}
</style>
