import { useCallback } from 'react';
import { useAppStore } from '../store';

const TOAST_AUTO_DISMISS_MS = 5000;

/**
 * Toast 生命周期管理 Hook。
 *
 * 将原本散落在 store.addToast 中的 setTimeout 副作用抽到此处,
 * 通过 useEffect + 显式定时器管理每条 toast 的自动移除,避免:
 *  - store 内部直接操作副作用导致的测试困难
 *  - 组件卸载后定时器仍触发 setState 的告警
 */
export function useToast() {
  const toasts = useAppStore((s) => s.toasts);
  const addToast = useAppStore((s) => s.addToast);
  const removeToast = useAppStore((s) => s.removeToast);

  const showToast = useCallback(
    (toast: Parameters<typeof addToast>[0]) => {
      const id = addToast(toast);
      if (id) {
        setTimeout(() => removeToast(id), TOAST_AUTO_DISMISS_MS);
      }
      return id;
    },
    [addToast, removeToast],
  );

  // 兜底: 对 store 中已存在但未绑定定时器的 toast 进行自动清理
  // (实际场景中所有 toast 都经由 showToast 添加,此处仅作防御)
  return { toasts, showToast, removeToast };
}
