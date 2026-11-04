<template>
  <div class="user-page">
    <NCard class="user-info-card">
      <NSpin :show="loadingUser">
        <div v-if="user" class="user-profile">
          <NAvatar :src="avatarUrl" :size="80" />
          <div class="user-details">
            <h2>{{ user.username }}</h2>
            <p>注册时间: {{ formatDate(user.createdAt) }}</p>
          </div>
        </div>
        <NEmpty v-else description="用户不存在" />
      </NSpin>
    </NCard>
    <NCard v-if="user" class="public-albums-card">
      <h3>{{ user.username === userStore.user?.username ? '我' : user.username }}的公开相册</h3>
      <NSpin :show="loadingAlbums">
        <NEmpty v-if="albums.length === 0 && !loadingAlbums" description="暂无公开相册" />
        <div v-else class="album-grid">
          <div v-for="album in albums" :key="album._id" class="album-item">
            <NCard hoverable @click="router.push(`/user/${userId}/album/${album._id}`)">
              <template #cover>
                <img
                  v-if="album.coverImage || album.coverFallback"
                  v-img-fade
                  class="album-cover-img"
                  :src="resolveImageUrl(userStore.config?.site?.url, (album.coverImage || album.coverFallback)?.thumb)"
                  :alt="album.name"
                />
                <div v-else class="none-cover">无封面</div>
              </template>
              <div class="album-meta-title">{{ album.name }}</div>
            </NCard>
          </div>
        </div>
      </NSpin>
      <div v-if="totalAlbums > pageSizeAlbums" class="pagination">
        <NPagination
          v-model:page="currentAlbums"
          :item-count="totalAlbums"
          :page-size="pageSizeAlbums"
          @update:page="handleAlbumsPageChange"
        />
      </div>
    </NCard>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import qs from 'qs';
import { useUserStore } from '@/stores/user';
import axios from '@/stores/axios';
import { formatDate, resolveImageUrl } from '@/stores/formatDate';

interface PublicUser {
  _id: string;
  username: string;
  avatar?: string;
  createdAt?: string;
}

interface PublicAlbum {
  _id: string;
  name: string;
  coverImage?: { thumb?: string } | null;
  coverFallback?: { thumb?: string } | null;
}

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();

const userId = String(route.params.userId);
const user = ref<PublicUser | null>(null);
const albums = ref<PublicAlbum[]>([]);
const loadingUser = ref(false);
const loadingAlbums = ref(false);

const currentAlbums = ref(1);
const pageSizeAlbums = 10;
const totalAlbums = ref(0);

const avatarUrl = computed(() => resolveImageUrl(userStore.config?.site?.url, user.value?.avatar));

const fetchUserInfo = async () => {
  loadingUser.value = true;
  user.value = null;
  try {
    const { data } = await axios.post(`/api/public/users/${userId}`, {});
    user.value = data;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取用户信息失败');
  } finally {
    loadingUser.value = false;
  }
};

const fetchPublicAlbums = async () => {
  loadingAlbums.value = true;
  albums.value = [];
  totalAlbums.value = 0;
  try {
    const { data } = await axios.post(`/api/public/users/${userId}/albums`, qs.stringify({
      page: currentAlbums.value,
      limit: pageSizeAlbums
    }));
    albums.value = data.albums || [];
    totalAlbums.value = data.total || 0;
  } catch (error: any) {
    window.$message?.error(error.response?.data?.error || '获取公开相册列表失败');
  } finally {
    loadingAlbums.value = false;
  }
};

const handleAlbumsPageChange = (page: number) => {
  currentAlbums.value = page;
  fetchPublicAlbums();
};

onMounted(() => {
  currentAlbums.value = 1;
  fetchUserInfo();
  fetchPublicAlbums();
});
</script>

<style scoped>
.user-page {
  padding: 20px;
  max-width: 800px;
  margin: 0 auto;
}

.user-info-card {
  margin-bottom: 20px;
}

.user-profile {
  display: flex;
  align-items: center;
  gap: 20px;
}

.user-details h2 {
  margin: 0 0 5px 0;
  font-size: 1.5em;
}

.user-details p {
  margin: 0;
  color: var(--text-color-3, rgba(0, 0, 0, 0.65));
}

.public-albums-card h3 {
  margin-top: 0;
  margin-bottom: 15px;
}

.album-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 15px;
}

.album-item :deep(.n-card__cover) {
  height: 120px;
  overflow: hidden;
}

.album-cover-img {
  width: 100%;
  height: 120px;
  object-fit: cover;
  display: block;
}

.none-cover {
  background-color: var(--action-color, #f0f0f0);
  text-align: center;
  line-height: 120px;
  color: var(--text-color-3, rgba(0, 0, 0, 0.45));
}

.album-meta-title {
  font-size: 1em;
  margin-bottom: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pagination {
  margin-top: 20px;
  text-align: center;
}

@media (max-width: 767.98px) {
  .user-page {
    padding: 14px 12px;
  }

  .user-profile {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .album-grid {
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 10px;
  }

  .album-cover-img,
  .none-cover {
    height: 100px;
  }

  .none-cover {
    line-height: 100px;
  }
}
</style>
