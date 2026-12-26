import { useState } from 'react';
import { motion } from 'framer-motion';
import { Search, TrendingUp, FileText, Target } from 'lucide-react';
import { useAppStore } from '../store';
import { seoAdvisorAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type { SEOKeywordSuggestion } from '../types';

interface SEOKeywordsResult {
  keywords?: SEOKeywordSuggestion[];
  items?: SEOKeywordSuggestion[];
  suggestions?: SEOKeywordSuggestion[];
  [key: string]: unknown;
}

interface SEORankingItem {
  keyword?: string;
  term?: string;
  query?: string;
  rank?: number;
  position?: number;
  change?: number;
  page?: string;
  status?: string;
  [key: string]: unknown;
}

interface SEORankingResult {
  keywords?: SEORankingItem[];
  items?: SEORankingItem[];
  [key: string]: unknown;
}

interface SEOOptimizeData {
  title?: string;
  description?: string;
  bullet_points?: Array<string | { text?: string; point?: string }>;
  score?: number;
  [key: string]: unknown;
}

type SEOParseable = SEOKeywordsResult | SEORankingResult | SEOKeywordSuggestion[] | SEORankingItem[] | null;

function parseItems(data: SEOParseable): Array<SEOKeywordSuggestion | SEORankingItem> {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  const d = data as SEOKeywordsResult & SEORankingResult;
  if (d.keywords) return d.keywords;
  if (d.items) return d.items;
  if (d.suggestions) return d.suggestions;
  return [];
}

export default function SEOAdvisorPage() {
  const { addToast } = useAppStore();
  const [productName, setProductName] = useState('');
  const [platform, setPlatform] = useState('');
  const [market, setMarket] = useState('');
  const [activeTab, setActiveTab] = useState<'keywords' | 'optimize' | 'ranking'>('keywords');
  const [loading, setLoading] = useState(false);
  const [keywordsData, setKeywordsData] = useState<SEOKeywordsResult | SEOKeywordSuggestion[] | null>(null);
  const [optimizeData, setOptimizeData] = useState<SEOOptimizeData | null>(null);
  const [rankingData, setRankingData] = useState<SEORankingResult | SEORankingItem[] | null>(null);

  const handleAnalyze = () => {
    if (!productName.trim()) return;
    setLoading(true);
    const apiCall = activeTab === 'keywords'
      ? seoAdvisorAPI.researchKeywords(productName, platform, market)
      : activeTab === 'optimize'
      ? seoAdvisorAPI.optimizeListing(productName, platform, '', '')
      : seoAdvisorAPI.trackRanking(productName, platform, market);

    apiCall.then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      if (activeTab === 'keywords') setKeywordsData(parsed as SEOKeywordsResult);
      else if (activeTab === 'optimize') setOptimizeData(parsed as SEOOptimizeData);
      else setRankingData(parsed as SEORankingResult);
      setLoading(false);
      addToast({ type: 'action', title: '分析完成', message: `${activeTab === 'keywords' ? '关键词研究' : activeTab === 'optimize' ? 'Listing优化' : '排名追踪'}已完成` });
    }).catch(() => { setLoading(false); });
  };

  const tabs = [
    { key: 'keywords' as const, label: '关键词研究', icon: Search },
    { key: 'optimize' as const, label: 'Listing优化', icon: FileText },
    { key: 'ranking' as const, label: '排名追踪', icon: TrendingUp },
  ];

  const renderContent = () => {
    if (activeTab === 'keywords' && keywordsData) {
      return (
        <div className="divide-y divide-neutral-800">
          {(parseItems(keywordsData as SEOParseable) as SEOKeywordSuggestion[]).slice(0, 10).map((item, i) => {
            const trend = (item.trend as number) || (item.change as number) || 0;
            return (
              <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                <div>
                  <p className="text-sm font-medium text-neutral-100">{item.keyword || (item.word as string) || (item.term as string)}</p>
                  <p className="text-xs text-neutral-400">搜索量: {item.search_volume || (item.volume as number) || '-'}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`text-xs font-semibold ${trend > 0 ? 'text-success-500' : 'text-danger-400'}`}>
                    {trend > 0 ? '↑' : '↓'} {Math.abs(trend)}%
                  </span>
                  <StatusBadge status={String(item.competition || item.difficulty || 'normal')} />
                </div>
              </div>
            );
          })}
        </div>
      );
    }

    if (activeTab === 'optimize' && optimizeData) {
      const od = optimizeData as SEOOptimizeData;
      return (
        <div className="p-4 space-y-4">
          {od.title && (
            <div>
              <p className="text-xs text-neutral-400 mb-1">优化标题</p>
              <p className="text-sm text-neutral-100">{od.title}</p>
            </div>
          )}
          {od.description && (
            <div>
              <p className="text-xs text-neutral-400 mb-1">优化描述</p>
              <p className="text-sm text-neutral-100">{od.description}</p>
            </div>
          )}
          {od.bullet_points && Array.isArray(od.bullet_points) && (
            <div>
              <p className="text-xs text-neutral-400 mb-1">卖点优化</p>
              <ul className="space-y-1">
                {od.bullet_points.slice(0, 5).map((bp, i) => (
                  <li key={i} className="text-sm text-neutral-200">• {typeof bp === 'string' ? bp : bp.text || bp.point}</li>
                ))}
              </ul>
            </div>
          )}
          {od.score !== undefined && (
            <div className="mt-3 pt-3 border-t border-neutral-800">
              <div className="flex justify-between text-sm"><span className="text-neutral-400">优化评分</span><span className="text-brand-400 font-semibold">{od.score}/100</span></div>
              <div className="w-full bg-neutral-700 rounded-full h-2 mt-2">
                <div className="h-2 rounded-full bg-brand-500" style={{ width: `${Math.min(100, od.score)}%` }} />
              </div>
            </div>
          )}
          {!od.title && !od.description && !od.bullet_points && (
            <pre className="text-xs text-neutral-400 whitespace-pre-wrap">{JSON.stringify(od, null, 2)}</pre>
          )}
        </div>
      );
    }

    if (activeTab === 'ranking' && rankingData) {
      return (
        <div className="divide-y divide-neutral-800">
          {(parseItems(rankingData as SEOParseable) as SEORankingItem[]).slice(0, 10).map((item, i) => {
            const change = item.change || 0;
            return (
              <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                <div>
                  <p className="text-sm font-medium text-neutral-100">{item.keyword || item.term || (item.query as string) || `关键词 ${i + 1}`}</p>
                  <p className="text-xs text-neutral-400">当前排名: #{item.rank || item.position || '-'}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`text-xs font-semibold ${change > 0 ? 'text-success-500' : change < 0 ? 'text-danger-400' : 'text-neutral-400'}`}>
                    {change > 0 ? '↑' : change < 0 ? '↓' : '→'} {Math.abs(change)}
                  </span>
                  <StatusBadge status={item.page || item.status || 'normal'} />
                </div>
              </div>
            );
          })}
        </div>
      );
    }

    return <EmptyState title="暂无数据" description="输入产品信息后开始分析" />;
  };

  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="关键词研究" value={keywordsData ? parseItems(keywordsData).length : 0} icon={Search} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="Listing优化" value={optimizeData ? 1 : 0} icon={FileText} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="排名追踪" value={rankingData ? parseItems(rankingData).length : 0} icon={TrendingUp} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="优化评分" value={optimizeData?.score ? `${optimizeData.score}` : '-'} icon={Target} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <Search size={16} className="text-info-400" />
            SEO顾问
          </h3>
        </div>
        <div className="p-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input type="text" value={productName} onChange={(e) => setProductName(e.target.value)} placeholder="产品名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
          <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">选择平台</option>
            <option value="amazon">Amazon</option>
            <option value="shopee">Shopee</option>
            <option value="tiktok">TikTok</option>
          </select>
          <select value={market} onChange={(e) => setMarket(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">选择市场</option>
            <option value="us">美国</option>
            <option value="eu">欧洲</option>
            <option value="sea">东南亚</option>
            <option value="jp">日本</option>
          </select>
        </div>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
          <div className="flex gap-2">
            {tabs.map((tab) => (
              <button key={tab.key} onClick={() => setActiveTab(tab.key)} className={`flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${activeTab === tab.key ? 'bg-brand-500/15 text-brand-400' : 'text-neutral-400 hover:text-neutral-200'}`}>
                <tab.icon size={14} /> {tab.label}
              </button>
            ))}
          </div>
          <button onClick={handleAnalyze} disabled={loading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
            {loading ? '分析中...' : '开始分析'}
          </button>
        </div>
        {renderContent()}
      </div>
    </motion.div>
  );
}
