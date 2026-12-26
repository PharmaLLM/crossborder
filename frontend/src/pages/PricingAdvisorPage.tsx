import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Calculator, DollarSign, TrendingUp, Percent, Loader2, ChevronRight } from 'lucide-react';
import { useAppStore } from '../store';
import { pricingAdvisorAPI, productAnalysisAPI } from '../services/api';
import StatCard from '../components/StatCard';
import EmptyState from '../components/EmptyState';
import type {
  ProductWithMetrics, PricingSuggestionResult, PricingSimulation, CrossBorderPriceResult,
} from '../types';

export default function PricingAdvisorPage() {
  const { addToast } = useAppStore();
  const [loading, setLoading] = useState(true);
  const [products, setProducts] = useState<ProductWithMetrics[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<ProductWithMetrics | null>(null);
  const [activeTab, setActiveTab] = useState<'suggest' | 'simulate' | 'crossborder'>('suggest');
  const [toolLoading, setToolLoading] = useState(false);
  const [suggestData, setSuggestData] = useState<PricingSuggestionResult | null>(null);
  const [simulateData, setSimulateData] = useState<PricingSimulation | null>(null);
  const [crossBorderData, setCrossBorderData] = useState<CrossBorderPriceResult | null>(null);
  const [discountPercent, setDiscountPercent] = useState('10');
  const [targetMarket, setTargetMarket] = useState('');
  const [platform, setPlatform] = useState('');

  useEffect(() => {
    const loadProducts = async () => {
      try {
        const data = await productAnalysisAPI.getProducts().catch(() => []);
        const list: ProductWithMetrics[] = Array.isArray(data)
          ? (data as ProductWithMetrics[])
          : (data as { products?: ProductWithMetrics[]; data?: ProductWithMetrics[] })?.products
            || (data as { data?: ProductWithMetrics[] })?.data
            || [];
        setProducts(list);
      } catch {}
      setLoading(false);
    };
    loadProducts();
  }, []);

  const getPriceHealth = (price: number, cost: number, compAvg: number) => {
    if (price > compAvg * 1.2) return { label: '🟡偏高', color: 'text-warning-400' };
    if (price < cost * 1.3) return { label: '🔴过低', color: 'text-danger-400' };
    return { label: '🟢合理', color: 'text-success-500' };
  };

  const getMarginColor = (margin: number) => {
    if (margin >= 40) return 'bg-success-500';
    if (margin >= 25) return 'bg-success-500/70';
    if (margin >= 15) return 'bg-warning-400';
    return 'bg-danger-400';
  };

  const totalProducts = products.length;
  const avgMargin = products.length > 0
    ? (products.reduce((sum: number, p: ProductWithMetrics) => {
        const price = (p.price as number) || 0;
        const cost = (p.cost as number) || 0;
        return sum + (price > 0 ? ((price - cost) / price * 100) : 0);
      }, 0) / products.length).toFixed(1)
    : '0.0';
  const overpriced = products.filter((p) => {
    const compAvg = (p.competitor_avg as number) || ((p.price as number) || 0) * 0.9;
    return ((p.price as number) || 0) > compAvg * 1.2;
  }).length;
  const underpriced = products.filter((p) => ((p.price as number) || 0) < ((p.cost as number) || 0) * 1.3).length;

  const handleSuggest = () => {
    if (!selectedProduct) return;
    setToolLoading(true);
    pricingAdvisorAPI.suggest((selectedProduct.name as string) || (selectedProduct.product_name as string) || '', platform || (selectedProduct.platform as string) || 'amazon', targetMarket || 'US').then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      setSuggestData(parsed as PricingSuggestionResult);
      setToolLoading(false);
      addToast({ type: 'action', title: '定价建议已生成', message: `${selectedProduct.name || '产品'} 定价分析完成` });
    }).catch(() => { setToolLoading(false); });
  };

  const handleSimulate = () => {
    if (!selectedProduct) return;
    setToolLoading(true);
    pricingAdvisorAPI.simulate((selectedProduct.name as string) || (selectedProduct.product_name as string) || '', 'percentage', parseFloat(discountPercent), platform || (selectedProduct.platform as string) || 'amazon').then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      setSimulateData(parsed as PricingSimulation);
      setToolLoading(false);
      addToast({ type: 'action', title: '促销模拟完成', message: `${discountPercent}% 折扣模拟已生成` });
    }).catch(() => { setToolLoading(false); });
  };

  const handleCrossBorder = () => {
    if (!selectedProduct) return;
    setToolLoading(true);
    const basePrice = (selectedProduct.price as number) || 0;
    pricingAdvisorAPI.calculateCrossBorder((selectedProduct.name as string) || (selectedProduct.product_name as string) || '', basePrice, targetMarket || 'US', platform || (selectedProduct.platform as string) || 'amazon').then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      setCrossBorderData(parsed as CrossBorderPriceResult);
      setToolLoading(false);
      addToast({ type: 'action', title: '跨境定价计算完成', message: `${targetMarket || '目标市场'} 定价已生成` });
    }).catch(() => { setToolLoading(false); });
  };

  const handleProductClick = (product: ProductWithMetrics) => {
    setSelectedProduct(product);
    setSuggestData(null);
    setSimulateData(null);
    setCrossBorderData(null);
  };

  const tabs = [
    { key: 'suggest' as const, label: '定价建议', icon: DollarSign },
    { key: 'simulate' as const, label: '促销模拟', icon: Percent },
    { key: 'crossborder' as const, label: '跨境定价计算', icon: Calculator },
  ];

  const renderToolResult = () => {
    if (activeTab === 'suggest' && suggestData) {
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">建议售价</span><span className="text-brand-400 font-semibold">${suggestData.suggested_price || suggestData.price || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">价格区间</span><span className="text-neutral-200">{suggestData.price_range || `${suggestData.min_price || '-'} ~ ${suggestData.max_price || '-'}`}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">预估利润率</span><span className="text-success-500 font-semibold">{suggestData.estimated_margin || suggestData.profit_margin || '-'}%</span></div>
          {suggestData.reason && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{suggestData.reason}</p>}
        </div>
      );
    }
    if (activeTab === 'simulate' && simulateData) {
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">折后价格</span><span className="text-brand-400 font-semibold">${simulateData.discounted_price || simulateData.final_price || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">预估销量变化</span><span className="text-success-500 font-semibold">{simulateData.sales_change || simulateData.volume_change || '-'}%</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">预估利润</span><span className="text-neutral-200">${simulateData.estimated_profit || simulateData.profit || '-'}</span></div>
          {simulateData.risk && <p className="text-xs text-warning-400 mt-3 pt-3 border-t border-neutral-800">风险提示: {simulateData.risk}</p>}
        </div>
      );
    }
    if (activeTab === 'crossborder' && crossBorderData) {
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">目标市场售价</span><span className="text-brand-400 font-semibold">${crossBorderData.target_price || crossBorderData.local_price || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">关税</span><span className="text-neutral-200">{crossBorderData.tariff || crossBorderData.customs_duty || '-'}%</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">运费</span><span className="text-neutral-200">${crossBorderData.shipping_cost || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">汇率</span><span className="text-neutral-200">{crossBorderData.exchange_rate || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">最终利润率</span><span className="text-success-500 font-semibold">{crossBorderData.profit_margin || '-'}%</span></div>
        </div>
      );
    }
    return <EmptyState title="暂无数据" description="选择产品并使用定价工具" />;
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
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
          <h2 className="text-lg font-semibold text-neutral-200">定价顾问</h2>
          <p className="text-xs text-neutral-500 mt-0.5">产品定价分析与优化建议</p>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="产品总数" value={totalProducts} icon={DollarSign} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="平均利润率" value={`${avgMargin}%`} icon={TrendingUp} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="价格偏高" value={overpriced} icon={Percent} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="价格过低" value={underpriced} icon={Calculator} color="text-danger-400" bgColor="bg-danger-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <DollarSign size={16} className="text-brand-400" />
            定价总览
          </h3>
        </div>
        {products.length === 0 ? (
          <EmptyState title="暂无产品数据" description="请先添加产品" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-neutral-800">
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">产品名称</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">平台</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">当前价格</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">成本</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">利润率</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">竞品均价</th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-neutral-400 uppercase">价格健康</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-800">
                {products.map((item, i) => {
                  const price = (item.price as number) || 0;
                  const cost = (item.cost as number) || 0;
                  const compAvg = (item.competitor_avg as number) || (item.market_avg_price as number) || price * 0.9;
                  const margin = price > 0 ? ((price - cost) / price * 100) : 0;
                  const health = getPriceHealth(price, cost, compAvg);
                  return (
                    <tr
                      key={i}
                      className={`hover:bg-neutral-800/50 transition-colors cursor-pointer ${selectedProduct === item ? 'bg-brand-500/5' : ''}`}
                      onClick={() => handleProductClick(item)}
                    >
                      <td className="px-4 py-3 text-neutral-100 font-medium">{item.name || item.product_name || `产品 ${i + 1}`}</td>
                      <td className="px-4 py-3 text-neutral-400">{item.platform || '-'}</td>
                      <td className="px-4 py-3 text-right text-neutral-100">${price.toFixed ? price.toFixed(2) : price}</td>
                      <td className="px-4 py-3 text-right text-neutral-400">${cost.toFixed ? cost.toFixed(2) : cost}</td>
                      <td className="px-4 py-3 text-right">
                        <span className={`font-semibold ${margin >= 20 ? 'text-success-500' : margin >= 10 ? 'text-warning-400' : 'text-danger-400'}`}>
                          {margin.toFixed(1)}%
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right text-neutral-300">${compAvg.toFixed ? compAvg.toFixed(2) : compAvg}</td>
                      <td className="px-4 py-3 text-center">
                        <span className={`text-xs ${health.color}`}>{health.label}</span>
                      </td>
                      <td className="px-4 py-3"><ChevronRight size={14} className="text-neutral-500" /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <TrendingUp size={16} className="text-success-500" />
            利润率热力图
          </h3>
        </div>
        {products.length === 0 ? (
          <EmptyState title="暂无数据" description="添加产品后查看利润率分布" />
        ) : (
          <div className="p-4 space-y-2">
            {products.map((item, i) => {
              const price = (item.price as number) || 0;
              const cost = (item.cost as number) || 0;
              const margin = price > 0 ? ((price - cost) / price * 100) : 0;
              const barWidth = Math.min(Math.max(margin, 0), 100);
              return (
                <div key={i} className="flex items-center gap-3">
                  <span className="text-xs text-neutral-300 w-28 truncate">{item.name || item.product_name || `产品 ${i + 1}`}</span>
                  <div className="flex-1 bg-neutral-800 rounded-full h-4 relative overflow-hidden">
                    <div className={`h-full rounded-full ${getMarginColor(margin)} transition-all`} style={{ width: `${barWidth}%` }} />
                  </div>
                  <span className={`text-xs font-semibold w-12 text-right ${margin >= 20 ? 'text-success-500' : margin >= 10 ? 'text-warning-400' : 'text-danger-400'}`}>
                    {margin.toFixed(1)}%
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {selectedProduct && (
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-brand-500/30">
          <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-neutral-200">
              定价工具 — {selectedProduct.name || selectedProduct.product_name || '产品'}
            </h3>
            <button onClick={() => setSelectedProduct(null)} className="text-xs text-neutral-400 hover:text-neutral-200">关闭</button>
          </div>
          <div className="p-4 border-b border-neutral-800 flex items-center gap-3">
            <div className="flex gap-2">
              {tabs.map((tab) => (
                <button key={tab.key} onClick={() => setActiveTab(tab.key)} className={`flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${activeTab === tab.key ? 'bg-brand-500/15 text-brand-400' : 'text-neutral-400 hover:text-neutral-200'}`}>
                  <tab.icon size={14} /> {tab.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2 ml-auto">
              <select value={targetMarket} onChange={(e) => setTargetMarket(e.target.value)} className="px-2 py-1 text-xs border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                <option value="">目标市场</option>
                <option value="us">美国</option>
                <option value="eu">欧洲</option>
                <option value="sea">东南亚</option>
                <option value="jp">日本</option>
              </select>
              <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="px-2 py-1 text-xs border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                <option value="">平台</option>
                <option value="amazon">Amazon</option>
                <option value="shopee">Shopee</option>
                <option value="tiktok">TikTok</option>
              </select>
            </div>
          </div>
          {activeTab === 'simulate' && (
            <div className="px-4 py-3 border-b border-neutral-800 flex items-center gap-3">
              <span className="text-xs text-neutral-400">折扣比例</span>
              <input type="number" value={discountPercent} onChange={(e) => setDiscountPercent(e.target.value)} placeholder="折扣%" className="w-24 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
              <span className="text-xs text-neutral-400">%</span>
            </div>
          )}
          <div className="p-4">
            <button onClick={activeTab === 'suggest' ? handleSuggest : activeTab === 'simulate' ? handleSimulate : handleCrossBorder} disabled={toolLoading} className="mb-4 flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
              {toolLoading ? '计算中...' : '开始计算'}
            </button>
            {renderToolResult()}
          </div>
        </div>
      )}
    </motion.div>
  );
}
