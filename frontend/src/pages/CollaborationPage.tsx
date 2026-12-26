import { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Users, Sparkles, CheckCircle, XCircle, Clock, Loader2, ArrowRight,
  Zap, MessageSquare, TrendingUp, Package, Video, Shield, Bot,
  RefreshCw, ClipboardList, MinusCircle, ChevronDown,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { collaborationAPI } from '../services/api';
import type { CollaborationSession } from '../types';

const agentIconMap: Record<string, typeof Bot> = {
  customer_service: MessageSquare,
  marketing: Zap,
  content: Video,
  supply_chain: Package,
  analytics: TrendingUp,
  general: Bot,
  guardrails: Shield,
};

export default function CollaborationPage() {
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CollaborationSession | null>(null);
  const [history, setHistory] = useState<CollaborationSession[]>([]);
  // F4: 折叠面板状态
  const [showReplanHistory, setShowReplanHistory] = useState(false);
  const [showBlackboard, setShowBlackboard] = useState(false);
  // 用于在组件卸载或重新发起协作时取消未完成的请求
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const handleExecute = async () => {
    if (!input.trim()) return;
    // 取消上一次未完成的协作请求
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    try {
      const res = await collaborationAPI.execute(input, '', controller);
      if (controller.signal.aborted) return;
      if (res.success) {
        const session: CollaborationSession = res.data;
        setResult(session);
        setHistory((prev) => [session, ...prev]);
      }
    } catch (error: unknown) {
      const err = error as { name?: string };
      if (controller.signal.aborted || err?.name === 'CanceledError') return;
      console.error('Collaboration failed:', error);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-neutral-100">多 Agent 协作</h1>
        <p className="text-sm text-neutral-400 mt-1">Supervisor Agent 将复杂任务分解并委派给多个专业 Agent 并行执行</p>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="描述复杂任务，例如：分析竞品差评趋势并优化广告策略..."
            className="flex-1 px-4 py-3 bg-neutral-800 border border-neutral-700 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-500/30 text-sm"
            onKeyDown={(e) => e.key === 'Enter' && handleExecute()}
          />
          <button
            onClick={handleExecute}
            disabled={!input.trim() || loading}
            className="px-6 py-3 bg-brand-500 text-white text-sm font-medium rounded-xl hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            {loading ? (
              <>
                <Loader2 size={16} className="animate-spin" />
                执行中...
              </>
            ) : (
              <>
                <Sparkles size={16} />
                发起协作
              </>
            )}
          </button>
        </div>
      </div>

      {result && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-6"
        >
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-brand-500/15 rounded-xl">
              <Users size={20} className="text-brand-400" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-neutral-200">协作结果</h3>
              <p className="text-xs text-neutral-500">耗时: {Math.round(result.duration_ms)}ms · 会话ID: {result.session_id}</p>
            </div>
          </div>

          <div className="text-sm text-neutral-300 mb-4 prose prose-invert prose-sm max-w-none prose-headings:text-neutral-100 prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0.5 prose-pre:bg-neutral-900 prose-pre:border prose-pre:border-neutral-700 prose-code:text-brand-400 prose-code:before:content-[''] prose-code:after:content-[''] prose-strong:text-neutral-100 prose-table:text-xs prose-th:bg-neutral-900 prose-th:px-2 prose-th:py-1 prose-td:px-2 prose-td:py-1 prose-td:border-neutral-700 prose-th:border-neutral-700 prose-tr:border-neutral-700">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.summary || ''}</ReactMarkdown>
          </div>

          {/* F4: Replan 历史时间线(A2 对接) */}
          {result.replan_history && result.replan_history.length > 0 && (
            <div className="mb-4">
              <button
                onClick={() => setShowReplanHistory(!showReplanHistory)}
                className="flex items-center gap-2 w-full text-left p-2 bg-orange-500/10 border border-orange-500/30 rounded-lg hover:bg-orange-500/15 transition-colors"
              >
                <RefreshCw size={14} className="text-orange-400" />
                <span className="text-xs font-semibold text-orange-300">
                  重规划历史 ({result.replan_history.length} 次)
                </span>
                <ChevronDown
                  size={14}
                  className={`text-orange-400 ml-auto transition-transform ${showReplanHistory ? 'rotate-180' : ''}`}
                />
              </button>
              <AnimatePresence>
                {showReplanHistory && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    className="overflow-hidden"
                  >
                    <div className="mt-2 space-y-2 pl-3 border-l-2 border-orange-500/30">
                      {result.replan_history.map((entry, idx) => (
                        <div key={idx} className="pl-3 py-2 bg-orange-500/5 rounded-r-lg">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="text-[10px] font-mono text-orange-400 bg-orange-500/10 px-1.5 py-0.5 rounded">
                              Batch #{entry.trigger_batch}
                            </span>
                            {entry.replan_attempt > 0 && (
                              <span className="text-[10px] text-orange-300">
                                第 {entry.replan_attempt} 次重规划
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-neutral-300 mb-1">{entry.reason}</p>
                          {entry.failed_tasks.length > 0 && (
                            <p className="text-[10px] text-red-400">
                              失败任务: {entry.failed_tasks.join(', ')}
                            </p>
                          )}
                          {entry.unexpected_tasks.length > 0 && (
                            <p className="text-[10px] text-yellow-400 mt-0.5">
                              新增任务: {entry.unexpected_tasks.join(', ')}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          )}

          {result.subtask_results && result.subtask_results.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">子任务执行详情</h4>
              {result.subtask_results.map((st, i) => {
                const Icon = agentIconMap[st.agent] || Bot;
                return (
                  <motion.div
                    key={st.id}
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.1 }}
                    className={`flex items-start gap-3 p-3 bg-neutral-800/50 rounded-lg ${
                      st.status === 'skipped' ? 'opacity-50' : ''
                    }`}
                  >
                    <div className="p-1.5 bg-neutral-800 rounded text-neutral-400 flex-shrink-0">
                      <Icon size={16} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="text-sm text-neutral-200">{st.description}</p>
                        {st.replan_count > 0 && (
                          <span className="flex items-center gap-0.5 text-[10px] text-orange-400 bg-orange-500/10 px-1.5 py-0.5 rounded-full">
                            <RefreshCw size={9} />
                            重规划 {st.replan_count}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-neutral-500 mt-0.5">Agent: {st.agent}</p>
                      {st.expected_outcome && (
                        <p className="text-[11px] text-neutral-400 mt-1 italic">
                          期望产出: {st.expected_outcome}
                        </p>
                      )}
                      {st.error && st.status === 'failed' && (
                        <p className="text-[11px] text-red-400 mt-1 font-mono">{st.error}</p>
                      )}
                    </div>
                    <div className="flex-shrink-0 mt-0.5">
                      {st.status === 'completed' ? (
                        <CheckCircle size={18} className="text-green-400" />
                      ) : st.status === 'failed' ? (
                        <XCircle size={18} className="text-red-400" />
                      ) : st.status === 'skipped' ? (
                        <MinusCircle size={18} className="text-neutral-500" />
                      ) : (
                        <Clock size={18} className="text-yellow-400" />
                      )}
                    </div>
                  </motion.div>
                );
              })}
            </div>
          )}

          {/* F4: Blackboard 快照(可选展开) */}
          {result.blackboard_snapshot && Object.keys(result.blackboard_snapshot).length > 0 && (
            <div className="mt-4">
              <button
                onClick={() => setShowBlackboard(!showBlackboard)}
                className="flex items-center gap-2 w-full text-left p-2 bg-neutral-800/50 border border-neutral-700 rounded-lg hover:bg-neutral-800 transition-colors"
              >
                <ClipboardList size={14} className="text-neutral-400" />
                <span className="text-xs font-semibold text-neutral-300">黑板快照</span>
                <ChevronDown
                  size={14}
                  className={`text-neutral-500 ml-auto transition-transform ${showBlackboard ? 'rotate-180' : ''}`}
                />
              </button>
              <AnimatePresence>
                {showBlackboard && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    className="overflow-hidden"
                  >
                    <pre className="mt-2 p-3 bg-neutral-900 border border-neutral-800 rounded-lg text-[11px] text-neutral-400 overflow-x-auto max-h-80 overflow-y-auto">
                      {JSON.stringify(result.blackboard_snapshot, null, 2)}
                    </pre>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          )}
        </motion.div>
      )}

      {history.length > 0 && (
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <h3 className="text-sm font-semibold text-neutral-200 mb-3">协作历史</h3>
          <div className="space-y-2">
            {history.map((h, idx) => (
              <div key={idx} className="flex items-center justify-between p-3 bg-neutral-800/30 rounded-lg">
                <div className="flex-1 min-w-0">
                  <p className="text-xs text-neutral-300 truncate">{h.summary}</p>
                  <p className="text-[10px] text-neutral-500 mt-0.5">{h.subtask_results?.length || 0} 个子任务 · {Math.round(h.duration_ms)}ms</p>
                </div>
                <ArrowRight size={14} className="text-neutral-600 ml-3" />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
