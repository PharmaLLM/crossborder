import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Package, AlertTriangle, ShoppingCart, BarChart3, Plus } from 'lucide-react';
import { useAppStore } from '../store';
import { supplyChainAPI, default as api } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import BarChart from '../components/charts/BarChart';
import { Link, useSearchParams } from 'react-router-dom';
import { errorText } from '../services/runs';
import type { InventoryItem, PurchaseOrder } from '../types';

export default function SupplyChainPage() {
  const [params] = useSearchParams();
  return <SupplyChainPanel key={params.get('order') || ''} />;
}

function SupplyChainPanel() {
  const [params, setParams] = useSearchParams();
  const selectedOrder = params.get('order');
  const [orderDetail, setOrderDetail] = useState<PurchaseOrder>();
  const [orderError, setOrderError] = useState('');
  const { activeTabs, setActiveTab, addToast } = useAppStore();
  const activeTab = params.get('tab') || activeTabs['inventory'] || 'inventory';
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [stats, setStats] = useState({ total_inventory_items: 0, low_stock_count: 0, pending_orders: 0, total_forecast_value: 0 });
  const [showNewInventory, setShowNewInventory] = useState(false);
  const [showNewOrder, setShowNewOrder] = useState(false);
  const [forecastChart, setForecastChart] = useState<any[]>([]);
  const [newInventory, setNewInventory] = useState({ productId: '', productName: '', quantity: 0, warehouse: '', reorderPoint: 10 });
  const [newOrder, setNewOrder] = useState({ productId: '', productName: '', quantity: 0, supplier: '', unitCost: 0, warehouse: '' });
  const [loading, setLoading] = useState(true);
  const [readErrors, setReadErrors] = useState<string[]>([]);
  const [available, setAvailable] = useState<Record<string, boolean>>({});
  const refreshRef = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    const controller = new AbortController();
    if (selectedOrder) api.get<{ data: PurchaseOrder }>(`/supply-chain/purchase-orders/${encodeURIComponent(selectedOrder)}`, { signal: controller.signal })
      .then(response => { if (!controller.signal.aborted) setOrderDetail(response.data.data); })
      .catch(e => { if (!controller.signal.aborted) setOrderError(errorText(e)); });
    return () => controller.abort();
  }, [selectedOrder]);
  useEffect(() => {
    let active = true, pending = false;
    const fetchData = async () => {
      if (pending) return;
      pending = true;
      const reads = [
        { name: '库存', read: () => supplyChainAPI.getInventory().then(value => () => setInventory(value)) },
        { name: '采购', read: () => supplyChainAPI.getPurchaseOrders().then(value => () => setPurchaseOrders(value)) },
        { name: '指标', read: () => supplyChainAPI.getStats().then(value => () => setStats(value)) },
        { name: '预测', read: () => api.get('/supply-chain/forecast-chart').then(response => () => setForecastChart(response.data)) },
      ];
      const results = await Promise.allSettled(reads.map(source => source.read()));
      if (active) {
        const errors: string[] = [], loaded: Record<string, boolean> = {};
        results.forEach((result, i) => {
          if (result.status === 'fulfilled') { result.value(); loaded[reads[i].name] = true; }
          else errors.push(`${reads[i].name}：${errorText(result.reason)}`);
        });
        setAvailable(previous => ({ ...previous, ...loaded })); setReadErrors(errors); setLoading(false);
      }
      pending = false;
    };
    refreshRef.current = fetchData; void fetchData();
    return () => { active = false; };
  }, []);

  const handleAddInventory = () => {
    if (!newInventory.productName.trim()) return;
    supplyChainAPI.addInventory(newInventory.productId || `prod_${Date.now()}`, newInventory.productName, newInventory.quantity, newInventory.warehouse, newInventory.reorderPoint).then(() => {
      setNewInventory({ productId: '', productName: '', quantity: 0, warehouse: '', reorderPoint: 10 });
      setShowNewInventory(false);
      supplyChainAPI.getInventory().then(setInventory);
      addToast({ type: 'action', title: '库存已添加', message: `${newInventory.productName} 库存已更新` });
    }).catch(e => addToast({ type: 'alert', title: '添加库存失败', message: errorText(e) }));
  };

  const handleCreateOrder = () => {
    if (!newOrder.productName.trim()) return;
    supplyChainAPI.createPurchaseOrder(newOrder.productId || `prod_${Date.now()}`, newOrder.productName, newOrder.quantity, newOrder.supplier, newOrder.unitCost, newOrder.warehouse).then(() => {
      setNewOrder({ productId: '', productName: '', quantity: 0, supplier: '', unitCost: 0, warehouse: '' });
      setShowNewOrder(false);
      supplyChainAPI.getPurchaseOrders().then(setPurchaseOrders);
      addToast({ type: 'action', title: '采购草稿已保存', message: `${newOrder.productName} 尚未向供应商提交` });
    }).catch((error) => addToast({ type: 'alert', title: '创建失败', message: error?.response?.data?.detail || '请核对采购单信息' }));
  };

  const refreshOrders = async () => {
    const list = await supplyChainAPI.getPurchaseOrders(); setPurchaseOrders(list);
    if (selectedOrder) setOrderDetail((await api.get<{ data: PurchaseOrder }>(`/supply-chain/purchase-orders/${encodeURIComponent(selectedOrder)}`)).data.data);
  };
  const nextStatus: Record<string, string> = { draft: 'submitted', submitted: 'confirmed', confirmed: 'in_transit' };
  const handleTransition = (order: PurchaseOrder) => {
    const orderId = order.order_id || String(order.id);
    const status = nextStatus[order.status];
    if (!status) return;
    supplyChainAPI.transitionPurchaseOrder(orderId, status).then(() => {
      refreshOrders();
      addToast({ type: 'action', title: '采购状态已更新', message: `已标记为 ${status}` });
    }).catch((error) => addToast({ type: 'alert', title: '更新失败', message: error?.response?.data?.detail || '请稍后重试' }));
  };
  const handleReceive = (order: PurchaseOrder) => {
    const remaining = (order.quantity || 0) - (order.received_quantity || 0);
    const text = window.prompt(`登记实收数量（剩余 ${remaining}）`, String(remaining));
    const quantity = Number(text);
    if (!Number.isInteger(quantity) || quantity <= 0) return;
    supplyChainAPI.receivePurchaseOrder(order.order_id || String(order.id), quantity, order.warehouse).then(() => {
      refreshOrders(); supplyChainAPI.getInventory().then(setInventory);
      addToast({ type: 'action', title: '收货已登记', message: '指定仓库库存已按实收数量更新' });
    }).catch((error) => addToast({ type: 'alert', title: '收货失败', message: error?.response?.data?.detail || '请核对采购状态和仓库库存' }));
  };

  const tabs = [
    { id: 'inventory', label: '库存管理', icon: Package },
    { id: 'forecasts', label: '销量预测', icon: BarChart3 },
    { id: 'purchase', label: '采购管理', icon: ShoppingCart },
  ];

  const visibleOrders = selectedOrder ? orderDetail ? [orderDetail] : [] : purchaseOrders;
  const lowStockItems = inventory.filter((item) => item.quantity <= item.reorder_point);

  return (
    <div className="space-y-4">
      {loading && <p className="text-sm text-neutral-400">正在加载库存与采购数据…</p>}
      {!!readErrors.length && <div role="alert" className="text-xs text-warning-300 rounded-lg border border-warning-500/30 p-3">
        {readErrors.map(error => <p key={error}>{error} · 数据暂不可用或保留上次成功读取的值</p>)}
        <button className="underline mt-2" onClick={() => void refreshRef.current()}>重试读取</button>
      </div>}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="库存商品" value={available["指标"] ? stats.total_inventory_items : available["库存"] ? inventory.length : "—"} icon={Package} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="低库存预警" value={available["指标"] ? stats.low_stock_count : available["库存"] ? lowStockItems.length : "—"} icon={AlertTriangle} color="text-danger-400" bgColor="bg-danger-500/10" />
        <StatCard title="待处理采购" value={available["指标"] ? stats.pending_orders : "—"} icon={ShoppingCart} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="预测销量" value={available["指标"] ? Number(stats.total_forecast_value || 0).toFixed(0) : "—"} icon={BarChart3} color="text-success-500" bgColor="bg-success-500/15" />
      </div>

      {lowStockItems.length > 0 && (
        <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="bg-danger-500/5 border border-danger-500/20 rounded-xl p-4 flex items-center gap-3">
          <AlertTriangle size={20} className="text-danger-400 flex-shrink-0" />
          <div>
            <p className="text-sm font-semibold text-danger-700">低库存预警</p>
            <p className="text-xs text-neutral-400">{lowStockItems.length} 个商品库存低于补货点</p>
          </div>
        </motion.div>
      )}

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="flex border-b border-neutral-800">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => { setActiveTab('inventory', tab.id); setParams({ tab: tab.id }); }}
              className={`flex items-center gap-2 px-4 py-3 text-sm font-medium transition-colors ${activeTab === tab.id ? 'text-brand-400 border-b-2 border-brand-500' : 'text-neutral-400 hover:text-neutral-200'}`}
            >
              <tab.icon size={16} />
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-4">
          {activeTab === 'inventory' && (
            <div className="space-y-4">
              {showNewInventory && (
                <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 bg-neutral-800/50 rounded-lg space-y-2">
                  <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
                    <input type="text" value={newInventory.productName} onChange={(e) => setNewInventory({ ...newInventory, productName: e.target.value })} placeholder="产品名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="number" value={newInventory.quantity || ''} onChange={(e) => setNewInventory({ ...newInventory, quantity: parseInt(e.target.value) || 0 })} placeholder="数量" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="text" value={newInventory.warehouse} onChange={(e) => setNewInventory({ ...newInventory, warehouse: e.target.value })} placeholder="仓库" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="number" value={newInventory.reorderPoint || ''} onChange={(e) => setNewInventory({ ...newInventory, reorderPoint: parseInt(e.target.value) || 10 })} placeholder="补货点" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <div className="flex gap-2">
                      <button onClick={() => setShowNewInventory(false)} className="px-3 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                      <button onClick={handleAddInventory} className="px-3 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">添加</button>
                    </div>
                  </div>
                </motion.div>
              )}
              <button onClick={() => setShowNewInventory(!showNewInventory)} className="flex items-center gap-1 px-3 py-1.5 bg-danger-500/15 text-danger-400 text-xs font-medium rounded-lg hover:bg-danger-500/20 transition-colors">
                <Plus size={14} /> 添加库存
              </button>
              {!available["库存"] ? <p className="text-sm text-neutral-400">{loading ? "正在加载库存…" : "库存数据暂不可用"}</p> : inventory.length === 0 ? (
                <EmptyState title="暂无库存数据" description="添加库存商品开始管理" actionLabel="添加库存" onAction={() => setShowNewInventory(true)} />
              ) : (
                <div className="divide-y divide-neutral-800">
                  {inventory.map((item) => (
                    <div key={item.id} className={`p-4 flex flex-wrap gap-3 items-center justify-between hover:bg-neutral-800 transition-colors ${item.status === 'low_stock' ? 'bg-warning-500/5' : item.status === 'out_of_stock' ? 'bg-danger-500/5' : ''}`}>
                      <div>
                        <p className="text-sm font-medium text-neutral-100">{item.product_name}</p>
                        <p className="text-xs text-neutral-400">{item.warehouse}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        <div className="text-right">
                          <p className="text-sm font-semibold text-neutral-100">{item.quantity} 件</p>
                          <p className="text-xs text-neutral-500">补货点: {item.reorder_point}</p>
                        </div>
                        <StatusBadge status={item.status} variant="inventory" /><Link to={`/execution?product=${encodeURIComponent(item.product_id)}&warehouse=${encodeURIComponent(item.warehouse || "")}`} className="text-xs text-brand-400 underline">分析补货</Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === 'forecasts' && (
            <div className="space-y-4">
              {forecastChart.length > 0 ? (
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
                  <h3 className="text-sm font-semibold text-neutral-200 mb-3">库存 vs 补货点</h3>
                  <BarChart
                    data={forecastChart}
                    bars={[
                      { key: '当前库存', color: '#6366f1', name: '当前库存' },
                      { key: '补货点', color: '#f59e0b', name: '补货点' },
                    ]}
                    height={300}
                  />
                </div>
              ) : (
                <EmptyState title="销量预测" description="积累销售数据后将自动生成预测分析" />
              )}
            </div>
          )}

          {activeTab === 'purchase' && (
            <div className="space-y-4">
              {showNewOrder && (
                <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 bg-neutral-800/50 rounded-lg space-y-2">
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
                    <input type="text" value={newOrder.productName} onChange={(e) => setNewOrder({ ...newOrder, productName: e.target.value })} placeholder="产品名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="number" value={newOrder.quantity || ''} onChange={(e) => setNewOrder({ ...newOrder, quantity: parseInt(e.target.value) || 0 })} placeholder="数量" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="text" value={newOrder.supplier} onChange={(e) => setNewOrder({ ...newOrder, supplier: e.target.value })} placeholder="供应商" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="text" value={newOrder.warehouse} onChange={(e) => setNewOrder({ ...newOrder, warehouse: e.target.value })} placeholder="收货仓库" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <input type="number" value={newOrder.unitCost || ''} onChange={(e) => setNewOrder({ ...newOrder, unitCost: parseFloat(e.target.value) || 0 })} placeholder="单价" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                    <div className="flex gap-2">
                      <button onClick={() => setShowNewOrder(false)} className="px-3 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                      <button onClick={handleCreateOrder} className="px-3 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">创建</button>
                    </div>
                  </div>
                </motion.div>
              )}
              <button onClick={() => setShowNewOrder(!showNewOrder)} className="flex items-center gap-1 px-3 py-1.5 bg-danger-500/15 text-danger-400 text-xs font-medium rounded-lg hover:bg-danger-500/20 transition-colors">
                <Plus size={14} /> 创建采购单
              </button>
              {selectedOrder && <div className="text-sm text-neutral-300">采购记录 {selectedOrder} · <Link to="/supply-chain?tab=purchase" className="text-brand-400 underline">全部采购记录</Link></div>}
              {orderError && <p role="alert" className="text-sm text-warning-300">{orderError}</p>}
              {selectedOrder && !orderDetail && !orderError ? <p className="text-neutral-400">正在加载采购记录…</p> : visibleOrders.length === 0 && (orderError || !available["采购"]) ? <p className="text-sm text-neutral-400">采购记录暂不可用</p> : visibleOrders.length === 0 ? (
                <EmptyState title="暂无采购单" description="创建采购单进行补货" actionLabel="创建采购单" onAction={() => setShowNewOrder(true)} />
              ) : (
                <div className="divide-y divide-neutral-800">
                  {visibleOrders.map((order) => (
                    <div key={order.id} className="p-4 flex flex-wrap items-center justify-between gap-3 hover:bg-neutral-800 transition-colors">
                      <div>
                        <p className="text-sm font-medium text-neutral-100">{order.product_name}</p>
                        <p className="text-xs text-neutral-400">供应商: {order.supplier || '未填写'} · 收货仓: {order.warehouse || '未指定'}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        <div className="text-right">
                          <p className="text-sm font-semibold text-neutral-100">{order.quantity} 件</p>
                          <p className="text-xs text-neutral-500">已收 {order.received_quantity || 0} · {order.unit_cost > 0 ? `总价 ${(order.quantity * order.unit_cost).toFixed(2)}（币种待确认）` : "单价待补充"}</p>
                        </div>
                        <StatusBadge status={order.status} />
                        {nextStatus[order.status] && <button onClick={() => handleTransition(order)} className="px-2 py-1 text-xs rounded bg-brand-500/15 text-brand-300 hover:bg-brand-500/25">推进状态</button>}
                        {['in_transit', 'partially_received'].includes(order.status) && <button onClick={() => handleReceive(order)} className="px-2 py-1 text-xs rounded bg-success-500/15 text-success-400 hover:bg-success-500/25">登记收货</button>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
