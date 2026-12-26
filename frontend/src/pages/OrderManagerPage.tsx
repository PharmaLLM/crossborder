import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { ShoppingCart, Truck, AlertTriangle, Package, Loader2, ChevronRight } from 'lucide-react';
import { useAppStore } from '../store';
import { orderManagerAPI, ordersAPI } from '../services/api';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type { OrderListItem, OrderTrackingData, OrderTimelineEvent, OrderDetail } from '../types';

const statusConfig: Record<string, { color: string; bg: string; label: string }> = {
  pending: { color: 'text-yellow-400', bg: 'bg-yellow-500/15', label: '待处理' },
  processing: { color: 'text-blue-400', bg: 'bg-blue-500/15', label: '处理中' },
  shipped: { color: 'text-purple-400', bg: 'bg-purple-500/15', label: '已发货' },
  delivered: { color: 'text-green-400', bg: 'bg-green-500/15', label: '已送达' },
  cancelled: { color: 'text-red-400', bg: 'bg-red-500/15', label: '已取消' },
};

export default function OrderManagerPage() {
  const { addToast } = useAppStore();
  const [loading, setLoading] = useState(true);
  const [orders, setOrders] = useState<OrderListItem[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<string>('');
  const [trackingData, setTrackingData] = useState<OrderTrackingData | null>(null);
  const [detailsData, setDetailsData] = useState<OrderDetail | null>(null);
  const [exceptionData, setExceptionData] = useState<Record<string, unknown> | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);

  useEffect(() => {
    const loadOrders = async () => {
      try {
        const data = await ordersAPI.list().catch(() => []);
        const list: OrderListItem[] = Array.isArray(data)
          ? (data as OrderListItem[])
          : (data as { orders?: OrderListItem[]; data?: OrderListItem[] })?.orders
            || (data as { data?: OrderListItem[] })?.data
            || [];
        setOrders(list);
      } catch {}
      setLoading(false);
    };
    loadOrders();
  }, []);

  const getStatus = (order: OrderListItem): string => {
    const s = (order.status || order.fulfillment_status || 'pending').toLowerCase();
    if (statusConfig[s]) return s;
    if (s.includes('ship') || s.includes('transit')) return 'shipped';
    if (s.includes('deliver') || s.includes('complete')) return 'delivered';
    if (s.includes('cancel') || s.includes('refund')) return 'cancelled';
    if (s.includes('process') || s.includes('confirm')) return 'processing';
    return 'pending';
  };

  const statusCounts = orders.reduce((acc: Record<string, number>, order: OrderListItem) => {
    const s = getStatus(order);
    acc[s] = (acc[s] || 0) + 1;
    return acc;
  }, {});

  const isAbnormal = (order: OrderListItem): boolean => {
    const s = getStatus(order);
    const dateStr = (order.order_date as string) || (order.created_at as string) || (order.date as string) || '';
    if (!dateStr) return false;
    const orderDate = new Date(dateStr);
    const now = new Date();
    const diffDays = (now.getTime() - orderDate.getTime()) / (1000 * 60 * 60 * 24);
    if (s === 'pending' && diffDays > 3) return true;
    if (s === 'processing' && diffDays > 5) return true;
    return false;
  };

  const abnormalOrders = orders.filter(isAbnormal);

  const handleOrderClick = (orderId: string) => {
    setSelectedOrder(orderId);
    setSearchLoading(true);
    Promise.all([
      orderManagerAPI.trackStatus(orderId).catch(() => null),
      orderManagerAPI.getDetails(orderId).catch(() => null),
    ]).then(([tracking, details]) => {
      let parsedTracking: unknown = tracking;
      let parsedDetails: unknown = details;
      try { if (typeof tracking === 'string') parsedTracking = JSON.parse(tracking); } catch {}
      try { if (typeof details === 'string') parsedDetails = JSON.parse(details); } catch {}
      setTrackingData(parsedTracking as OrderTrackingData);
      setDetailsData(parsedDetails as OrderDetail);
      setSearchLoading(false);
    }).catch(() => { setSearchLoading(false); });
  };

  const handleException = (action: string) => {
    if (!selectedOrder) return;
    orderManagerAPI.handleException(selectedOrder, action).then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      setExceptionData(parsed as Record<string, unknown>);
      addToast({ type: 'action', title: '异常处理', message: `已执行 ${action} 操作` });
    }).catch(() => {});
  };

  const parseTimeline = (data: OrderTrackingData | OrderTimelineEvent[] | null | undefined): OrderTimelineEvent[] => {
    if (!data) return [];
    if (Array.isArray(data)) return data;
    if (data.timeline) return data.timeline;
    if (data.events) return data.events;
    return [];
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4 animate-pulse">
              <div className="h-3 w-16 bg-neutral-800 rounded mb-2" />
              <div className="h-6 w-12 bg-neutral-800 rounded" />
            </div>
          ))}
        </div>
        <div className="flex items-center justify-center py-20">
          <Loader2 className="animate-spin text-brand-400" size={32} />
        </div>
      </div>
    );
  }

  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-neutral-200">订单管理</h2>
          <p className="text-xs text-neutral-500 mt-0.5">订单状态监控与异常预警</p>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {Object.entries(statusConfig).map(([key, cfg]) => (
          <div key={key} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-medium text-neutral-400 uppercase tracking-wide">{cfg.label}</p>
                <p className="text-2xl font-bold text-neutral-100 mt-1">{statusCounts[key] || 0}</p>
              </div>
              <div className={`p-2.5 rounded-xl ${cfg.bg}`}>
                <Package size={20} className={cfg.color} />
              </div>
            </div>
          </div>
        ))}
      </div>

      {abnormalOrders.length > 0 && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-warning-500/10 border border-warning-500/30 rounded-xl p-4"
        >
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={18} className="text-warning-400" />
            <h3 className="text-sm font-semibold text-warning-200">
              异常订单预警 ({abnormalOrders.length})
            </h3>
          </div>
          <div className="space-y-2">
            {abnormalOrders.slice(0, 5).map((order, i) => {
              const s = getStatus(order);
              const cfg = statusConfig[s] || statusConfig.pending;
              return (
                <div key={i} className="flex items-center justify-between bg-neutral-900/50 rounded-lg px-3 py-2">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <span className={`px-1.5 py-0.5 text-[10px] rounded ${cfg.bg} ${cfg.color}`}>
                      {cfg.label}
                    </span>
                    <span className="text-xs text-neutral-300 truncate">{order.order_id || order.id}</span>
                    <span className="text-xs text-neutral-400 truncate">{String(order.product_name || order.item || '')}</span>
                  </div>
                  <span className="text-xs text-warning-400 ml-2">超时</span>
                </div>
              );
            })}
          </div>
        </motion.div>
      )}

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <ShoppingCart size={16} className="text-info-400" />
            最近订单
          </h3>
        </div>
        {orders.length === 0 ? (
          <EmptyState title="暂无订单数据" description="订单数据加载后自动显示" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-neutral-800">
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">订单ID</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">客户</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">商品</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">平台</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">金额</th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-neutral-400 uppercase">状态</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">日期</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-800">
                {orders.slice(0, 20).map((order, i) => {
                  const s = getStatus(order);
                  const cfg = statusConfig[s] || statusConfig.pending;
                  const abnormal = isAbnormal(order);
                  return (
                    <tr
                      key={i}
                      className={`hover:bg-neutral-800/50 transition-colors cursor-pointer ${abnormal ? 'bg-warning-500/5' : ''} ${selectedOrder === (order.order_id || order.id) ? 'bg-brand-500/5' : ''}`}
                      onClick={() => handleOrderClick(order.order_id || order.id || '')}
                    >
                      <td className="px-4 py-3 text-neutral-100 font-medium">{order.order_id || order.id || '-'}</td>
                      <td className="px-4 py-3 text-neutral-400">{String(order.customer_id || order.customer_name || '-')}</td>
                      <td className="px-4 py-3 text-neutral-300">{String(order.product_name || order.item || '-')}</td>
                      <td className="px-4 py-3 text-neutral-400">{order.platform || '-'}</td>
                      <td className="px-4 py-3 text-right text-neutral-100">${String(order.amount || order.total || '-')}</td>
                      <td className="px-4 py-3 text-center">
                        <span className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded-full ${cfg.bg} ${cfg.color}`}>
                          {cfg.label}
                          {abnormal && <AlertTriangle size={10} className="ml-1" />}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-neutral-400 text-xs">{String(order.order_date || order.created_at || order.date || '-')}</td>
                      <td className="px-4 py-3"><ChevronRight size={14} className="text-neutral-500" /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selectedOrder && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-brand-500/30">
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Truck size={16} className="text-brand-400" />
                物流追踪 — {selectedOrder}
              </h3>
              <button onClick={() => { setSelectedOrder(''); setTrackingData(null); setDetailsData(null); setExceptionData(null); }} className="text-xs text-neutral-400 hover:text-neutral-200">关闭</button>
            </div>
            {searchLoading ? (
              <div className="flex items-center justify-center py-12">
                <Loader2 className="animate-spin text-brand-400" size={24} />
              </div>
            ) : !trackingData ? (
              <EmptyState title="暂无追踪数据" description="点击订单查看物流状态" />
            ) : (
              <div className="p-4">
                <div className="flex items-center justify-between mb-4">
                  <span className="text-sm text-neutral-400">当前状态</span>
                  <StatusBadge status={String(trackingData.status || trackingData.current_status || 'pending')} />
                </div>
                <div className="space-y-3">
                  {parseTimeline(trackingData).map((event, i) => (
                    <div key={i} className="flex gap-3">
                      <div className="flex flex-col items-center">
                        <div className={`w-2.5 h-2.5 rounded-full ${i === 0 ? 'bg-brand-500' : 'bg-neutral-600'}`} />
                        {i < parseTimeline(trackingData).length - 1 && <div className="w-0.5 flex-1 bg-neutral-700 mt-1" />}
                      </div>
                      <div className="pb-4">
                        <p className="text-sm text-neutral-100">{String(event.description || event.event || event.action)}</p>
                        <p className="text-xs text-neutral-500">{String(event.timestamp || event.time || event.date)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-4">
            <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-brand-500/30">
              <div className="p-4 border-b border-neutral-800">
                <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                  <Package size={16} className="text-success-500" />
                  订单详情
                </h3>
              </div>
              {searchLoading ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="animate-spin text-brand-400" size={20} />
                </div>
              ) : !detailsData ? (
                <EmptyState title="暂无订单详情" description="点击订单查看详情" />
              ) : (
                <div className="p-4 space-y-3">
                  <div className="flex justify-between text-sm"><span className="text-neutral-400">订单号</span><span className="text-neutral-200">{detailsData.order_id || selectedOrder}</span></div>
                  <div className="flex justify-between text-sm"><span className="text-neutral-400">商品</span><span className="text-neutral-200">{String(detailsData.product_name || detailsData.item || '-')}</span></div>
                  <div className="flex justify-between text-sm"><span className="text-neutral-400">金额</span><span className="text-brand-400 font-semibold">${String(detailsData.amount || detailsData.total || '-')}</span></div>
                  <div className="flex justify-between text-sm"><span className="text-neutral-400">收货地址</span><span className="text-neutral-200">{String(detailsData.address || '-')}</span></div>
                </div>
              )}
            </div>

            <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
              <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                  <AlertTriangle size={16} className="text-warning-400" />
                  异常处理
                </h3>
              </div>
              <div className="p-4 space-y-3">
                <div className="flex gap-2">
                  <button onClick={() => handleException('refund')} className="flex-1 px-3 py-2 bg-danger-500/15 text-danger-400 text-xs font-medium rounded-lg hover:bg-danger-500/20 transition-colors">退款</button>
                  <button onClick={() => handleException('resend')} className="flex-1 px-3 py-2 bg-info-500/15 text-info-400 text-xs font-medium rounded-lg hover:bg-info-500/20 transition-colors">补发</button>
                  <button onClick={() => handleException('cancel')} className="flex-1 px-3 py-2 bg-neutral-500/15 text-neutral-400 text-xs font-medium rounded-lg hover:bg-neutral-500/20 transition-colors">取消</button>
                </div>
                {exceptionData && (
                  <div className="p-3 bg-neutral-800 rounded-lg">
                    <p className="text-sm text-neutral-200">{String(exceptionData.message || exceptionData.result || '处理完成')}</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
