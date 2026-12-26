import { memo, useEffect } from 'react';
import type { Toast } from '../types';
import { useAppStore } from '../store';
import { AlertTriangle, Zap, CheckCircle, X } from 'lucide-react';

const iconMap: Record<string, typeof AlertTriangle> = {
  alert: AlertTriangle,
  action: Zap,
  reminder: CheckCircle,
};

export default memo(function ToastContainer() {
  const toasts = useAppStore((s) => s.toasts);
  const removeToast = useAppStore((s) => s.removeToast);

  useEffect(() => {
    const timers = toasts.map(toast => window.setTimeout(() => removeToast(toast.id), Math.max(0, toast.timestamp + 10000 - Date.now())));
    return () => timers.forEach(clearTimeout);
  }, [toasts, removeToast]);

  if (toasts.length === 0) return null;

  return (
    <div aria-live="polite" className="fixed top-20 right-4 md:right-6 z-50 space-y-3 max-w-[calc(100vw-2rem)]">
      {toasts.map((toast: Toast) => {
        const Icon = iconMap[toast.type];
        return (
          <div
            key={toast.id}
            className="bg-neutral-900/90 backdrop-blur-xl border rounded-xl px-4 py-3 shadow-lg max-w-sm animate-slideIn"
          >
            <div className="flex items-start gap-3">
              <Icon size={18} className="flex-shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-neutral-100">{toast.title}</p>
                <p className="text-xs text-neutral-400 mt-0.5">{toast.message}</p>
              </div>
              <button
                onClick={() => removeToast(toast.id)}
                className="text-neutral-500 hover:text-neutral-300 transition-colors"
                aria-label="关闭通知"
              >
                <X size={14} />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
});
