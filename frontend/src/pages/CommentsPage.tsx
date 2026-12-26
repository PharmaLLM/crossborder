import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Plus, Sparkles, BrainCircuit, MessageSquare, AlertCircle, Download, Search } from 'lucide-react';
import { commentsAPI, eventsAPI, exportAPI } from '../services/api';
import { wsService } from '../services/websocket';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import StatCard from '../components/StatCard';
import { useAppStore } from '../store';
import type { Comment } from '../types';

type CommentWithStatus = Comment & { status?: string; user_name?: string; is_processed?: boolean };

export default function CommentsPage() {
  const { addToast } = useAppStore();
  const [comments, setComments] = useState<CommentWithStatus[]>([]);
  const [stats, setStats] = useState({ total_pending: 0, sentiment_distribution: {} as Record<string, number>, pending_ratio: 0 });
  const [filter, setFilter] = useState<'all' | 'pending' | 'processed'>('pending');
  const [search, setSearch] = useState('');
  const [_loading, setLoading] = useState(true);
  const [aiAnalyzing, setAiAnalyzing] = useState(false);
  const [aiAnalysisResults, setAiAnalysisResults] = useState<Record<string, { sentiment: string; ai_reply: string }>>({});
  const [scrapeStatus, setScrapeStatus] = useState<any>(null);
  const [showNewComment, setShowNewComment] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [newPlatform, setNewPlatform] = useState('amazon');
  const [_showAnalysis, setShowAnalysis] = useState<Record<string, boolean>>({});
  const [batchProgress, setBatchProgress] = useState<{ current: number; total: number } | null>(null);
  const [showExport, setShowExport] = useState(false);
  // F9: WS comment_new 防抖刷新计时器
  const refreshTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // F9: 提取数据加载函数,供初始加载和 WS 事件触发复用
  const fetchComments = async () => {
    const [c, triggers] = await Promise.all([
      commentsAPI.getAll().catch(() => []),
      eventsAPI.getTriggerStatus().catch(() => []),
    ]);
    const raw = Array.isArray(c) ? c : (c as { comments?: Comment[]; data?: Comment[] })?.comments || (c as { data?: Comment[] })?.data || [];
    const mapped = raw.map((x: Comment) => ({
      ...x,
      status: (x as { is_processed?: boolean }).is_processed ? 'processed' : 'pending',
      user_name: (x as { user_name?: string }).user_name || x.author || 'anonymous',
    }));
    setComments(mapped);
    const pending = mapped.filter((x: CommentWithStatus) => x.status === 'pending');
    const dist: Record<string, number> = {};
    mapped.forEach((x: CommentWithStatus) => { dist[x.sentiment] = (dist[x.sentiment] || 0) + 1; });
    setStats({ total_pending: pending.length, sentiment_distribution: dist, pending_ratio: mapped.length ? (pending.length / mapped.length) * 100 : 0 });
    setScrapeStatus(triggers);
    setLoading(false);
  };

  useEffect(() => {
    fetchComments().catch(() => { setLoading(false); });
  }, []);

  // F9: 监听 WebSocket comment_new 事件,带 1.5s 防抖刷新避免短时多次拉取
  useEffect(() => {
    const handleCommentNew = () => {
      if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = setTimeout(() => {
        fetchComments().catch(() => { /* silent */ });
      }, 1500);
    };
    wsService.on('comment_new', handleCommentNew);
    return () => {
      wsService.off('comment_new', handleCommentNew);
      if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current);
    };
  }, []);

  const handleAddComment = () => {
    if (!newContent.trim()) return;
    const newComment: CommentWithStatus = {
      id: Date.now().toString(),
      platform: newPlatform as any,
      content: newContent,
      user_name: 'manual',
      sentiment: 'neutral',
      status: 'pending',
      timestamp: new Date().toISOString(),
      replied: false,
      is_processed: false,
      author: 'manual',
      language: 'auto',
    };
    setComments(prev => [newComment, ...prev]);
    setNewContent('');
    setShowNewComment(false);
  };

  const handleAnalyzeComment = async (commentId: string) => {
    const comment = comments.find(c => c.id === commentId);
    if (!comment) return;
    try {
      const analysis = await commentsAPI.analyze({
        id: commentId,
        platform: comment.platform,
        content: comment.content,
        language: 'auto',
      });
      setAiAnalysisResults(prev => ({ ...prev, [commentId]: { sentiment: analysis.sentiment || '', ai_reply: analysis.suggested_reply || analysis.ai_reply || '' } }));
      setShowAnalysis(prev => ({ ...prev, [commentId]: true }));
      setComments(prev => prev.map(c => c.id === commentId ? { ...c, status: 'processed', is_processed: true } : c));
    } catch {
      setAiAnalysisResults(prev => ({ ...prev, [commentId]: { sentiment: 'neutral', ai_reply: 'AI 回复生成失败' } }));
    }
  };

  const handleAnalyzeAll = async () => {
    const pendingComments = comments.filter(c => c.status === 'pending').slice(0, 5);
    if (pendingComments.length === 0) {
      addToast({ type: 'info', title: '提示', message: '没有待分析的评论' });
      return;
    }
    setAiAnalyzing(true);
    setBatchProgress({ current: 0, total: pendingComments.length });
    for (let i = 0; i < pendingComments.length; i++) {
      await handleAnalyzeComment(pendingComments[i].id);
      setBatchProgress({ current: i + 1, total: pendingComments.length });
    }
    setAiAnalyzing(false);
    setBatchProgress(null);
  };

  const handleExport = async (format: string) => {
    setShowExport(false);
    try {
      const data = await exportAPI.reviews(format);
      const content = format === 'csv' ? data : JSON.stringify(data, null, 2);
      const blob = new Blob([content], { type: format === 'csv' ? 'text/csv' : 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `reviews.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      addToast({ type: 'action', title: '导出成功', message: `数据已导出为 ${format.toUpperCase()}` });
    } catch {
      addToast({ type: 'alert', title: '导出失败', message: '请稍后重试' });
    }
  };

  const filteredComments = comments
    .filter(c => filter === 'all' || c.status === filter)
    .filter(c => !search || c.content.toLowerCase().includes(search.toLowerCase()));

  const sentimentColors: Record<string, string> = {
    positive: 'text-success-400',
    negative: 'text-red-400',
    neutral: 'text-warning-400',
  };

  const getScrapeIcon = (triggerType: string) => {
    switch (triggerType) {
      case 'comment_scraper': return '💬';
      case 'review_monitor': return '⭐';
      case 'competitor_watch': return '🔍';
      default: return '📡';
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="待处理" value={stats.total_pending} icon={MessageSquare} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="待处理占比" value={`${stats.pending_ratio.toFixed(1)}%`} icon={AlertCircle} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="正面情绪" value={stats.sentiment_distribution.positive ?? 0} icon={Sparkles} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="负面情绪" value={stats.sentiment_distribution.negative ?? 0} icon={AlertCircle} color="text-red-400" bgColor="bg-red-500/15" />
      </div>

      {scrapeStatus && scrapeStatus.length > 0 && (
        <motion.div initial={{ opacity: 0, y: -5 }} animate={{ opacity: 1, y: 0 }} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-3">
          <div className="flex items-center gap-3 flex-wrap">
            <span className="text-xs text-neutral-400 font-medium">抓取调度器:</span>
            {scrapeStatus.map((trigger: any, idx: number) => (
              <div key={trigger.trigger_id || idx} className="flex items-center gap-1.5 text-xs">
                <span>{getScrapeIcon(trigger.trigger_type)}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-medium ${trigger.is_active ? 'bg-green-500/15 text-green-400' : 'bg-neutral-800 text-neutral-500'}`}>
                  {trigger.trigger_type} {trigger.is_active ? '● 运行中' : '○ 已停止'}
                </span>
              </div>
            ))}
          </div>
        </motion.div>
      )}

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <button onClick={() => setFilter('pending')} className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${filter === 'pending' ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'}`}>
            待处理
          </button>
          <button onClick={() => setFilter('all')} className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${filter === 'all' ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'}`}>
            全部
          </button>
          <button onClick={() => setFilter('processed')} className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${filter === 'processed' ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'}`}>
            已处理
          </button>
          <div className="flex items-center gap-1.5 bg-neutral-800 border border-neutral-700 rounded-lg px-2.5 py-1.5">
            <Search size={12} className="text-neutral-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="搜索评论..."
              className="w-32 bg-transparent text-xs text-neutral-200 focus:outline-none placeholder:text-neutral-500"
            />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <button onClick={() => setShowExport(!showExport)} className="flex items-center gap-1 px-3 py-1.5 bg-neutral-800 text-neutral-300 text-xs font-medium rounded-lg hover:bg-neutral-700 transition-colors">
              <Download size={14} /> 导出
            </button>
            {showExport && (
              <div className="absolute right-0 top-full mt-1 bg-neutral-800 border border-neutral-700 rounded-lg shadow-xl z-10 py-1 min-w-[100px]">
                <button onClick={() => handleExport('csv')} className="w-full px-3 py-1.5 text-xs text-neutral-300 hover:bg-neutral-700 text-left">CSV</button>
                <button onClick={() => handleExport('json')} className="w-full px-3 py-1.5 text-xs text-neutral-300 hover:bg-neutral-700 text-left">JSON</button>
              </div>
            )}
          </div>
          <button
            onClick={handleAnalyzeAll}
            disabled={aiAnalyzing}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-purple-500/15 text-purple-400 text-xs font-medium rounded-lg hover:bg-purple-500/25 disabled:opacity-50 transition-colors"
          >
            {aiAnalyzing ? (
              <>
                <div className="w-3 h-3 border-2 border-purple-400/30 border-t-purple-400 rounded-full animate-spin" />
                分析中...
              </>
            ) : (
              <>
                <BrainCircuit size={14} />
                AI 批量分析
              </>
            )}
          </button>
          <button onClick={() => setShowNewComment(!showNewComment)} className="flex items-center gap-1 px-3 py-1.5 bg-success-500/15 text-success-400 text-xs font-medium rounded-lg hover:bg-success-500/20 transition-colors">
            <Plus size={14} /> 手动添加
          </button>
        </div>
      </div>

      {showNewComment && (
        <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="flex gap-2 p-4 bg-neutral-800/50 rounded-lg">
          <select value={newPlatform} onChange={(e) => setNewPlatform(e.target.value)} className="px-3 py-2 text-xs border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-transparent">
            <option value="amazon">Amazon</option>
            <option value="shopee">Shopee</option>
            <option value="shopify">Shopify</option>
            <option value="tiktok">TikTok</option>
            <option value="temu">Temu</option>
            <option value="instagram">Instagram</option>
          </select>
          <input
            type="text"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            placeholder="输入评论内容..."
            className="flex-1 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
            onKeyDown={(e) => e.key === 'Enter' && handleAddComment()}
          />
          <button onClick={handleAddComment} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">添加</button>
        </motion.div>
      )}

      {filteredComments.length === 0 ? (
        <EmptyState title="暂无评论" description="等待自动抓取或手动添加评论" actionLabel="手动添加评论" onAction={() => setShowNewComment(true)} />
      ) : (
        <div className="space-y-3">
          {filteredComments.map((comment, index) => {
            const analysis = aiAnalysisResults[comment.id];
            return (
              <motion.div
                key={comment.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.03 }}
                className={`p-4 border rounded-lg transition-all duration-500 ${analysis ? 'border-purple-500/30 bg-purple-500/5' : 'border-neutral-800 hover:border-brand-500/30'}`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-sm font-medium text-neutral-100">{comment.user_name || 'anonymous'}</span>
                      <span className={`text-xs font-medium ${sentimentColors[comment.sentiment] || 'text-neutral-500'}`}>
                        {comment.sentiment === 'positive' ? '😊 正面' : comment.sentiment === 'negative' ? '😟 负面' : '😐 中性'}
                      </span>
                      <span className="text-xs text-neutral-500">{comment.platform}</span>
                    </div>
                    <p className="text-sm text-neutral-300 mb-2 line-clamp-2">{comment.content}</p>
                    {analysis && (
                      <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        className="mt-2 p-3 bg-purple-500/10 border border-purple-500/20 rounded-lg"
                      >
                        <p className="text-xs text-purple-300 font-medium mb-1 flex items-center gap-1">
                          <BrainCircuit size={12} />
                          AI 分析
                        </p>
                        <p className="text-xs text-neutral-300">{analysis.ai_reply}</p>
                      </motion.div>
                    )}
                  </div>
                  <StatusBadge status={comment.status === 'processed' ? 'processed' : 'pending'} />
                </div>
              </motion.div>
            );
          })}
        </div>
      )}

      {batchProgress && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="fixed bottom-4 right-4 bg-neutral-900 border border-neutral-700 rounded-lg p-4 shadow-xl z-50"
        >
          <p className="text-sm text-neutral-300 mb-2">
            正在分析评论 {batchProgress.current}/{batchProgress.total}
          </p>
          <div className="w-48 h-2 bg-neutral-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-brand-600 transition-all duration-300"
              style={{ width: `${(batchProgress.current / batchProgress.total) * 100}%` }}
            />
          </div>
        </motion.div>
      )}
    </div>
  );
}
