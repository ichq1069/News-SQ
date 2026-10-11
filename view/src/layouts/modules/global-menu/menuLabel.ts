import { h } from 'vue';
import type { MenuOption } from 'naive-ui';
import { NBadge } from 'naive-ui';
import { useReviewStore } from '@/store/modules/review';

/**
 * Shared menu label renderer.
 * Wraps the "相册管理" item label with a pending-review badge.
 * The badge reads from the reactive review store, so polling updates re-render menus.
 */
export function renderMenuLabel(option: MenuOption) {
  const { label } = option;
  const plain = typeof label === 'function' ? label() : label;

  if (option.key === 'admin_albums') {
    try {
      const reviewStore = useReviewStore();
      if (reviewStore.pendingTotal > 0) {
        return h(
          'span',
          { style: 'display:inline-flex;align-items:center;gap:6px;' },
          [
            plain,
            h(NBadge, { value: reviewStore.pendingTotal, max: 99, show: true })
          ]
        );
      }
    } catch {
      // pinia 未初始化时回退普通 label
    }
  }

  return plain;
}
