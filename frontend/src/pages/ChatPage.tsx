import { useState, useEffect, useRef, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Send, Bot, Zap, ArrowRight, Brain, Sparkles, StopCircle, Loader2, Bell, Workflow } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { agentsAPI, workflowsAPI, demoAPI, agentWorkAPI } from '../services/api';
import { streamChat, AgentActionPayload } from '../services/stream';
import FeedbackButtons from '../components/FeedbackButtons';
import ActionCard from '../components/ActionCard';
import DataCard from '../components/DataCard';
import type { FeedbackType } from '../types';
import { Link } from 'react-router-dom';
import { runsAPI, errorText, runLabels, type AgentRun } from '../services/runs';
import { ChatRequest, type CancelState } from '../services/chatRequest';
import { wsService } from '../services/websocket';

interface Message {
  id: string;
  type: 'user' | 'ai' | 'system' | 'agent-switch';
  text: string;
  timestamp: Date;
  agent?: string;
  intent?: string;
  suggestions?: string[];
  actions?: AgentActionPayload[];
  dataCards?: unknown[];
  isStreaming?: boolean;
  feedbackGiven?: FeedbackType;
  runId?: string;
}

const agentConfig: Record<string, { icon: typeof Bot; color: string; bg: string; label: string }> = {
  customer_service: { icon: Bot, color: 'text-brand-400', bg: 'bg-brand-500/15', label: '智能客服' },
  marketing: { icon: Zap, color: 'text-warning-400', bg: 'bg-warning-500/15', label: '营销优化' },
  content: { icon: Sparkles, color: 'text-pink-400', bg: 'bg-pink-500/15', label: '内容创作' },
  supply_chain: { icon: Bot, color: 'text-purple-400', bg: 'bg-purple-500/15', label: '供应链' },
  analytics: { icon: Brain, color: 'text-info-400', bg: 'bg-info-500/15', label: '数据分析' },
  general: { icon: Bot, color: 'text-neutral-400', bg: 'bg-neutral-500/15', label: '通用助手' },
};

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([
    { id: 'welcome', type: 'system', text: '你好！我是跨境电商 AI 助手。我可以帮你分析评论、优化广告、管理供应链等。', timestamp: new Date() },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [thinkingMsg, setThinkingMsg] = useState('');
  const [routingInfo, setRoutingInfo] = useState<{ target: string; intent: string; memory_boosted?: boolean } | null>(null);
  const [currentAgent, setCurrentAgent] = useState<string>('general');
  const [sessionId] = useState(() => sessionStorage.getItem('agent_session_id') || crypto.randomUUID());
  const [workItems, setWorkItems] = useState<Array<{ id: string; status: string; input: string; updated_at: string; manual_proof?: string }>>([]);
  const [agentsError, setAgentsError] = useState('');
  const [agentsLoaded, setAgentsLoaded] = useState(false);
  const [agents, setAgents] = useState<Record<string, unknown>[]>([]);
  const [activeSuggestions] = useState<string[]>([
    '分析一下昨天的评论趋势',
    '优化我的广告策略',
    '检查库存状态',
  ]);

  // B: 对话内快捷工作流入口 — 复用既有 WorkflowEngine 能力, 让对话能触发并回显工作流结果
  const [quickWorkflows] = useState<{ id: string; label: string }[]>([
    { id: 'ad_optimize', label: '广告优化工作流' },
    { id: 'comment_insight', label: '评论洞察工作流' },
    { id: 'inventory_forecast', label: '库存预测工作流' },
    { id: 'supply_chain_diagnosis', label: '供应链诊断工作流' },
  ]);
  const [runningWorkflow, setRunningWorkflow] = useState(false);

  // 演示工具:注入示例数据 / 立即触发主动扫描, 让 A/B/C 三类能力"开箱可见"
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoMsg, setDemoMsg] = useState('');

  const runDemo = useCallback(async (kind: 'seed' | 'scan') => {
    if (demoBusy) return;
    setDemoBusy(true);
    setDemoMsg(kind === 'seed' ? '正在注入演示数据…' : '正在触发主动扫描…');
    try {
      const res = kind === 'seed' ? await demoAPI.seed() : await demoAPI.scan();
      setDemoMsg(res?.message || (kind === 'seed' ? '演示数据已注入。' : '主动扫描已完成。'));
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setDemoMsg(`操作失败: ${detail || '请确认后端已启动 /demo 接口'}`);
    } finally {
      setDemoBusy(false);
    }
  }, [demoBusy]);

  // 首屏能力引导示例提问, 直接触发三类能力的典型场景
  const guidePrompts = [
    { label: '📉 优化低 ROAS 广告', prompt: '帮我分析并优化 ROAS 偏低的广告活动' },
    { label: '📦 检查库存预警', prompt: '检查库存状态, 哪些 SKU 需要补货' },
    { label: '🕵️ 竞品价格分析', prompt: '分析一下主要竞品的价格与评分' },
    { label: '💰 定价利润诊断', prompt: '诊断哪些产品利润率偏低, 给定价建议' },
  ];

  // C: 主动预警 — 经 WebSocket 订阅 ProactiveService 周期推送的结构化预警
  const [proactiveAlerts, setProactiveAlerts] = useState<Array<{ id: string; level: string; category: string; title: string; detail: string; metric?: number }>>([]);

  const requestRef = useRef<ChatRequest | null>(null);
  const [cancelState, setCancelState] = useState<CancelState>('idle');
  const [cancelError, setCancelError] = useState('');
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState('');
  const [historyMore, setHistoryMore] = useState(false);
  const historyOffset = useRef(0);
  const mergeHistory = useCallback((runs: AgentRun[]) => {
    setMessages(prev => {
      const known = new Set(prev.map(message => message.runId).filter(Boolean));
      const restored: Message[] = runs.filter(run => !known.has(run.id) && run.mode === 'chat').flatMap(run => [
        { id: `${run.id}:user`, type: 'user' as const, text: run.prompt, timestamp: new Date(run.created_at * 1000), runId: run.id },
        { id: `${run.id}:assistant`, type: 'ai' as const, timestamp: new Date(run.created_at * 1000 + 1), runId: run.id,
          text: run.result.summary || run.error || `任务${runLabels[run.status] || run.status}，可在任务详情中继续查看。`,
          suggestions: run.result.suggestions },
      ]);
      return [...prev, ...restored].sort((a, b) => a.id === 'welcome' ? -1 : b.id === 'welcome' ? 1 : a.timestamp.getTime() - b.timestamp.getTime());
    });
  }, []);
  const readHistory = useCallback(async () => {
    setHistoryLoading(true); setHistoryError('');
    try {
      const result = await runsAPI.list({ session_id: sessionId, limit: 50, offset: historyOffset.current });
      mergeHistory(result.data); historyOffset.current += result.data.length;
      setHistoryMore(historyOffset.current < result.total);
    } catch (e) { setHistoryError(errorText(e)); }
    finally { setHistoryLoading(false); }
  }, [sessionId, mergeHistory]);
  useEffect(() => {
    sessionStorage.setItem('agent_session_id', sessionId);
    agentWorkAPI.list(sessionId).then(res => setWorkItems(res.data || [])).catch(() => {});
    const controller = new AbortController();
    runsAPI.list({ session_id: sessionId, limit: 50 }, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      mergeHistory(result.data); historyOffset.current = result.data.length;
      setHistoryMore(result.data.length < result.total); setHistoryError('');
    }).catch(e => { if (!controller.signal.aborted) setHistoryError(errorText(e)); })
      .finally(() => { if (!controller.signal.aborted) setHistoryLoading(false); });
    return () => controller.abort();
  }, [sessionId, mergeHistory]);
  useEffect(() => {
    const onUpdate = (payload: Record<string, unknown>) => {
      if (payload.module !== 'proactive_alerts') return;
      const alerts = (payload.data as { alerts?: Array<Record<string, unknown>> })?.alerts || [];
      setProactiveAlerts(prev => [...alerts.map((a, i) => ({ id: `${Date.now()}-${i}`, ...a } as never)), ...prev].slice(0, 10));
    };
    wsService.on('data_update', onUpdate);
    return () => wsService.off('data_update', onUpdate);
  }, []);
  useEffect(() => () => { requestRef.current?.disconnect(); requestRef.current = null; }, []);

  useEffect(() => {
    agentsAPI.getAll().then((res) => {
      const raw = Array.isArray(res) ? res : ((res as Record<string, unknown>)?.agents || []) as unknown[];
      const data = raw.map((a: unknown) => a as Record<string, unknown>);
      setAgents(data); setAgentsLoaded(true); setAgentsError('');
    }).catch(e => setAgentsError(errorText(e)));
  }, []);

  const runPrompt = useCallback(async (text: string) => {
    if (!text.trim() || loading || historyLoading || requestRef.current) return;

    const userMessage: Message = {
      id: (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : `${Date.now()}-u`,
      type: 'user',
      text,
      timestamp: new Date(),
    };
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setLoading(true);
    setThinkingMsg('思考中...');
    setRoutingInfo(null);

    const aiMsgId = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : `${Date.now()}-a`;

    const aiMessage: Message = {
      id: aiMsgId,
      type: 'ai',
      text: '',
      timestamp: new Date(),
      agent: 'general',
      isStreaming: true,
    };
    setMessages(prev => [...prev, aiMessage]);

    setCancelState('idle'); setCancelError('');
    const request = new ChatRequest(id => runsAPI.act(id, 'cancel'), (state, error, receipt) => {
      if (requestRef.current !== request) return;
      setCancelState(state); setCancelError(error ? errorText(error) : '');
      if (state === 'finished' && receipt) {
        const text = receipt.status === 'cancelled' ? '执行端已确认取消。已发出的操作请在任务详情中核验。'
          : `任务${runLabels[receipt.status] || receipt.status}，请查看任务详情确认结果。`;
        setMessages(prev => prev.map(message => message.id === aiMsgId ? { ...message, text: message.text ? `${message.text}\n\n${text}` : text, isStreaming: false } : message));
      }
    });
    requestRef.current = request;

    let fullText = '';
    let detectedAgent = 'general';
    let detectedIntent = '';

    try {
      await streamChat(text, {
        onRun: (runId) => {
          request.acknowledge(runId);
          if (requestRef.current === request) setMessages(prev => prev.map(message =>
            message.id === aiMsgId || message.id === userMessage.id ? { ...message, runId } : message));
        },
        onWork: (work) => setWorkItems((items) => [{ ...work, input: text, updated_at: new Date().toISOString() }, ...items]),
        onThinking: (msg) => {
          setThinkingMsg(msg || '思考中...');
        },
        onIntent: (intent) => {
          detectedIntent = intent;
          setThinkingMsg('正在理解需求…');
        },
        onRouting: (target, intent, extra) => {
          if (target) {
            detectedAgent = target;
          }
          setRoutingInfo({ target, intent, memory_boosted: !!(extra && extra.memory_boosted) });
          setThinkingMsg('');
        },
        onToolsUsed: () => {
          setThinkingMsg('正在核对业务数据…');
        },
        onSuggestions: (suggestions) => {
          setMessages(prev => prev.map(m =>
            m.id === aiMsgId ? { ...m, suggestions } : m
          ));
        },
        onActions: (actions) => {
          if (actions && actions.length > 0) {
            setMessages(prev => prev.map(m =>
              m.id === aiMsgId ? { ...m, actions: [...(m.actions || []), ...actions] } : m
            ));
          }
        },
        onDataCard: (data) => {
          if (data != null) {
            setMessages(prev => prev.map(m =>
              m.id === aiMsgId ? { ...m, dataCards: [...(m.dataCards || []), data] } : m
            ));
          }
        },
        onChunk: (chunk) => {
          fullText += chunk;
          setThinkingMsg('');
          setRoutingInfo(null);
          setMessages(prev => prev.map(m =>
            m.id === aiMsgId ? { ...m, text: fullText, isStreaming: true } : m
          ));
        },
        onDone: (finalText) => {
          request.finish();
          const text = finalText || fullText;
          setMessages(prev => prev.map(m =>
            m.id === aiMsgId ? { ...m, text, isStreaming: false, agent: detectedAgent, intent: detectedIntent } : m
          ));
          setCurrentAgent(detectedAgent);
        },
        onError: (error) => {
          request.finish();
          setMessages(prev => prev.map(m =>
            m.id === aiMsgId ? { ...m, text: `${fullText ? fullText + "\n\n" : ""}出错了: ${error}`, isStreaming: false } : m
          ));
        },
      }, request.subscription.signal, { sessionId, context: { source: 'ai_agent', data_time: new Date().toISOString() } });
    } catch {
      setMessages(prev => prev.map(m =>
        m.id === aiMsgId ? { ...m, text: fullText || '请求失败，请重试。', isStreaming: false } : m
      ));
    } finally {
      request.finish();
      if (requestRef.current === request) {
        requestRef.current = null; setLoading(false); setThinkingMsg(''); setRoutingInfo(null);
        setCancelState('idle');
      }
    }
  }, [loading, sessionId, historyLoading]);

  const markManual = async (workId: string) => {
    const proof = window.prompt('填写人工处理凭证或平台回执');
    if (!proof?.trim()) return;
    const res = await agentWorkAPI.update(workId, { status: 'verification_required', actor: '当前运营人员', manual_proof: proof.trim() });
    setWorkItems((items) => items.map((item) => item.id === workId ? res.data : item));
  };

  const handleSend = useCallback(() => {
    runPrompt(input);
  }, [input, loading, runPrompt]);

  const handleStop = useCallback(() => { void requestRef.current?.stop(); }, []);

  const handleSuggestionClick = (text: string) => {
    setInput(text);
  };

  // B: 在对话内触发快捷工作流并回显结果(复用 WorkflowEngine 真实执行能力)
  const handleRunWorkflow = useCallback(async (workflowId: string, label: string) => {
    if (runningWorkflow) return;
    setRunningWorkflow(true);
    const wfMsgId = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : `${Date.now()}-w`;
    const placeholder: Message = {
      id: wfMsgId, type: 'ai', text: `正在运行「${label}」...`, timestamp: new Date(),
      agent: 'analytics', isStreaming: true,
    };
    setMessages(prev => [...prev, placeholder]);
    try {
      const res = await workflowsAPI.execute(workflowId);
      if (res && typeof res === 'object' && 'success' in res && !res.success) throw new Error(String(res.error || '工作流未完成'));
      const data = (res && typeof res === 'object' && 'data' in res) ? (res as Record<string, unknown>).data : res;
      const dump = (data && typeof data === 'object' && 'agent_response' in (data as Record<string, unknown>))
        ? (data as Record<string, unknown>).agent_response
        : data;
      const text = dump && typeof dump === 'object' && 'summary' in (dump as Record<string, unknown>)
        ? String((dump as Record<string, unknown>).summary)
        : `「${label}」已完成。`;
      const actions = dump && typeof dump === 'object' && Array.isArray((dump as Record<string, unknown>).actions)
        ? (dump as Record<string, unknown>).actions as AgentActionPayload[]
        : [];
      const wfData = dump && typeof dump === 'object' && (dump as Record<string, unknown>).data
        ? [(dump as Record<string, unknown>).data]
        : [];
      setMessages(prev => prev.map(m =>
        m.id === wfMsgId
          ? { ...m, text, actions, dataCards: wfData, isStreaming: false, agent: 'analytics' }
          : m
      ));
    } catch (e) {
      setMessages(prev => prev.map(m =>
        m.id === wfMsgId ? { ...m, text: `工作流运行失败: ${String(e)}`, isStreaming: false } : m
      ));
    } finally {
      setRunningWorkflow(false);
    }
  }, [runningWorkflow]);

  // F3: 反馈成功后更新消息状态,防止重复提交
  const handleFeedback = useCallback((msgId: string, type: FeedbackType) => {
    setMessages(prev => prev.map(m =>
      m.id === msgId ? { ...m, feedbackGiven: type } : m
    ));
  }, []);

  // F3: 查找某条 AI 消息对应的上一条用户输入(用于反馈上下文)
  const findPrevUserInput = useCallback((index: number): string => {
    for (let i = index - 1; i >= 0; i--) {
      if (messages[i]?.type === 'user') return messages[i].text;
    }
    return '';
  }, [messages]);

  const formatTime = (date: Date) => {
    return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  };

  const agentInfo = agentConfig[currentAgent] || agentConfig.general;
  const AgentIcon = agentInfo.icon;

  return (
    <div className="min-h-[32rem] h-[calc(100dvh-8rem)] flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-xl ${agentInfo.bg}`}>
            <AgentIcon size={20} className={agentInfo.color} />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-neutral-100">AI 助手</h1>
            <div className="flex items-center gap-2">
              <span className={`text-xs px-2 py-0.5 rounded-full ${agentInfo.bg} ${agentInfo.color}`}>
                {agentInfo.label}
              </span>
              <span className="flex items-center gap-1 text-xs text-neutral-500">
                <span className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" />
                {agentsError ? "助手列表暂不可用" : agentsLoaded ? `${agents.filter(a => a.enabled).length} 个助手已启用` : "正在读取助手列表"}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {agents.slice(0, 4).map((agent: Record<string, unknown>) => {
            const name = agent.name as string;
            const config = agentConfig[name] || agentConfig.general;
            const Icon = config.icon;
            return (
              <div
                key={name}
                className={`p-1.5 rounded-lg transition-all ${
                  name === currentAgent
                    ? `${config.bg} ${config.color} ring-1 ring-current`
                    : 'text-neutral-600'
                }`}
                title={`${name} (${agent.enabled ? '已启用' : '已禁用'})`}
              >
                <Icon size={14} />
              </div>
            );
          })}
          {agents.length > 4 && (
            <span className="text-xs text-neutral-600 px-1">+{agents.length - 4}</span>
          )}
        </div>
      </div>

      {/* A/B/C 能力引导区:让"可执行工作台 / 工作流 / 主动预警"开箱可见 */}
      {messages.length === 1 && <div className="rounded-2xl border border-neutral-800 bg-neutral-900/40 backdrop-blur-xl px-4 py-3 mb-3 shadow-lg shadow-black/20">
        <div className="flex items-center gap-2 mb-2.5">
          <span className="relative flex h-2.5 w-2.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400/60"></span>
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400"></span>
          </span>
          <span className="text-sm font-semibold text-neutral-200">发起业务分析</span>
          <span className="text-[11px] text-neutral-500">· 选择场景开始分析，结果可在任务记录中查看</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {guidePrompts.map((g) => (
            <button
              key={g.label}
              onClick={() => runPrompt(g.prompt)}
              disabled={loading}
              className="px-3 py-1.5 rounded-full text-xs font-medium bg-brand-500/10 text-brand-300 border border-brand-500/20 hover:bg-brand-500/20 hover:border-brand-500/40 transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {g.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 mt-2.5 pt-2.5 border-t border-neutral-800/70">
          <button
            onClick={() => runDemo('scan')}
            disabled={demoBusy}
            className="px-2.5 py-1 rounded-lg text-[11px] font-medium bg-neutral-800 text-neutral-300 hover:bg-neutral-700 hover:text-neutral-100 transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >立即扫描预警</button>
          {demoMsg && <span className="text-[11px] text-emerald-400/90 ml-1 truncate">{demoMsg}</span>}
        </div>
      </div>}

      <div className="flex-1 overflow-y-auto space-y-4 pr-2 pb-4" aria-live="polite">
        {workItems.length > 0 && <div className="rounded-xl border border-neutral-800 bg-neutral-900/60 p-3"><div className="flex justify-between text-xs text-neutral-400 mb-2"><span>可恢复 Agent 任务</span><span>{workItems.length} 条</span></div>{workItems.slice(0, 3).map((work) => <div key={work.id} className="flex gap-2 items-center text-xs py-1.5 border-t border-neutral-800 first:border-0"><span className="text-brand-300">{work.status}</span><span className="min-w-0 flex-1 truncate text-neutral-300">{work.input}</span>{['manual_required', 'verification_required'].includes(work.status) && <button onClick={() => markManual(work.id)} className="text-warning-300 hover:text-warning-200">回填处理</button>}</div>)}</div>}
        {proactiveAlerts.length > 0 && (
          <div className="space-y-1.5">
            {proactiveAlerts.slice(0, 3).map((a) => (
              <div key={a.id} className={`flex items-start gap-2 rounded-xl px-3 py-2 border ${
                a.level === 'critical' ? 'bg-danger-500/10 border-danger-500/30' : 'bg-warning-500/10 border-warning-500/30'
              }`}>
                <Bell size={14} className={a.level === 'critical' ? 'text-danger-400 mt-0.5' : 'text-warning-400 mt-0.5'} />
                <div className="min-w-0">
                  <p className={`text-xs font-medium ${a.level === 'critical' ? 'text-danger-300' : 'text-warning-300'}`}>{a.title}</p>
                  <p className="text-[11px] text-neutral-400 break-all">{a.detail}</p>
                </div>
                <button
                  onClick={() => setProactiveAlerts(prev => prev.filter(x => x.id !== a.id))}
                  className="ml-auto text-neutral-500 hover:text-neutral-300 text-xs flex-shrink-0"
                >×</button>
              </div>
            ))}
          </div>
        )}
        <AnimatePresence>
          {messages.map((msg, index) => (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(index * 0.03, 0.5) }}
              className={`flex ${msg.type === 'user' ? 'justify-end' : msg.type === 'agent-switch' ? 'justify-center' : 'justify-start'}`}
            >
              {msg.type === 'system' && (
                <div className="bg-neutral-800/50 rounded-xl px-4 py-3 max-w-3xl">
                  <p className="text-sm text-neutral-400">{msg.text}</p>
                </div>
              )}

              {msg.type === 'agent-switch' && msg.agent && (
                <div className="flex items-center gap-2 bg-neutral-800/30 rounded-full px-3 py-1">
                  <ArrowRight size={12} className="text-brand-400" />
                  <span className="text-xs text-brand-400">已切换到 {agentConfig[msg.agent]?.label || msg.agent}</span>
                </div>
              )}

              {msg.type === 'user' && (
                <div className="bg-brand-600 text-white rounded-2xl px-4 py-3 max-w-2xl">
                  <p className="text-sm">{msg.text}</p>
                  <p className="text-[10px] text-brand-200 mt-1 text-right">{formatTime(msg.timestamp)}</p>
                </div>
              )}

              {msg.type === 'ai' && (
                <div className="flex gap-3 max-w-3xl">
                  <div className="flex-shrink-0 mt-1">
                    {msg.agent && (
                      (() => {
                        const config = agentConfig[msg.agent] || agentConfig.general;
                        const Icon = config.icon;
                        return (
                          <div className={`p-1.5 rounded-lg ${config.bg}`}>
                            <Icon size={16} className={config.color} />
                          </div>
                        );
                      })()
                    )}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      {msg.agent && (
                        <span className={`text-[10px] px-2 py-0.5 rounded-full ${agentConfig[msg.agent]?.bg || 'bg-neutral-800'} ${agentConfig[msg.agent]?.color || 'text-neutral-400'}`}>
                          {agentConfig[msg.agent]?.label || msg.agent}
                        </span>
                      )}
                      {false && msg.intent && (
                        <span className="text-[10px] text-neutral-600">{msg.intent}</span>
                      )}
                      {msg.isStreaming && (
                        <span className="flex items-center gap-1 text-[10px] text-brand-400">
                          <Loader2 size={10} className="animate-spin" />
                          生成中
                        </span>
                      )}
                    </div>
                    <div className="bg-neutral-800/80 backdrop-blur rounded-2xl px-4 py-3">
                      <div className="text-sm text-neutral-200 prose prose-invert prose-sm max-w-none prose-headings:text-neutral-100 prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0.5 prose-pre:bg-neutral-900 prose-pre:border prose-pre:border-neutral-700 prose-code:text-brand-400 prose-code:before:content-[''] prose-code:after:content-[''] prose-strong:text-neutral-100 prose-table:text-xs prose-th:bg-neutral-900 prose-th:px-2 prose-th:py-1 prose-td:px-2 prose-td:py-1 prose-td:border-neutral-700 prose-th:border-neutral-700 prose-tr:border-neutral-700">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.text || '...'}</ReactMarkdown>
                      </div>
                      {msg.dataCards && msg.dataCards.length > 0 && (
                        <div className="mt-2 space-y-2">
                          {msg.dataCards.map((d, i) => <DataCard key={i} data={d} />)}
                        </div>
                      )}
                      {msg.actions && msg.actions.length > 0 && (
                        <ActionCard actions={msg.actions} scope={msg.id} />
                      )}
                    </div>
                    <p className="text-[10px] text-neutral-500 mt-1">{formatTime(msg.timestamp)} {msg.runId && <Link to={`/tasks/${msg.runId}`} className="text-brand-400 underline ml-2">查看任务详情</Link>}</p>

                    {msg.type === 'ai' && !msg.isStreaming && (
                      <FeedbackButtons
                        messageId={msg.id}
                        agent={msg.agent || 'general'}
                        intent={msg.intent}
                        agentSummary={msg.text}
                        userInput={findPrevUserInput(index)}
                        feedbackGiven={msg.feedbackGiven}
                        onFeedback={(type) => handleFeedback(msg.id, type)}
                      />
                    )}

                    {msg.suggestions && msg.suggestions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {msg.suggestions.map((s, i) => (
                          <button
                            key={i}
                            onClick={() => handleSuggestionClick(s)}
                            className="px-2.5 py-1 bg-neutral-800 text-neutral-400 text-xs rounded-lg hover:bg-neutral-700 hover:text-neutral-200 transition-colors"
                          >
                            {s}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>

        {loading && thinkingMsg && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex gap-3">
            <div className={`p-1.5 rounded-lg ${agentInfo.bg}`}>
              <AgentIcon size={16} className={agentInfo.color} />
            </div>
            <div className="bg-neutral-800/80 rounded-2xl px-4 py-3">
              <p className="text-sm text-neutral-400">{thinkingMsg}</p>
            </div>
          </motion.div>
        )}

        {loading && routingInfo && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-2 bg-neutral-800/30 rounded-full px-3 py-1">
            <ArrowRight size={12} className="text-brand-400" />
            <span className="text-xs text-brand-400">正在由{agentConfig[routingInfo.target]?.label || '业务助手'}处理</span>
            {routingInfo.memory_boosted && (
              <span className="text-[10px] text-emerald-400 bg-emerald-400/10 rounded-full px-2 py-0.5">🧠 记忆增强</span>
            )}
          </motion.div>
        )}
      </div>

      {activeSuggestions.length > 0 && !loading && (
        <div className="flex flex-wrap gap-1.5 mb-3">
          {activeSuggestions.map((s, i) => (
            <button
              key={i}
              onClick={() => handleSuggestionClick(s)}
              className="px-2.5 py-1 bg-neutral-800/50 text-neutral-400 text-xs rounded-lg hover:bg-neutral-700 hover:text-neutral-200 transition-colors"
            >
              {s}
            </button>
          ))}
        </div>
      )}

      {quickWorkflows.length > 0 && !loading && (
        <div className="flex flex-wrap items-center gap-1.5 mb-3">
          <Workflow size={13} className="text-brand-400 flex-shrink-0" />
          {quickWorkflows.map((wf) => (
            <button
              key={wf.id}
              disabled={runningWorkflow}
              onClick={() => handleRunWorkflow(wf.id, wf.label)}
              className="px-2.5 py-1 bg-brand-500/10 text-brand-300 text-xs rounded-lg hover:bg-brand-500/20 disabled:opacity-50 transition-colors"
            >
              {wf.label}
            </button>
          ))}
        </div>
      )}

      {(historyLoading || historyError || historyMore) && <div className="text-xs text-neutral-400 mb-2" aria-live="polite">
        {historyLoading ? '正在恢复会话…' : historyError ? <span role="alert">会话恢复失败：{historyError} <button disabled={loading} onClick={() => void readHistory()} className="underline">重试</button></span>
          : <button disabled={loading} onClick={() => void readHistory()} className="text-brand-400 underline">加载更早的会话</button>}
      </div>}
      {loading && cancelState !== 'idle' && <div role={cancelError ? 'alert' : 'status'} className="text-xs text-warning-300 mb-2">
        {cancelState === 'failed' ? `取消失败，任务可能仍在运行：${cancelError}` : cancelState === 'waiting_id' ? '取消意愿已记录，等待任务创建确认…' : cancelState === 'submitting' ? '正在提交取消请求…' : '取消请求已受理，等待执行端确认…'}
        {requestRef.current?.runId && <Link to={`/tasks/${requestRef.current.runId}`} className="ml-2 underline">查看任务</Link>}
      </div>}
      <div className="flex gap-2 pt-2 border-t border-neutral-800">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && !loading && !historyLoading && !e.nativeEvent.isComposing && handleSend()}
          placeholder="输入你的问题..."
          aria-label="聊天输入"
          className="flex-1 min-w-0 px-4 py-3 bg-neutral-800 border border-neutral-700 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-500/30 text-sm"
        />
        {loading ? (
          <button
            onClick={handleStop}
            disabled={['waiting_id', 'submitting', 'requested'].includes(cancelState)}
            className="px-4 py-3 bg-danger-500 text-white rounded-xl hover:bg-danger-600 transition-colors"
            aria-label={cancelState === 'failed' ? '重试取消任务' : '取消任务'}
          >
            <StopCircle size={18} />
          </button>
        ) : (
          <button
            onClick={handleSend}
            disabled={!input.trim() || historyLoading}
            className="px-4 py-3 bg-brand-500 text-white rounded-xl hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            aria-label="发送消息"
          >
            <Send size={18} />
          </button>
        )}
      </div>
    </div>
  );
}
