import { h } from 'vue';
import type { MenuOption } from 'naive-ui';
import { NBadge } from 'naive-ui';
import { useReviewStore } from '@/store/modules/review';
import { ADMIN_MENU_GROUPS } from '@/store/modules/route/shared';

/**
 * 审核角标统一入口：待审数 > 0 时挂在「相册管理」叶子及其所属分组头上。
 * 混合布局的一级 rail（first-level-menu.vue）与各级 NMenu 的 render-label 共用本函数，
 * 保证任意菜单层级下角标表现一致。
 */
export function getMenuBadge(key?: string | null): number | null {
  if (!key) return null;
  try {
    const reviewStore = useReviewStore();
    if (reviewStore.pendingTotal <= 0) return null;
    if (key === 'admin_albums') return reviewStore.pendingTotal;
    const group = ADMIN_MENU_GROUPS.find(item => item.key === key);
    const members: readonly string[] | undefined = group?.members;
    if (members?.includes('admin_albums')) return reviewStore.pendingTotal;
    return null;
  } catch {
    // pinia 未初始化时回退无角标
    return null;
  }
}

/**
 * Shared menu label renderer.
 * Wraps labels with the pending-review badge where applicable.
 * The badge reads from the reactive review store, so polling updates re-render menus.
 */
export function renderMenuLabel(option: MenuOption) {
  const { label } = option;
  const plain = typeof label === 'function' ? label() : label;
  const badge = getMenuBadge(String(option.key ?? ''));

  if (badge) {
    return h(
      'span',
      { style: 'display:inline-flex;align-items:center;gap:6px;' },
      [plain, h(NBadge, { value: badge, max: 99, show: true })]
    );
  }

  return plain;
}
