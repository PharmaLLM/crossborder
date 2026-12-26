import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { BarChart2, MessageCircle, TrendingUp, FileText, Loader2, AlertTriangle } from 'lucide-react';
import { useAppStore } from '../store';
import { commentInsightAPI, commentsAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type {
  CommentInsightItem, SentimentData, KeywordsData, TrendsData, ReportData,
  KeywordItem, TrendItem, ReportItem,
} from '../types';

export default function CommentInsightPage() {
  const { addToast } = useAppStore();
  const [loading, setLoading] = useState(true);
  const [comments, setComments] = useState<CommentInsightItem[]>([]);
  const [sentimentData, setSentimentData] = useState<SentimentData | null>(null);
  const [keywordsData, setKeywordsData] = useState<KeywordsData | KeywordItem[] | null>(null);
  const [trendsData, setTrendsData] = useState<TrendsData | TrendItem[] | null>(null);
  const [reportData, setReportData] = useState<ReportData | null>(null);
  const [productId, setProductId] = useState('');
  const [dimension, setDimension] = useState('');
  const [activeTab, setActiveTab] = useState<'sentiment' | 'keywords' | 'trends' | 'report'>('sentiment');
  const [toolLoading, setToolLoading] = useState(false);

  const parseItems = (data: KeywordsData | TrendItem[] | KeywordItem[] | null | undefined): Array<KeywordItem | TrendItem> => {
    if (!data) return [];
    if (Array.isArray(data)) return data;
    if (data.keywords) return data.keywords;
    if (data.items) return data.items;
    return [];
  };

  useEffect(() => {
    const loadDashboard = async () => {
      try {
        const data = await commentsAPI.getAll().catch(() => []);
        const list: CommentInsightItem[] = Array.isArray(data)
          ? (data as CommentInsightItem[])
          : (data as { comments?: CommentInsightItem[]; data?: CommentInsightItem[] })?.comments
            || (data as { data?: CommentInsightItem[] })?.data
            || [];
        setComments(list);
      } catch {}
      setLoading(false);
    };
    loadDashboard();
  }, []);

  const totalComments = comments.length;
  const positiveCount = comments.filter((c) => c.sentiment === 'positive').length;
  const neutralCount = comments.filter((c) => c.sentiment === 'neutral').length;
  const negativeCount = comments.filter((c) => c.sentiment === 'negative').length;
  const recentNegative = comments
    .filter((c) => c.sentiment === 'negative')
    .slice(0, 5);

  const allKeywords: Array<string | KeywordItem> = comments.flatMap((c) => {
    if (c.keywords) return c.keywords;
    if (c.content) {
      return c.content.split(/[\s,，.。!！?？;；]+/).filter((w: string) => w.length > 2);
    }
    return [];
  });
  const keywordFreq: Record<string, number> = {};
  allKeywords.forEach((kw) => {
    const word = typeof kw === 'string' ? kw : kw.keyword || kw.word || '';
    if (word) keywordFreq[word] = (keywordFreq[word] || 0) + 1;
  });
  const topKeywords = Object.entries(keywordFreq)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 10);

  const handleAnalyze = () => {
    if (!productId.trim()) return;
    setToolLoading(true);
    const apiCall = activeTab === 'sentiment'
      ? commentInsightAPI.analyzeSentiment(productId, dimension)
      : activeTab === 'keywords'
      ? commentInsightAPI.extractKeywords(productId, '30d')
      : activeTab === 'trends'
      ? commentInsightAPI.detectTrends(productId, 'sentiment', '7d')
      : commentInsightAPI.generateReport(productId, dimension);

    apiCall.then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      if (activeTab === 'sentiment') setSentimentData(parsed as SentimentData);
      else if (activeTab === 'keywords') setKeywordsData(parsed as KeywordsData | KeywordItem[]);
      else if (activeTab === 'trends') setTrendsData(parsed as TrendsData | TrendItem[]);
      else setReportData(parsed as ReportData);
      setToolLoading(false);
      addToast({ type: 'action', title: '分析完成', message: `评论${activeTab === 'sentiment' ? '情感' : activeTab === 'keywords' ? '关键词' : activeTab === 'trends' ? '趋势' : '综合报告'}分析已生成` });
    }).catch(() => { setToolLoading(false); });
  };

  const tabs = [
    { key: 'sentiment' as const, label: '情感分析', icon: MessageCircle },
    { key: 'keywords' as const, label: '关键词提取', icon: BarChart2 },
    { key: 'trends' as const, label: '趋势检测', icon: TrendingUp },
    { key: 'report' as const, label: '综合报告', icon: FileText },
  ];

  const currentData: SentimentData | KeywordsData | KeywordItem[] | TrendsData | TrendItem[] | ReportData | null =
    activeTab === 'sentiment' ? sentimentData
    : activeTab === 'keywords' ? keywordsData
    : activeTab === 'trends' ? trendsData
    : reportData;

  const renderDeepContent = () => {
    if (!currentData) return <EmptyState title="暂无分析数据" description="输入产品ID后开始分析" />;

    if (activeTab === 'sentiment') {
      const sd = currentData as SentimentData;
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">正面评价</span><span className="text-success-500 font-semibold">{sd.positive || sd.positive_count || 0}%</span></div>
          <div className="w-full bg-neutral-700 rounded-full h-2"><div className="h-2 rounded-full bg-success-500" style={{ width: `${sd.positive || sd.positive_count || 0}%` }} /></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">中性评价</span><span className="text-neutral-300 font-semibold">{sd.neutral || sd.neutral_count || 0}%</span></div>
          <div className="w-full bg-neutral-700 rounded-full h-2"><div className="h-2 rounded-full bg-neutral-400" style={{ width: `${sd.neutral || sd.neutral_count || 0}%` }} /></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">负面评价</span><span className="text-danger-400 font-semibold">{sd.negative || sd.negative_count || 0}%</span></div>
          <div className="w-full bg-neutral-700 rounded-full h-2"><div className="h-2 rounded-full bg-danger-500" style={{ width: `${sd.negative || sd.negative_count || 0}%` }} /></div>
          {sd.summary && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{sd.summary}</p>}
        </div>
      );
    }

    if (activeTab === 'keywords') {
      const items = parseItems(currentData as KeywordsData | KeywordItem[]);
      return (
        <div className="divide-y divide-neutral-800">
          {items.slice(0, 10).map((item, i) => {
            const kw = item as KeywordItem;
            return (
              <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                <p className="text-sm font-medium text-neutral-100">{kw.keyword || kw.word || kw.name}</p>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-neutral-400">频次: {kw.count || kw.frequency || kw.score}</span>
                  <StatusBadge status={kw.sentiment || kw.category || 'neutral'} />
                </div>
              </div>
            );
          })}
        </div>
      );
    }

    if (activeTab === 'trends') {
      const items = parseItems(currentData as TrendsData | TrendItem[]);
      return (
        <div className="divide-y divide-neutral-800">
          {items.slice(0, 8).map((item, i) => {
            const tr = item as TrendItem;
            const change = tr.change || 0;
            return (
              <div key={i} className="p-3">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium text-neutral-100">{tr.trend || tr.topic || tr.name || `趋势 ${i + 1}`}</p>
                  <span className={`text-xs font-semibold ${change > 0 ? 'text-success-500' : 'text-danger-400'}`}>
                    {change > 0 ? '↑' : '↓'} {Math.abs(change)}%
                  </span>
                </div>
                {tr.description && <p className="text-xs text-neutral-400 mt-1">{tr.description}</p>}
              </div>
            );
          })}
        </div>
      );
    }

    const rd = currentData as ReportData;
    return (
      <div className="p-4 space-y-3">
        {rd.title && <h4 className="text-sm font-semibold text-neutral-200">{rd.title}</h4>}
        {rd.summary && <p className="text-sm text-neutral-300">{rd.summary}</p>}
        {rd.recommendations && Array.isArray(rd.recommendations) && (
          <div className="space-y-2 mt-3 pt-3 border-t border-neutral-800">
            <p className="text-xs font-medium text-neutral-400">建议</p>
            {rd.recommendations.map((rec: string | ReportItem, i: number) => (
              <p key={i} className="text-xs text-neutral-300">• {typeof rec === 'string' ? rec : rec.text || rec.action}</p>
            ))}
          </div>
        )}
        {!rd.title && !rd.summary && !rd.recommendations && (
          <pre className="text-xs text-neutral-400 whitespace-pre-wrap">{JSON.stringify(rd, null, 2)}</pre>
        )}
      </div>
    );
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
          <h2 className="text-lg font-semibold text-neutral-200">评论洞察</h2>
          <p className="text-xs text-neutral-500 mt-0.5">评论数据分析与情感监控</p>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="总评论数" value={totalComments} icon={MessageCircle} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="正面评论" value={positiveCount} icon={TrendingUp} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="中性评论" value={neutralCount} icon={BarChart2} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="负面评论" value={negativeCount} icon={AlertTriangle} color="text-danger-400" bgColor="bg-danger-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <BarChart2 size={16} className="text-info-400" />
            情感分布
          </h3>
        </div>
        <div className="p-4 space-y-4">
          <div>
            <div className="flex justify-between text-sm mb-1">
              <span className="text-neutral-400">正面</span>
              <span className="text-success-500 font-semibold">{totalComments > 0 ? ((positiveCount / totalComments) * 100).toFixed(1) : 0}%</span>
            </div>
            <div className="w-full bg-neutral-700 rounded-full h-3">
              <div className="h-3 rounded-full bg-success-500 transition-all" style={{ width: `${totalComments > 0 ? (positiveCount / totalComments) * 100 : 0}%` }} />
            </div>
          </div>
          <div>
            <div className="flex justify-between text-sm mb-1">
              <span className="text-neutral-400">中性</span>
              <span className="text-info-400 font-semibold">{totalComments > 0 ? ((neutralCount / totalComments) * 100).toFixed(1) : 0}%</span>
            </div>
            <div className="w-full bg-neutral-700 rounded-full h-3">
              <div className="h-3 rounded-full bg-info-400 transition-all" style={{ width: `${totalComments > 0 ? (neutralCount / totalComments) * 100 : 0}%` }} />
            </div>
          </div>
          <div>
            <div className="flex justify-between text-sm mb-1">
              <span className="text-neutral-400">负面</span>
              <span className="text-danger-400 font-semibold">{totalComments > 0 ? ((negativeCount / totalComments) * 100).toFixed(1) : 0}%</span>
            </div>
            <div className="w-full bg-neutral-700 rounded-full h-3">
              <div className="h-3 rounded-full bg-danger-500 transition-all" style={{ width: `${totalComments > 0 ? (negativeCount / totalComments) * 100 : 0}%` }} />
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <BarChart2 size={16} className="text-brand-400" />
              热门关键词 (Top 10)
            </h3>
          </div>
          {topKeywords.length === 0 ? (
            <EmptyState title="暂无关键词数据" description="评论数据加载后自动提取关键词" />
          ) : (
            <div className="p-4 flex flex-wrap gap-2">
              {topKeywords.map(([word, count], i) => {
                const maxCount = topKeywords[0]?.[1] || 1;
                const size = 0.75 + (count / maxCount) * 0.5;
                return (
                  <span
                    key={i}
                    className="px-3 py-1.5 bg-neutral-800 rounded-full text-neutral-200 hover:bg-brand-500/15 hover:text-brand-400 transition-colors cursor-default"
                    style={{ fontSize: `${size}rem` }}
                  >
                    {word} <span className="text-neutral-500 text-xs">({count})</span>
                  </span>
                );
              })}
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-danger-500/30">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <AlertTriangle size={16} className="text-danger-400" />
              负面评论预警
            </h3>
          </div>
          {recentNegative.length === 0 ? (
            <EmptyState title="暂无负面评论" description="系统运行正常" />
          ) : (
            <div className="divide-y divide-neutral-800">
              {recentNegative.map((c, i) => (
                <div key={i} className="p-3 border-l-2 border-danger-400">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs text-neutral-400">{c.author || c.platform || '未知用户'}</span>
                    <span className="text-xs text-neutral-500">{c.timestamp || ''}</span>
                  </div>
                  <p className="text-sm text-neutral-200 line-clamp-2">{c.content || '无内容'}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <MessageCircle size={16} className="text-brand-400" />
            深度分析
          </h3>
        </div>
        <div className="p-4 flex flex-col sm:flex-row gap-3">
          <input type="text" value={productId} onChange={(e) => setProductId(e.target.value)} placeholder="输入产品ID" className="flex-1 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
          <select value={dimension} onChange={(e) => setDimension(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">选择分析维度</option>
            <option value="quality">产品质量</option>
            <option value="service">服务体验</option>
            <option value="logistics">物流配送</option>
            <option value="price">价格感知</option>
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
          <button onClick={handleAnalyze} disabled={toolLoading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
            {toolLoading ? '分析中...' : '开始分析'}
          </button>
        </div>
        {renderDeepContent()}
      </div>
    </motion.div>
  );
}
