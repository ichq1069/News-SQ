<script setup lang="ts">
import 'ant-design-vue/dist/reset.css';
import GlobalContent from '../modules/global-content/index.vue';

defineOptions({
  name: 'BlankLayout'
});
</script>

<template>
  <GlobalContent :show-padding="false" />
</template>

<style scoped></style>
