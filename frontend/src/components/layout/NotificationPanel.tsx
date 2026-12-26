import { useAppStore } from '../../store';
import { X, AlertCircle, AlertTriangle, CheckCircle, MessageCircle } from 'lucide-react';
import { useEffect, useState, useCallback } from 'react';
import { badgesAPI } from '../../services/api';

interface NotificationItem {
  id: string;
  type: 'negative_comment' | 'stock_low' | 'ad_alert' | 'ticket';
  title: string;
  message: string;
  timestamp: string;
  severity: 'info' | 'warning' | 'danger';
}

export default function NotificationPanel() {
  const { showNotifications, setShowNotifications, badges } = useAppStore();
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const fetchNotifications = useCallback(async () => {
    try {
      const data = await badgesAPI.getCount();
      // badgesAPI.getCount() 返回徽章计数对象（如 { notifications, csTickets, pendingComments, ... }），不是数组
      const items: NotificationItem[] = [];
      const counts = (data || {}) as Record<string, number>;
      if (counts.negativeComments > 0) {
        items.push({
          id: 'neg_comment',
          type: 'negative_comment',
          title: `${counts.negativeComments} 条负面评论`,
          message: '检测到负面评论，请及时处理',
          timestamp: '刚刚',
          severity: 'danger',
        });
      }
      if (counts.csTickets > 0) {
        items.push({
          id: 'ticket',
          type: 'ticket',
          title: `${counts.csTickets} 个待处理工单`,
          message: '有新的客服工单等待处理',
          timestamp: '刚刚',
          severity: 'warning',
        });
      }
      if (counts.lowStock > 0) {
        items.push({
          id: 'stock',
          type: 'stock_low',
          title: `${counts.lowStock} 个库存预警`,
          message: '部分商品库存低于警戒线',
          timestamp: '刚刚',
          severity: 'warning',
        });
      }
      if (counts.pendingComments > 0) {
        items.push({
          id: 'pending_comment',
          type: 'negative_comment',
          title: `${counts.pendingComments} 条待回复评论`,
          message: '有评论等待回复',
          timestamp: '刚刚',
          severity: 'info',
        });
      }
      setNotifications(items);
    } catch {
      setNotifications(generateFallbackNotifications());
    }
  }, []);

  useEffect(() => {
    if (!showNotifications) return;
    fetchNotifications();
  }, [showNotifications, fetchNotifications]);

  const generateFallbackNotifications = (): NotificationItem[] => {
    const items: NotificationItem[] = [];

    if (badges.negativeComments > 0) {
      items.push({
        id: 'neg_comment',
        type: 'negative_comment',
        title: `${badges.negativeComments} 条负面评论`,
        message: '检测到负面评论，请及时处理',
        timestamp: '刚刚',
        severity: 'danger',
      });
    }

    if (badges.csTickets > 0) {
      items.push({
        id: 'ticket',
        type: 'ticket',
        title: `${badges.csTickets} 个待处理工单`,
        message: '有新的客服工单等待处理',
        timestamp: '刚刚',
        severity: 'warning',
      });
    }

    if (badges.lowStock > 0) {
      items.push({
        id: 'stock',
        type: 'stock_low',
        title: `${badges.lowStock} 个库存预警`,
        message: '部分商品库存低于警戒线',
        timestamp: '刚刚',
        severity: 'warning',
      });
    }

    if (badges.pendingComments > 0) {
      items.push({
        id: 'pending_comment',
        type: 'negative_comment',
        title: `${badges.pendingComments} 条待回复评论`,
        message: '有评论等待回复',
        timestamp: '刚刚',
        severity: 'info',
      });
    }

    return items;
  };

  const iconMap = {
    negative_comment: MessageCircle,
    stock_low: AlertTriangle,
    ad_alert: AlertCircle,
    ticket: CheckCircle,
  };

  const colorMap = {
    danger: 'text-danger-400 bg-danger-500/10',
    warning: 'text-warning-400 bg-warning-500/10',
    info: 'text-brand-400 bg-brand-500/10',
  };

  if (!showNotifications) return null;

  return (
    <>
      <div className="fixed inset-0 z-40" onClick={() => setShowNotifications(false)} />
      <div className="absolute right-0 top-16 z-50 w-80 md:w-96 bg-neutral-900 border border-neutral-800 rounded-xl shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-neutral-800">
          <h3 className="font-semibold text-neutral-100">通知中心</h3>
          <button
            onClick={() => setShowNotifications(false)}
            className="p-1 rounded-lg text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200 transition-colors"
          >
            <X size={16} />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto">
          {(!notifications || notifications.length === 0) ? (
            <div className="p-8 text-center text-neutral-500 text-sm">暂无通知</div>
          ) : (
            <ul className="divide-y divide-neutral-800">
              {notifications.map((n) => {
                const Icon = iconMap[n.type] || AlertCircle;
                const colorClass = colorMap[n.severity];
                return (
                  <li key={n.id} className="px-4 py-3 hover:bg-neutral-800/50 transition-colors cursor-pointer">
                    <div className="flex gap-3">
                      <div className={`w-8 h-8 rounded-lg ${colorClass} flex items-center justify-center flex-shrink-0`}>
                        <Icon size={16} />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-neutral-100">{n.title}</p>
                        <p className="text-xs text-neutral-400 mt-0.5">{n.message}</p>
                        <p className="text-[10px] text-neutral-500 mt-1">{n.timestamp}</p>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
