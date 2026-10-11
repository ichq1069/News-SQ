import { defineStore } from 'pinia';
import { ref } from 'vue';
import axios from '@/stores/axios';

export const useReviewStore = defineStore('review', () => {
  const touristPending = ref(0);
  const accessPending = ref(0);
  const pendingTotal = ref(0);
  const unread = ref(0);

  let timer: ReturnType<typeof setInterval> | null = null;

  async function fetchSummary() {
    try {
      const { data } = await axios.get('/api/admin/review-summary');
      touristPending.value = data.touristPending || 0;
      accessPending.value = data.accessPending || 0;
      pendingTotal.value = data.pendingTotal || 0;
      unread.value = data.unread || 0;
    } catch {
      // 未登录/网络异常时静默，轮询不打断页面
    }
  }

  function handleVisibility() {
    if (document.visibilityState === 'visible') {
      fetchSummary();
    }
  }

  function handleFocus() {
    fetchSummary();
  }

  function startPolling() {
    stopPolling();
    fetchSummary();
    timer = setInterval(fetchSummary, 30000);
    document.addEventListener('visibilitychange', handleVisibility);
    window.addEventListener('focus', handleFocus);
  }

  function stopPolling() {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
    document.removeEventListener('visibilitychange', handleVisibility);
    window.removeEventListener('focus', handleFocus);
  }

  return {
    touristPending,
    accessPending,
    pendingTotal,
    unread,
    fetchSummary,
    startPolling,
    stopPolling
  };
});
