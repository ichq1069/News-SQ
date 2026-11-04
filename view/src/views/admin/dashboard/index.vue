<template>
  <NSpin :show="loading">
    <div class="dashboard">
      <AdminPageHeader
        eyebrow="OVERVIEW"
        title="仪表盘"
        description="站点运行状态、存储用量与近期数据概览"
      />
      <div class="stats-row">
        <NCard v-for="(item, index) in stats" :key="index" class="stats-item" size="small" :bordered="false">
          <template #header>{{ item.name }}</template>
          <h2 class="stats-value">{{ item.value }}</h2>
        </NCard>
      </div>
      <NCard title="系统信息" class="system-card" :bordered="false">
        <NDataTable size="small" :columns="systemColumns" :data="system" :bordered="false" :single-line="false" />
      </NCard>
    </div>
  </NSpin>
</template>

<script setup lang="tsx">
import { h, onMounted, ref } from 'vue';
import type { DataTableColumns } from 'naive-ui';
import axios from '@/stores/axios';
import AdminPageHeader from '@/components/common/admin-page-header.vue';

interface StatItem {
  name: string;
  value: string | number;
}

interface SystemRow {
  name: string;
  value: string | number;
}

const stats = ref<StatItem[]>([]);
const system = ref<SystemRow[]>([]);
const loading = ref(true);

const systemColumns: DataTableColumns<SystemRow> = [
  { key: 'name', title: '名称', render: row => h('span', row.name) },
  { key: 'value', title: '值', render: row => h('span', String(row.value)) }
];

const fetchStats = async () => {
  try {
    const { data } = await axios.post('/api/admin/stats');
    stats.value = data?.stats || [];
    system.value = data?.system || [];
  } catch (error) {
    console.error('获取统计信息失败:', error);
  } finally {
    loading.value = false;
  }
};

onMounted(fetchStats);
</script>

<style scoped>
.dashboard {
  padding: 24px;
}

.stats-row {
  display: flex;
  flex-wrap: wrap;
  margin-bottom: 10px;
  justify-content: center;
}

.stats-item {
  width: calc(24% - 16px);
  margin: 8px;
  text-align: center;
}

.stats-value {
  font-size: 24px;
  font-weight: 600;
}

.system-card {
  width: 100%;
}

/* 平板 768-1199：统计卡三列 */
@media screen and (min-width: 768px) and (max-width: 1199.98px) {
  .dashboard {
    padding: 16px;
  }

  .stats-item {
    width: calc(33.333% - 16px);
  }
}

/* 手机 <768：统计卡两列 */
@media screen and (max-width: 767.98px) {
  .dashboard {
    padding: 12px 10px;
  }

  .stats-item {
    width: calc(50% - 16px);
  }
}
</style>
