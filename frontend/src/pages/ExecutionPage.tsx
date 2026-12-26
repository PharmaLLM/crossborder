import { useState, useEffect, useCallback } from 'react';
import { Workflow, Play, CheckCircle, AlertCircle, Clock, XCircle, Loader2, ChevronDown, ChevronRight, FileText, Users, Brain, Sparkles, Send } from 'lucide-react';
import api from '../services/api';
import { Navigate, useSearchParams } from 'react-router-dom';
import { errorText, runLabels } from '../services/runs';
import { useInbox } from '../store/inbox';
import AgentRunsTab from '../components/AgentRunsTab';

interface WorkflowStep {
  id: string;
  name: string;
  agent: string;
  action: string;
  status: string;
  result: Record<string, unknown>;
  error: string;
}

interface WorkflowExecution {
  id: string;
  name: string;
  description: string;
  trigger: string;
  status: string;
  steps: WorkflowStep[];
  created_at: number;
  started_at: number;
  completed_at: number;
  error: string;
}

const statusIcon: Record<string, typeof Clock> = {
  running: Loader2, completed: CheckCircle, failed: XCircle,
  pending: Clock, waiting_approval: AlertCircle, cancelled: XCircle, paused: Clock, verification_required: AlertCircle,
};

const stepStatusIcon: Record<string, typeof CheckCircle> = {
  running: Loader2, completed: CheckCircle, failed: AlertCircle,
  pending: Clock, skipped: XCircle, waiting_approval: AlertCircle, verification_required: AlertCircle,
};

const statusColor: Record<string, string> = {
  running: 'text-info-400', completed: 'text-success-400', failed: 'text-danger-400',
  pending: 'text-neutral-500', waiting_approval: 'text-warning-400', cancelled: 'text-neutral-500', skipped: 'text-neutral-600',
  paused: 'text-neutral-500', verification_required: 'text-warning-400',
};

export default function ExecutionPage() {
  const [params] = useSearchParams();
  if (params.get('run')) return <Navigate to={`/tasks/${encodeURIComponent(params.get('run')!)}`} replace />;
  return <ExecutionPanel key={`${params.get('tab') || ''}:${params.get('execution') || ''}`} />;
}

function ExecutionPanel() {
  const [params] = useSearchParams();
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(params.get('execution'));
  const [workflows, setWorkflows] = useState<{ id: string; name: string; description: string }[]>([]);
  const [running, setRunning] = useState(false);
  const [actionError, setActionError] = useState('');
  const [activeTab, setActiveTab] = useState<'tasks' | 'workflows' | 'collaboration'>(params.get('tab') === 'workflows' ? 'workflows' : 'tasks');

  useEffect(() => {
    api.get('/workflows/definitions').then((r) => r.data?.data || r.data).then(setWorkflows).catch(e => setActionError(errorText(e)));
    const read = async () => {
      const response = await api.get('/workflows/executions');
      const list = response.data.data as WorkflowExecution[];
      const id = params.get('execution');
      if (id && !list.some(item => item.id === id)) {
        const detail = await api.get(`/workflows/executions/${encodeURIComponent(id)}`);
        list.unshift(detail.data.data);
      }
      return list;
    };
    let active = true, pending = false;
    const refresh = async () => {
      if (pending) return;
      pending = true;
      try { const list = await read(); if (active) { setExecutions(list); setActionError(''); } }
      catch (e) { if (active) setActionError(errorText(e)); }
      finally { pending = false; }
    };
    void refresh();
    const timer = setInterval(() => { if (!document.hidden) void refresh(); }, 15000);
    return () => { active = false; clearInterval(timer); };
  }, [params]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setActiveTab((prev) => prev === 'workflows' ? 'collaboration' : 'workflows');
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  const runWorkflow = async (id: string) => {
    setRunning(true); setActionError('');
    try {
      await api.post(`/workflows/automation/${id}/execute`);
      const res = await api.get('/workflows/executions');
      setExecutions(res.data?.data || res.data);
    } catch (error) {
      setActionError(String(error));
    } finally {
      setRunning(false);
    }
  };

  const approveStep = async (executionId: string, stepId: string, approved: boolean) => {
    setRunning(true); setActionError('');
    try {
      const result = await api.post(`/workflows/executions/${executionId}/approve`, { step_id: stepId, approved });
      if (result.data.success === false) throw new Error(result.data.error);
      const res = await api.get('/workflows/executions');
      setExecutions(res.data.data);
      void useInbox.getState().refresh();
    } catch (error) { setActionError(String(error)); }
    finally { setRunning(false); }
  };

  const resume = async (executionId: string) => {
    if (running) return;
    setRunning(true); setActionError('');
    try {
      const result = await api.post(`/workflows/executions/${executionId}/resume`);
      if (result.data.success === false) throw new Error(result.data.error);
      const detail = await api.get(`/workflows/executions/${executionId}`);
      setExecutions(items => items.map(item => item.id === executionId ? detail.data.data : item));
      void useInbox.getState().refresh();
    } catch (e) { setActionError(errorText(e)); }
    finally { setRunning(false); }
  };

  const formatTime = (ts: number) => {
    if (!ts) return '-';
    return new Date(ts * 1000).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  };

  const duration = (e: WorkflowExecution) => {
    if (!e.started_at) return '-';
    const end = e.completed_at || Date.now() / 1000;
    const sec = Math.round(end - e.started_at);
    if (sec < 60) return `${sec}s`;
    return `${Math.floor(sec / 60)}m ${sec % 60}s`;
  };

  return (
    <div className="flex flex-col min-h-[32rem] h-[calc(100dvh-8rem)]">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">自动化执行</h1>
          <p className="text-sm text-neutral-400 mt-1">跟踪任务、审阅补货提案与查看工作流结果</p>
        </div>
        <div className="flex items-center gap-1 bg-neutral-900 border border-neutral-800 rounded-lg p-0.5">
          <button onClick={() => setActiveTab('tasks')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${activeTab === 'tasks' ? 'bg-brand-600 text-white' : 'text-neutral-400 hover:text-neutral-300'}`}>
            <Clock size={14} className="inline mr-1" />任务
          </button>
          <button
            onClick={() => setActiveTab('workflows')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${activeTab === 'workflows' ? 'bg-brand-600 text-white' : 'text-neutral-400 hover:text-neutral-300'}`}
          >
            <Workflow size={14} className="inline mr-1" />工作流
          </button>
          <button
            onClick={() => setActiveTab('collaboration')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${activeTab === 'collaboration' ? 'bg-brand-600 text-white' : 'text-neutral-400 hover:text-neutral-300'}`}
          >
            <Brain size={14} className="inline mr-1" />协作结果
          </button>
        </div>
      </div>
      {actionError && <p role="alert" className="text-sm text-danger-400 mb-3">{actionError}</p>}

      {activeTab === 'tasks' ? <AgentRunsTab /> : activeTab === 'workflows' ? (
        <>
          <div className="mb-4">
            <h3 className="text-xs font-medium text-neutral-500 uppercase tracking-wider mb-2">可执行工作流</h3>
            <div className="grid grid-cols-1 gap-2">
              {workflows.map((w) => (
                <div key={w.id} className="flex items-center gap-3 px-4 py-3 bg-neutral-900 rounded-xl border border-neutral-800">
                  <div className="p-1.5 bg-brand-500/15 rounded-lg">
                    <Workflow size={16} className="text-brand-400" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-neutral-200">{w.name}</p>
                    <p className="text-xs text-neutral-500 truncate">{w.description}</p>
                  </div>
                  <button
                    onClick={() => runWorkflow(w.id)}
                    disabled={running}
                    className="flex items-center gap-2 px-3 py-1.5 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                    执行
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-auto pr-2">
            <h3 className="text-xs font-medium text-neutral-500 uppercase tracking-wider mb-2">执行历史</h3>
            {executions.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-12 text-neutral-500">
                <FileText size={32} className="mb-3 opacity-40" />
                <p className="text-sm">{actionError ? "执行记录暂不可用，请稍后重试" : "暂无执行记录"}</p>
              </div>
            ) : (
              <div className="space-y-2">
                {executions.map((e) => {
                  const isExpanded = expandedId === e.id;
                  const StatusIcon = statusIcon[e.status] || Clock;
                  return (
                    <div key={e.id} className="bg-neutral-900 rounded-xl border border-neutral-800 overflow-hidden">
                      <button
                        onClick={() => setExpandedId(isExpanded ? null : e.id)}
                        className="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-neutral-800/50 transition-colors"
                      >
                        <StatusIcon size={16} className={`${statusColor[e.status]} flex-shrink-0 ${e.status === 'running' ? 'animate-spin' : ''}`} />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-neutral-200 truncate">{e.name}</p>
                          <p className="text-xs text-neutral-500">{formatTime(e.created_at)} · {duration(e)}</p>
                        </div>
                        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                          e.status === 'completed' ? 'bg-success-500/15 text-success-400' :
                          e.status === 'failed' ? 'bg-danger-500/15 text-danger-400' :
                          e.status === 'running' ? 'bg-info-500/15 text-info-400' :
                          'bg-neutral-800 text-neutral-500'
                        }`}>
                          {runLabels[e.status] || e.status}
                        </span>
                        {isExpanded ? <ChevronDown size={16} className="text-neutral-600" /> : <ChevronRight size={16} className="text-neutral-600" />}
                      </button>
                      {isExpanded && (
                        <div className="px-4 pb-3 border-t border-neutral-800 pt-3 space-y-2">
                          <p className="text-xs text-neutral-400">{e.description}</p>
                          {e.status === 'paused' && <button disabled={running} onClick={() => void resume(e.id)} className="btn-secondary text-xs disabled:opacity-50">恢复查询步骤</button>}
                          {e.status === 'verification_required' && <p className="text-xs text-warning-300">执行回执尚未确认，请核对步骤记录与实际业务对象后处理。</p>}
                          {e.error && (
                            <div className="flex items-center gap-2 bg-danger-500/10 rounded-lg px-3 py-2 text-xs text-danger-400">
                              <AlertCircle size={14} /><span>{e.error}</span>
                            </div>
                          )}
                          {e.status === 'waiting_approval' && e.steps.filter((s) => s.status === 'waiting_approval').map((s) => (
                            <div key={s.id} className="flex items-center gap-2">
                              <span className="text-xs text-warning-400">{s.name} 待审批</span>
                              <button disabled={running} className="text-xs text-brand-400" onClick={() => void approveStep(e.id, s.id, true)}>批准并执行</button>
                              <button disabled={running} className="text-xs text-neutral-400" onClick={() => void approveStep(e.id, s.id, false)}>拒绝</button>
                            </div>
                          ))}
                          <div className="space-y-1.5">
                            <p className="text-[10px] font-medium text-neutral-600 uppercase tracking-wider">步骤</p>
                            {e.steps.map((s, i) => {
                              const StepIcon = stepStatusIcon[s.status] || Clock;
                              return (
                                <div key={s.id} className="flex items-center gap-2 text-xs">
                                  <span className="text-neutral-600 font-mono w-4">{i + 1}</span>
                                  <StepIcon size={14} className={`${statusColor[s.status]} flex-shrink-0 ${s.status === 'running' ? 'animate-spin' : ''}`} />
                                  <span className={`flex-1 ${s.status === 'skipped' ? 'text-neutral-600 line-through' : 'text-neutral-300'}`}>{s.name}</span>
                                  <span className="text-neutral-600 text-[10px]">{s.agent}</span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      ) : (
        <CollaborationTab />
      )}
    </div>
  );
}


function CollaborationTab() {
  const [input, setInput] = useState('');
  const [results, setResults] = useState<Array<{ id: string; input: string; summary: string; subtask_results: any[]; duration_ms: number; timestamp: number }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const submitCollaboration = useCallback(async () => {
    if (!input.trim() || loading) return;
    setLoading(true);
    setError('');

    const query = input.trim();
    setInput('');

    try {
      const res = await api.post('/collaboration/execute', { user_input: query });
      const data = res.data?.data || res.data;
      setResults((prev) => [{
        id: data.session_id || Date.now().toString(),
        input: query,
        summary: data.summary || '',
        subtask_results: data.subtask_results || [],
        duration_ms: data.duration_ms || 0,
        timestamp: Date.now(),
      }, ...prev]);
    } catch (e: any) {
      setError(e?.response?.data?.error || '协作请求失败');
    } finally {
      setLoading(false);
    }
  }, [input, loading]);

  return (
    <div className="flex flex-col flex-1">
      <div className="mb-4 flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submitCollaboration()}
          placeholder="输入复杂任务让多个 Agent 协作完成，例如：帮我全面分析蓝牙耳机的运营状况并给出改进建议"
          className="flex-1 px-4 py-2.5 bg-neutral-900 border border-neutral-800 rounded-xl text-sm text-neutral-200 placeholder-neutral-600 focus:outline-none focus:border-brand-500/50"
        />
        <button
          onClick={submitCollaboration}
          disabled={loading || !input.trim()}
          className="px-4 py-2.5 bg-brand-600 hover:bg-brand-500 text-white rounded-xl text-sm font-medium flex items-center gap-2 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {loading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
          执行
        </button>
      </div>

      {error && (
        <div className="mb-3 flex items-center gap-2 bg-danger-500/10 rounded-lg px-3 py-2 text-xs text-danger-400">
          <AlertCircle size={14} /><span>{error}</span>
        </div>
      )}

      <div className="flex-1 overflow-auto pr-2 space-y-3">
        {results.length === 0 && !loading ? (
          <div className="flex flex-col items-center justify-center py-16 text-neutral-500">
            <Users size={40} className="mb-4 opacity-30" />
            <p className="text-sm font-medium">多 Agent 协作</p>
            <p className="text-xs mt-1">输入复杂任务，Supervisor Agent 会将其分解并委派给多个专业 Agent 并行执行</p>
            <div className="mt-4 flex flex-wrap gap-2 justify-center">
              {['分析差评并优化广告策略', '检查库存并生成补货计划', '分析竞品并生成Listing优化建议'].map((hint) => (
                <button
                  key={hint}
                  onClick={() => setInput(hint)}
                  className="px-3 py-1.5 text-[10px] bg-neutral-800 rounded-lg text-neutral-400 hover:text-neutral-200 hover:bg-neutral-700 transition-colors"
                >
                  {hint}
                </button>
              ))}
            </div>
          </div>
        ) : (
          results.map((r) => (
            <div key={r.id} className="bg-neutral-900 rounded-xl border border-neutral-800 p-4">
              <div className="flex items-center gap-2 mb-2">
                <Sparkles size={14} className="text-brand-400" />
                <span className="text-xs text-neutral-500 font-medium truncate">"{r.input}"</span>
                <span className="text-[10px] text-neutral-600 ml-auto">{r.duration_ms.toFixed(0)}ms</span>
              </div>

              <p className="text-sm text-neutral-200 whitespace-pre-wrap mb-3">{r.summary}</p>

              {r.subtask_results.length > 0 && (
                <div className="space-y-1.5 border-t border-neutral-800 pt-3">
                  <p className="text-[10px] font-medium text-neutral-600 uppercase tracking-wider">子任务</p>
                  {r.subtask_results.map((st: any, i: number) => {
                    const StIcon = st.status === 'completed' ? CheckCircle : AlertCircle;
                    return (
                      <div key={st.id || i} className="flex items-start gap-2 text-xs">
                        <StIcon size={12} className={`mt-0.5 flex-shrink-0 ${st.status === 'completed' ? 'text-success-400' : 'text-danger-400'}`} />
                        <div className="flex-1 min-w-0">
                          <span className="text-neutral-300">{st.agent}: </span>
                          <span className="text-neutral-400">{st.description}</span>
                          {st.error && <span className="text-danger-400 ml-1">{st.error}</span>}
                          {st.result?.summary && (
                            <p className="text-neutral-500 text-[11px] mt-0.5 truncate">{String(st.result.summary).slice(0, 120)}</p>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
