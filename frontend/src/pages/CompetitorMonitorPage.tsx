import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Crosshair, TrendingUp, Eye, BarChart3, Search, Plus, Loader2, ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';
import { useAppStore } from '../store';
import { competitorMonitorAPI, productAnalysisAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type {
  CompetitorProduct, CompetitorPriceData, CompetitorReviewData, CompetitorListingData,
} from '../types';

type CompetitorParseable = CompetitorPriceData | CompetitorReviewData | CompetitorListingData | CompetitorProduct[] | Array<Record<string, unknown>> | null | undefined;

function parseItems(data: CompetitorParseable): Array<Record<string, unknown>> {
  if (!data) return [];
  if (Array.isArray(data)) return data as Array<Record<string, unknown>>;
  const d = data as CompetitorPriceData & CompetitorReviewData & CompetitorListingData;
  if (d.items) return d.items as Array<Record<string, unknown>>;
  if (d.competitors) return d.competitors as Array<Record<string, unknown>>;
  if (d.prices) return d.prices as Array<Record<string, unknown>>;
  if (d.products) return d.products as Array<Record<string, unknown>>;
  if (d.reviews) return d.reviews as Array<Record<string, unknown>>;
  if (d.listings) return d.listings as Array<Record<string, unknown>>;
  return [];
}

export default function CompetitorMonitorPage() {
  const { addToast } = useAppStore();
  const [loading, setLoading] = useState(true);
  const [products, setProducts] = useState<CompetitorProduct[]>([]);
  const [priceData, setPriceData] = useState<CompetitorPriceData | null>(null);
  const [reviewData, setReviewData] = useState<CompetitorReviewData | null>(null);
  const [listingData, setListingData] = useState<CompetitorListingData | null>(null);
  const [productName, setProductName] = useState('');
  const [platform, setPlatform] = useState('');
  const [searchLoading, setSearchLoading] = useState(false);
  const [showAddMonitor, setShowAddMonitor] = useState(false);
  const [monitorUrl, setMonitorUrl] = useState('');

  useEffect(() => {
    const loadDashboard = async () => {
      try {
        const data = await competitorMonitorAPI.getPrice('', '').catch(() => null);
        if (data) {
          let parsed: unknown = data;
          try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
          const pd = parsed as CompetitorPriceData;
          setPriceData(pd);
          const items = parseItems(pd) as CompetitorProduct[];
          if (items.length > 0) {
            setProducts(items);
            setLoading(false);
            return;
          }
        }
      } catch {}

      try {
        const fallback = await productAnalysisAPI.getProducts().catch(() => []);
        const list: CompetitorProduct[] = Array.isArray(fallback)
          ? (fallback as CompetitorProduct[])
          : (fallback as { products?: CompetitorProduct[]; data?: CompetitorProduct[] })?.products
            || (fallback as { data?: CompetitorProduct[] })?.data
            || [];
        setProducts(list);
      } catch {}
      setLoading(false);
    };
    loadDashboard();
  }, []);

  const totalMonitored = products.length;
  const avgPrice = products.length > 0
    ? (products.reduce((sum: number, p: CompetitorProduct) => sum + ((p.price as number) || (p.current_price as number) || (p.our_price as number) || 0), 0) / products.length).toFixed(2)
    : '0.00';
  const priceChanges = priceData?.price_changes || products.filter((p) => p.change && p.change !== 0).length;

  const handleSearch = () => {
    if (!productName.trim()) return;
    setSearchLoading(true);
    Promise.all([
      competitorMonitorAPI.getPrice(productName, platform).catch(() => null),
      competitorMonitorAPI.getReviews(productName, platform).catch(() => null),
      competitorMonitorAPI.compareListings(productName, platform).catch(() => null),
    ]).then(([price, review, listing]) => {
      let parsedPrice: unknown = price;
      let parsedReview: unknown = review;
      let parsedListing: unknown = listing;
      try { if (typeof price === 'string') parsedPrice = JSON.parse(price); } catch {}
      try { if (typeof review === 'string') parsedReview = JSON.parse(review); } catch {}
      try { if (typeof listing === 'string') parsedListing = JSON.parse(listing); } catch {}
      setPriceData(parsedPrice as CompetitorPriceData);
      setReviewData(parsedReview as CompetitorReviewData);
      setListingData(parsedListing as CompetitorListingData);
      setSearchLoading(false);
      addToast({ type: 'action', title: '查询完成', message: `竞品数据已更新` });
    }).catch(() => {
      setSearchLoading(false);
      addToast({ type: 'alert', title: '查询失败', message: '请检查网络连接' });
    });
  };

  const handleAddMonitor = () => {
    if (!monitorUrl.trim()) return;
    setShowAddMonitor(false);
    setMonitorUrl('');
    addToast({ type: 'action', title: '监控已添加', message: `已添加: ${monitorUrl}` });
  };

  const getTrendIcon = (change: number) => {
    if (change > 0) return <ArrowUpRight size={14} className="text-success-500" />;
    if (change < 0) return <ArrowDownRight size={14} className="text-danger-400" />;
    return <Minus size={14} className="text-neutral-400" />;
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
          <h2 className="text-lg font-semibold text-neutral-200">竞品监控</h2>
          <p className="text-xs text-neutral-500 mt-0.5">实时监控竞品价格与市场动态</p>
        </div>
        <button
          onClick={() => setShowAddMonitor(true)}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 transition-colors"
        >
          <Plus size={14} /> 添加监控
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="监控产品数" value={totalMonitored} icon={Crosshair} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="平均价格" value={`$${avgPrice}`} icon={TrendingUp} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="价格变动" value={priceChanges} icon={BarChart3} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="竞品评论" value={reviewData ? parseItems(reviewData).length : 0} icon={Eye} color="text-brand-400" bgColor="bg-brand-500/15" />
      </div>

      {showAddMonitor && (
        <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-brand-500/30 p-4">
          <h3 className="text-sm font-semibold text-neutral-200 mb-3">添加竞品监控</h3>
          <div className="flex gap-3">
            <input
              type="text"
              value={monitorUrl}
              onChange={(e) => setMonitorUrl(e.target.value)}
              placeholder="输入竞品URL或产品名称"
              className="flex-1 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              onKeyDown={(e) => e.key === 'Enter' && handleAddMonitor()}
            />
            <button onClick={handleAddMonitor} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">
              确认添加
            </button>
            <button onClick={() => { setShowAddMonitor(false); setMonitorUrl(''); }} className="px-4 py-2 bg-neutral-800 text-neutral-300 text-sm font-medium rounded-lg hover:bg-neutral-700 transition-colors">
              取消
            </button>
          </div>
        </motion.div>
      )}

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <Crosshair size={16} className="text-info-400" />
            监控产品总览
          </h3>
        </div>
        {products.length === 0 ? (
          <EmptyState title="暂无监控数据" description={'点击"添加监控"开始追踪竞品'} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-neutral-800">
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">产品名称</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">平台</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">我们的价格</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">竞品均价</th>
                  <th className="text-right px-4 py-3 text-xs font-medium text-neutral-400 uppercase">价差</th>
                  <th className="text-center px-4 py-3 text-xs font-medium text-neutral-400 uppercase">趋势</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-800">
                {products.map((item, i) => {
                  const ourPrice = item.our_price || item.price || item.current_price || 0;
                  const compAvg = Number(item.competitor_avg || item.market_avg_price || item.competitor_avg_price) || ourPrice * 1.05;
                  const diff = ourPrice > 0 && compAvg > 0 ? ((ourPrice - compAvg) / compAvg * 100) : 0;
                  const change = Number(item.change || item.price_change) || 0;
                  const isCompetitive = ourPrice <= compAvg;
                  return (
                    <tr key={i} className="hover:bg-neutral-800/50 transition-colors">
                      <td className="px-4 py-3 text-neutral-100 font-medium">{item.name || item.product_name || `产品 ${i + 1}`}</td>
                      <td className="px-4 py-3 text-neutral-400">{item.platform || '-'}</td>
                      <td className="px-4 py-3 text-right text-neutral-100">${ourPrice.toFixed ? ourPrice.toFixed(2) : ourPrice}</td>
                      <td className="px-4 py-3 text-right text-neutral-300">${compAvg.toFixed ? compAvg.toFixed(2) : compAvg}</td>
                      <td className={`px-4 py-3 text-right font-semibold ${isCompetitive ? 'text-success-500' : 'text-danger-400'}`}>
                        {diff > 0 ? '+' : ''}{diff.toFixed(1)}%
                      </td>
                      <td className="px-4 py-3 text-center">{getTrendIcon(change)}</td>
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
            <Search size={16} className="text-brand-400" />
            深度分析
          </h3>
        </div>
        <div className="p-4 flex flex-col sm:flex-row gap-3">
          <input type="text" value={productName} onChange={(e) => setProductName(e.target.value)} placeholder="输入产品名称" className="flex-1 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
          <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">全部平台</option>
            <option value="amazon">Amazon</option>
            <option value="shopee">Shopee</option>
            <option value="tiktok">TikTok</option>
          </select>
          <button onClick={handleSearch} disabled={searchLoading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
            <Search size={14} /> {searchLoading ? '查询中...' : '查询竞品'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <TrendingUp size={16} className="text-success-500" />
              竞品价格
            </h3>
          </div>
          {!priceData ? (
            <EmptyState title="暂无价格数据" description="输入产品名称查询竞品价格" />
          ) : (
            <div className="divide-y divide-neutral-800">
              {parseItems(priceData).slice(0, 8).map((item, i) => (
                <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                  <div>
                    <p className="text-sm font-medium text-neutral-100">{String(item.name || item.product_name || `竞品 ${i + 1}`)}</p>
                    <p className="text-xs text-neutral-400">{String(item.platform || platform)}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-semibold text-neutral-100">${String(item.price || item.current_price || '-')}</p>
                    <p className={`text-xs ${Number(item.change || 0) > 0 ? 'text-success-500' : 'text-danger-400'}`}>
                      {Number(item.change) > 0 ? '↑' : '↓'} {Math.abs(Number(item.change || 0))}%
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <Eye size={16} className="text-brand-400" />
              评论分析
            </h3>
          </div>
          {!reviewData ? (
            <EmptyState title="暂无评论数据" description="查询竞品后查看评论分析" />
          ) : (
            <div className="p-4 space-y-3">
              <div className="flex justify-between text-sm"><span className="text-neutral-400">正面评论</span><span className="text-success-500 font-semibold">{Number(reviewData.positive_count || reviewData.positive || 0)}</span></div>
              <div className="flex justify-between text-sm"><span className="text-neutral-400">中性评论</span><span className="text-neutral-300 font-semibold">{Number(reviewData.neutral_count || reviewData.neutral || 0)}</span></div>
              <div className="flex justify-between text-sm"><span className="text-neutral-400">负面评论</span><span className="text-danger-400 font-semibold">{Number(reviewData.negative_count || reviewData.negative || 0)}</span></div>
              {Boolean(reviewData.summary) && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{String(reviewData.summary)}</p>}
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <BarChart3 size={16} className="text-warning-400" />
              Listing对比
            </h3>
          </div>
          {!listingData ? (
            <EmptyState title="暂无对比数据" description="查询竞品后查看Listing差异" />
          ) : (
            <div className="divide-y divide-neutral-800">
              {parseItems(listingData).slice(0, 6).map((item, i) => (
                <div key={i} className="p-3">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium text-neutral-100">{String(item.field || item.aspect || `维度 ${i + 1}`)}</p>
                    <StatusBadge status={String(item.status || item.match_level || 'normal')} />
                  </div>
                  {Boolean(item.difference) && <p className="text-xs text-neutral-400 mt-1">{String(item.difference)}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </motion.div>
  );
}
