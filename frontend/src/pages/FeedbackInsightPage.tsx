import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  Lightbulb, Sparkles, ThumbsUp, ThumbsDown, Check, X, Loader2, RefreshCw, Bot, DatabaseZap, CircleOff, OctagonX, TrendingDown,
} from 'lucide-react';
import { feedbackAPI, agentsAPI } from '../services/api';
import { useAppStore } from '../store';
import type { FeedbackInsight, FeedbackStats, FeedbackType } from '../types';

const TIME_RANGES = [
  { label: '7 天', value: 7 },
  { label: '30 天', value: 30 },
  { label: '90 天', value: 90 },
];

const FEEDBACK_TYPE_CONFIG: Record<FeedbackType, { icon: typeof ThumbsUp; label: string; color: string }> = {
  thumbs_up: { icon: ThumbsUp, label: '赞', color: 'text-green-400 bg-green-500/15' },
  thumbs_down: { icon: ThumbsDown, label: '踩', color: 'text-red-400 bg-red-500/15' },
  adopted: { icon: Check, label: '采纳', color: 'text-brand-400 bg-brand-500/15' },
  rejected: { icon: X, label: '拒绝', color: 'text-orange-400 bg-orange-500/15' },
  data_incorrect: { icon: DatabaseZap, label: '数据不对', color: 'text-red-400 bg-red-500/15' },
  not_applicable: { icon: CircleOff, label: '不适用', color: 'text-orange-400 bg-orange-500/15' },
  execution_failed: { icon: OctagonX, label: '执行失败', color: 'text-red-400 bg-red-500/15' },
  outcome_poor: { icon: TrendingDown, label: '效果不佳', color: 'text-warning-400 bg-warning-500/15' },
};

export default function FeedbackInsightPage() {
  const [agents, setAgents] = useState<string[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('');
  const [days, setDays] = useState(7);
  const [stats, setStats] = useState<FeedbackStats | null>(null);
  const [insight, setInsight] = useState<FeedbackInsight | null>(null);
  const [recentFeedback, setRecentFeedback] = useState<Array<{ agent_name: string; feedback_type: FeedbackType; comment: string; agent_summary: string; created_at: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [aggregating, setAggregating] = useState(false);
  const addToast = useAppStore((s) => s.addToast);

  // 加载 Agent 列表
  useEffect(() => {
    const loadAgents = async () => {
      try {
        const res = await agentsAPI.getAll();
        const data = Array.isArray(res) ? res : (res as { agents?: Array<{ name: string }> })?.agents || [];
        const names = data.map((a) => a.name).filter(Boolean);
        setAgents(names);
        if (names.length > 0 && !selectedAgent) setSelectedAgent(names[0]);
      } catch (err) {
        console.error('Failed to load agents:', err);
      } finally {
        setLoading(false);
      }
    };
    loadAgents();
  }, []);

  // 加载统计数据
  const fetchStats = useCallback(async () => {
    if (!selectedAgent) return;
    try {
      const res = await feedbackAPI.getStats(selectedAgent, days);
      const data = (res as { success?: boolean; data?: FeedbackStats | FeedbackStats[] })?.data;
      if (data) {
        // 后端可能返回单个对象或数组,统一处理
        const stat = Array.isArray(data) ? data[0] : data;
        setStats(stat || null);
      } else {
        // 后端可能直接返回数组或对象
        setStats(Array.isArray(res) ? res[0] : (res as unknown as FeedbackStats));
      }
    } catch (err) {
      console.error('Failed to load stats:', err);
      setStats(null);
    }
  }, [selectedAgent, days]);

  useEffect(() => {
    if (selectedAgent) {
      fetchStats();
      // 同时加载最近反馈明细(复用 stats 接口或单独接口,这里简化用 stats)
      setRecentFeedback([]);
    }
  }, [selectedAgent, days, fetchStats]);

  // F8: 生成改进建议 — 调用 aggregate 接口触发 LLM 聚合分析
  const handleAggregate = async () => {
    if (!selectedAgent) return;
    setAggregating(true);
    setInsight(null);
    try {
      const res = await feedbackAPI.aggregate(selectedAgent, days);
      const data = (res as { success?: boolean; data?: FeedbackInsight; error?: string })?.data;
      if (data) {
        setInsight(data);
        addToast({
          type: 'action',
          title: '改进建议已生成',
          message: `为 ${selectedAgent} 分析了 ${data.total_feedback} 条反馈`,
        });
      } else {
        addToast({
          type: 'alert',
          title: '生成失败',
          message: (res as { error?: string })?.error || '反馈数据不足或分析失败',
        });
      }
    } catch (err) {
      console.error('Aggregate failed:', err);
      addToast({ type: 'alert', title: '生成失败', message: '网络错误,请稍后重试' });
    } finally {
      setAggregating(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        <div className="grid grid-cols-4 gap-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-20 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const adoptionRate = stats && stats.total > 0 ? ((stats.adopted / stats.total) * 100).toFixed(1) : '0.0';
  const rejectionRate = stats && stats.total > 0 ? ((stats.rejected / stats.total) * 100).toFixed(1) : '0.0';
  const thumbsRatio = stats && stats.thumbs_down > 0
    ? (stats.thumbs_up / stats.thumbs_down).toFixed(2)
    : stats?.thumbs_up ? '∞' : '0.00';

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">反馈洞察</h1>
          <p className="text-sm text-neutral-400 mt-1">Continuous Learning 闭环 — 聚合反馈生成 Agent 改进建议</p>
        </div>
      </div>

      {/* 控制栏 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-neutral-400 mb-1 block">Agent</label>
            <select
              value={selectedAgent}
              onChange={(e) => setSelectedAgent(e.target.value)}
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            >
              {agents.map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-neutral-400 mb-1 block">时间范围</label>
            <div className="flex gap-1">
              {TIME_RANGES.map((r) => (
                <button
                  key={r.value}
                  onClick={() => setDays(r.value)}
                  className={`px-3 py-2 text-xs font-medium rounded-lg transition-colors ${
                    days === r.value
                      ? 'bg-brand-500 text-white'
                      : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
          </div>
          <button
            onClick={handleAggregate}
            disabled={!selectedAgent || aggregating}
            className="flex items-center gap-2 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {aggregating ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
            生成改进建议
          </button>
          <button
            onClick={fetchStats}
            className="p-2 bg-neutral-800 rounded-lg hover:bg-neutral-700 transition-colors"
            aria-label="刷新统计"
          >
            <RefreshCw size={14} className="text-neutral-400" />
          </button>
        </div>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">总反馈数</p>
            <Bot size={14} className="text-brand-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">{stats?.total ?? 0}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">赞/踩比</p>
            <ThumbsUp size={14} className="text-green-400" />
          </div>
          <p className="text-lg font-semibold text-green-400 mt-1">{thumbsRatio}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">采纳率</p>
            <Check size={14} className="text-brand-400" />
          </div>
          <p className="text-lg font-semibold text-brand-400 mt-1">{adoptionRate}%</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">拒绝率</p>
            <X size={14} className="text-orange-400" />
          </div>
          <p className="text-lg font-semibold text-orange-400 mt-1">{rejectionRate}%</p>
        </div>
      </div>

      {/* 改进建议 */}
      {insight && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-4"
        >
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Lightbulb size={16} className="text-warning-400" />
              <h3 className="text-sm font-semibold text-neutral-200">改进建议报告</h3>
              <span className="ml-auto text-[10px] text-neutral-500">
                分析周期: {insight.analysis_period_days} 天 · 样本: {insight.total_feedback} 条
              </span>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              {/* 优势 */}
              <div className="p-3 bg-green-500/5 border border-green-500/20 rounded-lg">
                <div className="flex items-center gap-1.5 mb-2">
                  <ThumbsUp size={12} className="text-green-400" />
                  <h4 className="text-xs font-semibold text-green-400">优势</h4>
                </div>
                {insight.strengths.length > 0 ? (
                  <ul className="space-y-1.5">
                    {insight.strengths.map((s, i) => (
                      <li key={i} className="text-xs text-neutral-300 flex gap-1.5">
                        <span className="text-green-400 flex-shrink-0">•</span>
                        <span>{s}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-neutral-500">暂无明显优势</p>
                )}
              </div>
              {/* 不足 */}
              <div className="p-3 bg-red-500/5 border border-red-500/20 rounded-lg">
                <div className="flex items-center gap-1.5 mb-2">
                  <ThumbsDown size={12} className="text-red-400" />
                  <h4 className="text-xs font-semibold text-red-400">不足</h4>
                </div>
                {insight.weaknesses.length > 0 ? (
                  <ul className="space-y-1.5">
                    {insight.weaknesses.map((w, i) => (
                      <li key={i} className="text-xs text-neutral-300 flex gap-1.5">
                        <span className="text-red-400 flex-shrink-0">•</span>
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-neutral-500">暂无明显不足</p>
                )}
              </div>
              {/* 建议 */}
              <div className="p-3 bg-brand-500/5 border border-brand-500/20 rounded-lg">
                <div className="flex items-center gap-1.5 mb-2">
                  <Sparkles size={12} className="text-brand-400" />
                  <h4 className="text-xs font-semibold text-brand-400">改进建议</h4>
                </div>
                {insight.suggestions.length > 0 ? (
                  <ul className="space-y-1.5">
                    {insight.suggestions.map((s, i) => (
                      <li key={i} className="text-xs text-neutral-300 flex gap-1.5">
                        <span className="text-brand-400 flex-shrink-0">{i + 1}.</span>
                        <span>{s}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-neutral-500">暂无改进建议</p>
                )}
              </div>
            </div>
          </div>
        </motion.div>
      )}

      {/* 反馈明细 */}
      {recentFeedback.length > 0 && (
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <h3 className="text-sm font-semibold text-neutral-200 mb-3">反馈明细</h3>
          <div className="space-y-2">
            {recentFeedback.slice(0, 20).map((fb, idx) => {
              const cfg = FEEDBACK_TYPE_CONFIG[fb.feedback_type];
              const Icon = cfg.icon;
              return (
                <div key={idx} className="flex items-start gap-3 p-2 bg-neutral-800/50 rounded-lg">
                  <div className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium ${cfg.color}`}>
                    <Icon size={10} />
                    {cfg.label}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-xs text-neutral-300 truncate">{fb.agent_summary.slice(0, 80)}</p>
                    {fb.comment && (
                      <p className="text-[10px] text-neutral-500 mt-0.5">评论: {fb.comment}</p>
                    )}
                  </div>
                  <span className="text-[10px] text-neutral-600 flex-shrink-0">
                    {new Date(fb.created_at).toLocaleDateString()}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 空状态 */}
      {!insight && !aggregating && (
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-12 text-center">
          <Lightbulb size={40} className="text-neutral-700 mx-auto mb-3" />
          <p className="text-sm text-neutral-400">点击"生成改进建议"开始 LLM 聚合分析</p>
          <p className="text-xs text-neutral-600 mt-1">
            系统将基于 {days} 天内 {selectedAgent || '该 Agent'} 的所有反馈,生成优势/不足/改进建议报告
          </p>
        </div>
      )}
    </div>
  );
}
