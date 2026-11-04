<script setup lang="ts">
defineOptions({ name: 'AdminPageHeader' });

interface Props {
  /** Short uppercase label above the title */
  eyebrow?: string;
  title: string;
  description?: string;
}

defineProps<Props>();
</script>

<template>
  <header class="admin-page-header">
    <div class="admin-page-header-text">
      <span v-if="eyebrow" class="admin-page-header-eyebrow">{{ eyebrow }}</span>
      <h1 class="admin-page-header-title">{{ title }}</h1>
      <p v-if="description" class="admin-page-header-desc">{{ description }}</p>
    </div>
    <div v-if="$slots.action" class="admin-page-header-action">
      <slot name="action" />
    </div>
  </header>
</template>

<style scoped>
.admin-page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}

.admin-page-header-text {
  min-width: 0;
}

.admin-page-header-eyebrow {
  display: block;
  font-size: 12px;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: rgb(var(--base-text-color) / 0.6);
}

.admin-page-header-title {
  margin: 4px 0;
  font-size: 22px;
  font-weight: 600;
  line-height: 1.3;
}

.admin-page-header-desc {
  margin: 0;
  font-size: 13px;
  color: rgb(var(--base-text-color) / 0.6);
}

.admin-page-header-action {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 8px;
}

@media (max-width: 767.98px) {
  .admin-page-header {
    flex-direction: column;
  }
}
</style>
