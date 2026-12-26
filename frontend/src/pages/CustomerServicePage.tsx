import { useCallback, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { MessageCircle, Clock, Ticket, Users, Sparkles } from 'lucide-react';
import { useAppStore } from '../store';
import { customerServiceAPI } from '../services/api';
import { assistAPI, type Policy } from '../services/assist';
import { runsAPI, runLabels, errorText } from '../services/runs';
import { usePolling } from '../hooks/usePolling';
import FetchState from '../components/FetchState';
import StatCard from '../components/StatCard';
import type { CustomerSession } from '../types';

const inputClass = 'w-full rounded-lg border border-neutral-700 bg-neutral-950 px-3 py-2 text-sm text-neutral-100';
const panelClass = 'rounded-xl border border-neutral-800 bg-neutral-900/80 p-4 space-y-3';
const loadOverview = (signal: AbortSignal) => assistAPI.overview(signal);

export default function CustomerServicePage() {
  const { selectedSession, setSelectedSession } = useAppStore();
  const overview = usePolling(loadOverview, 10000);
  const [showSession, setShowSession] = useState(false);
  const [showPolicy, setShowPolicy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [busy, setBusy] = useState(false);
  const data = overview.data;
  const current = data?.sessions.find(s => s.id === selectedSession) || data?.sessions[0];
  const act = async (operation: () => Promise<unknown>) => {
    setBusy(true); setActionError('');
    try { await operation(); await overview.refresh(); }
    catch (e) { setActionError(errorText(e)); }
    finally { setBusy(false); }
  };
  return <div className="space-y-4 pb-6">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h1 className="text-xl font-semibold">AI 客服工作区</h1><p className="text-xs text-neutral-400 mt-1">依据当前会话和有效政策生成草稿，审阅后复制到平台处理。</p></div>
      <div className="flex gap-2"><button className="btn-secondary" onClick={() => setShowPolicy(v => !v)}>管理政策</button>
        <button className="btn-primary" onClick={() => setShowSession(v => !v)}>新建会话</button></div>
    </div>
    <FetchState {...overview} onRetry={() => void overview.refresh()} />
    {actionError && <p role="alert" className="text-sm text-danger-400">{actionError}</p>}
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      <StatCard title="活跃会话" value={data?.stats.active_sessions ?? '—'} icon={Users} color="text-brand-400" />
      <StatCard title="今日消息 UTC" value={data?.stats.today_messages ?? '—'} icon={MessageCircle} color="text-success-500" />
      <StatCard title="待处理工单" value={data?.stats.open_tickets ?? '—'} icon={Ticket} color="text-warning-400" />
      <StatCard title="已发送消息平均响应" value={data?.stats.avg_response_time == null ? '未测量' : `${data.stats.avg_response_time.toFixed(1)} 分钟`} icon={Clock} color="text-info-400" />
    </div>
    {showSession && <SessionForm onCreated={async id => { setSelectedSession(id); setShowSession(false); await overview.refresh(); }} />}
    {showPolicy && <section className={panelClass}><h2 className="font-semibold">适用政策与商品资料</h2>
      <p className="text-xs text-neutral-400">保存即确认生效。更新同一主题时撤回旧版本；多个有效版本同时存在会提示冲突。</p>
      <PolicyForm onSaved={() => overview.refresh()} />
      {data?.policies.map(policy => <div key={policy.id} className="border-t border-neutral-800 py-3 text-sm">
        <div className="flex flex-wrap justify-between gap-2"><span>{policy.title} · {policy.version} · {policy.status === 'active' ? '已生效或待生效' : '已撤回'}</span>
          {policy.status === 'active' && <button disabled={busy} className="text-warning-300 underline" onClick={() => void act(() => assistAPI.retirePolicy(policy.id))}>撤回</button>}</div>
        <p className="text-xs text-neutral-500 mt-1">{policy.platform || '全部平台'} / {policy.market || '全部市场'} · 主题 {policy.topic} · 来源 {policy.source}</p>
        <details className="mt-1"><summary className="cursor-pointer text-xs text-neutral-400">查看条款和有效期</summary><p className="whitespace-pre-wrap mt-2">{policy.content}</p><p className="text-xs text-neutral-500">{policy.effective_from} 至 {policy.effective_until || '长期'}</p></details>
      </div>)}
    </section>}
    <div className="grid lg:grid-cols-[240px_1fr] gap-4">
      <section className={panelClass}><h2 className="text-sm font-semibold">会话列表</h2>
        {data && !data.sessions.length && <p className="text-sm text-neutral-500">新建会话并录入买家消息后，可生成建议。</p>}
        {data?.sessions.map(session => <button key={session.id} className={`w-full p-3 rounded-lg text-left ${current?.id === session.id ? 'bg-brand-500/15' : 'hover:bg-neutral-800'}`} onClick={() => setSelectedSession(session.id)}>
          <p className="text-sm font-medium">{session.customer_name}</p><p className="text-xs text-neutral-400">{session.platform || '平台待补充'} · {session.market || '市场待补充'}</p><p className="text-xs text-neutral-500 truncate">{session.email || session.id}</p>
        </button>)}
      </section>
      {current ? <Conversation key={current.id} session={current} onChanged={() => overview.refresh()} /> : <section className={panelClass}><p className="text-sm text-neutral-400">选择或新建会话。</p></section>}
    </div>
    <section className={panelClass}><h2 className="text-sm font-semibold">人工处理工单</h2>
      {data && !data.tickets.length && <p className="text-sm text-neutral-500">暂无工单</p>}
      {data?.tickets.map(ticket => <div key={ticket.id} className="border-t border-neutral-800 pt-3">
        <div className="flex justify-between gap-3 text-sm"><span>{ticket.subject} · {ticket.status === 'resolved' ? '已解决' : '待处理'}</span>
          {ticket.status !== 'resolved' && <button disabled={busy} className="text-brand-400 underline" onClick={() => void act(() => assistAPI.resolve(ticket.id))}>标记已解决</button>}</div>
        <p className="text-xs text-neutral-500">{ticket.id} · 负责人 {ticket.assigned_to || '未分配'}{ticket.due_at ? ` · 期限 ${new Date(ticket.due_at).toLocaleString()}` : ''}</p>
        {!!Object.keys(ticket.handoff || {}).length && <details><summary className="text-xs text-neutral-400 cursor-pointer mt-2">查看交接包</summary><pre className="text-xs whitespace-pre-wrap break-all mt-2">{JSON.stringify(ticket.handoff, null, 2)}</pre></details>}
      </div>)}
    </section>
  </div>;
}

function SessionForm({ onCreated }: { onCreated: (id: string) => Promise<void> }) {
  const [form, setForm] = useState({ name: '', email: '', platform: '', market: '', customer_id: '' });
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <form className={panelClass} onSubmit={async e => { e.preventDefault(); setBusy(true); setError('');
    try { const result = await assistAPI.createSession(form); await onCreated(result.session_id); }
    catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  }}><h2 className="text-sm font-semibold">新建客户会话</h2><div className="grid sm:grid-cols-3 gap-3">
    {Object.entries({ name: '客户名称', email: '邮箱', platform: '平台', market: '目标市场', customer_id: '买家标识 可稍后补充' }).map(([key, label]) =>
      <label key={key} className="text-xs text-neutral-400">{label}<input required={key === 'name'} maxLength={200} className={inputClass} value={form[key as keyof typeof form]} onChange={e => setForm({ ...form, [key]: e.target.value })} /></label>)}
    </div>{error && <p role="alert" className="text-sm text-danger-400">{error}</p>}<button disabled={busy} className="btn-primary">{busy ? '创建中…' : '创建会话'}</button>
  </form>;
}

function PolicyForm({ onSaved }: { onSaved: () => Promise<void> }) {
  const [form, setForm] = useState({ topic: '', title: '', content: '', platform: '', market: '', language: 'zh', version: '1', source: '', effective_until: '' });
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <form className="space-y-3" onSubmit={async e => { e.preventDefault(); setBusy(true); setError('');
    try { const body: Omit<Policy, 'id' | 'status'> = { ...form, effective_from: new Date().toISOString(), effective_until: form.effective_until ? new Date(form.effective_until).toISOString() : null };
      await assistAPI.addPolicy(body); setForm({ ...form, topic: '', title: '', content: '', source: '' }); await onSaved(); }
    catch (err) { setError(errorText(err)); } finally { setBusy(false); }
  }}><div className="grid sm:grid-cols-4 gap-3">{Object.entries({ topic: '主题标识 如 returns', title: '政策标题', platform: '平台 留空通用', market: '市场 留空通用', language: '文档语言', version: '版本', source: '资料来源', effective_until: '失效日期 可选' }).map(([key, label]) =>
      <label key={key} className="text-xs text-neutral-400">{label}<input type={key === 'effective_until' ? 'datetime-local' : 'text'} required={['topic', 'title', 'language', 'version', 'source'].includes(key)} className={inputClass} value={form[key as keyof typeof form]} onChange={e => setForm({ ...form, [key]: e.target.value })} /></label>)}</div>
    <label className="text-xs text-neutral-400 block">准确条款或商品资料<textarea required maxLength={12000} rows={3} className={inputClass} value={form.content} onChange={e => setForm({ ...form, content: e.target.value })} /></label>
    {error && <p role="alert" className="text-sm text-danger-400">{error}</p>}<button disabled={busy} className="btn-secondary">{busy ? '保存中…' : '确认内容并生效'}</button>
  </form>;
}

function Conversation({ session, onChanged }: { session: CustomerSession; onChanged: () => Promise<void> }) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [messages, tasks] = await Promise.all([assistAPI.messages(session.id, signal), runsAPI.list({ session_id: session.id, mode: 'customer_assist', limit: 1 }, signal)]);
    const run = tasks.data.find(r => r.mode === 'customer_assist');
    let draft, draftError = '';
    if (run?.status === 'completed') {
      try { draft = await assistAPI.draft(session.id, run.id, signal); }
      catch (e) { if (signal.aborted) throw e; draftError = errorText(e); }
    }
    return { messages, run, draft, draftError };
  }, [session.id]);
  const snapshot = usePolling(load, 2000);
  const [content, setContent] = useState(''), [language, setLanguage] = useState('en');
  const [role, setRole] = useState<'user' | 'agent'>('user');
  const [adoptedRun, setAdoptedRun] = useState<string>();
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  const [orderId, setOrderId] = useState(''), [customerId, setCustomerId] = useState(session.customer_id || '');
  const [identityChecked, setIdentityChecked] = useState(false), [responsible, setResponsible] = useState('');
  const [feedbackReason, setFeedbackReason] = useState('');
  const requestKey = useRef<string | null>(null);
  const saveKey = useRef<{ payload: string; key: string } | null>(null);
  const data = snapshot.data, draft = data?.draft;
  const running = data?.run && ['queued', 'running'].includes(data.run.status);
  const act = async (fn: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try { await fn(); await snapshot.refresh(); await onChanged(); }
    catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  return <section className={panelClass}>
    <h2 className="font-semibold">{session.customer_name} 的会话</h2>
    <FetchState {...snapshot} onRetry={() => void snapshot.refresh()} />
    {error && <p role="alert" className="text-sm text-danger-400">{error}</p>}{notice && <p role="status" className="text-sm text-success-400">{notice}</p>}
    <details><summary className="text-xs text-neutral-400 cursor-pointer">关联已核验的订单 {session.order_id && `· ${session.order_id}`}</summary>
      <form className="space-y-2 mt-3" onSubmit={e => { e.preventDefault(); void act(async () => { await assistAPI.bindOrder(session.id, orderId, customerId); setAdoptedRun(undefined); setNotice('订单已关联；旧建议需重新生成'); }); }}>
        <div className="grid sm:grid-cols-2 gap-2"><label className="text-xs">订单号<input required value={orderId} onChange={e => setOrderId(e.target.value)} className={inputClass} /></label>
          <label className="text-xs">买家标识<input required value={customerId} onChange={e => setCustomerId(e.target.value)} className={inputClass} /></label></div>
        <label className="text-xs text-neutral-400 flex items-center gap-2"><input type="checkbox" required checked={identityChecked} onChange={e => setIdentityChecked(e.target.checked)} />我已在平台核验买家身份和订单归属</label><button disabled={busy || !identityChecked} className="btn-secondary">核验并关联</button>
      </form>
    </details>
    <div className="max-h-80 overflow-auto space-y-3" aria-live="polite">
      {data?.messages.map(message => <div key={message.id} className={`p-3 rounded-lg ${message.role === 'user' ? 'bg-neutral-800' : 'bg-brand-500/10'}`}>
        <p className="text-xs text-neutral-500">{message.role === 'user' ? '买家消息' : '客服记录'} · {message.language} · {message.delivery_status === 'sent' ? '历史已发送记录' : '仅保存本地'}</p><p className="text-sm whitespace-pre-wrap break-words mt-1">{message.content}</p>
      </div>)}
      {data && !data.messages.length && <p className="text-sm text-neutral-500">录入真实买家消息后生成建议。</p>}
    </div>
    <form className="space-y-2" onSubmit={e => { e.preventDefault(); void act(async () => {
      const source = role === 'agent' ? adoptedRun : undefined;
      const payload = JSON.stringify([role, content, language, source]);
      if (saveKey.current?.payload !== payload) saveKey.current = { payload, key: crypto.randomUUID() };
      await customerServiceAPI.addMessage(session.id, role, content, language, source, saveKey.current!.key);
      saveKey.current = null;
      setContent(''); setAdoptedRun(undefined); setNotice('消息已保存到本地，未向平台发送');
    }); }}>
      <div className="flex flex-wrap gap-3"><label className="text-xs">记录类型<select disabled={busy} className={inputClass} value={role} onChange={e => { setRole(e.target.value as 'user' | 'agent'); setAdoptedRun(undefined); }}><option value="user">买家消息</option><option value="agent">客服草稿</option></select></label>
        <label className="text-xs">买家语言<input disabled={busy} required maxLength={20} className={inputClass} value={language} onChange={e => setLanguage(e.target.value)} /></label></div>
      <label className="text-xs block">消息或待审阅草稿<textarea disabled={busy} aria-label="消息或待审阅草稿" required maxLength={12000} rows={3} className={inputClass} value={content} onChange={e => setContent(e.target.value)} /></label>
      <div className="flex flex-wrap gap-2"><button disabled={busy || !!snapshot.error || !content.trim()} className="btn-secondary">保存本地记录</button>
        <button type="button" disabled={busy || !!running || !!snapshot.error || !data?.messages.some(m => m.role === 'user')} className="btn-primary flex items-center gap-2" onClick={() => void act(async () => {
          requestKey.current ||= crypto.randomUUID();
          try { await assistAPI.createDraft(session.id, requestKey.current); requestKey.current = null; }
          catch (error) { if ((error as { response?: { status?: number } }).response?.status === 409) requestKey.current = null; throw error; }
          setAdoptedRun(undefined); setNotice('建议任务已创建，可离开页面后回来查看');
        })}><Sparkles size={15} />{running ? '正在生成建议…' : '生成回复建议'}</button></div>
    </form>
    {data?.run && <div className="text-xs text-neutral-400 flex flex-wrap gap-3 items-center"><Link className="underline text-brand-400" to={`/tasks/${data.run.id}`}>建议任务 · {runLabels[data.run.status]}</Link>
      {data.run.error && <span role="alert" className="text-warning-300">{data.run.error}</span>}
      {running && <button disabled={busy} className="underline" onClick={() => void act(async () => { await runsAPI.act(data.run!.id, 'cancel'); })}>取消任务</button>}</div>}
    {data?.draftError && <p role="alert" className="text-sm text-warning-300">{data.draftError}</p>}
    {draft && <div className="rounded-lg border border-brand-500/30 p-4 space-y-3">
      <div className="flex justify-between text-sm"><h3 className="font-semibold">待人工审阅的回复草稿</h3><span className="text-warning-300">{draft.risk_level === 'high' ? '需人工核验' : '需人工审阅'}</span></div>
      <p className="whitespace-pre-wrap text-sm">{draft.reply_original}</p><p className="text-sm text-neutral-400 whitespace-pre-wrap">中文释义：{draft.reply_zh}</p>
      {!!draft.missing_fields.length && <p className="text-xs text-warning-300">待补充：{draft.missing_fields.join('；')}</p>}
      <p className="text-xs text-neutral-400">下一步：{draft.next_actions.join('；')}</p>
      {draft.evidence.map(evidence => <details key={evidence.id} className="text-xs"><summary className="cursor-pointer text-neutral-400">{draft.evidence_ids.includes(evidence.id) ? '已引用' : '已读取'} · {evidence.title} {evidence.version && `· ${evidence.version}`}</summary><p className="mt-2 whitespace-pre-wrap break-words">{evidence.content}</p><p className="text-neutral-500">来源 {evidence.source} {evidence.freshness}</p></details>)}
      <div className="flex flex-wrap gap-2"><button disabled={busy || !!snapshot.error || !!running} className="btn-secondary" onClick={() => void act(async () => {
        await assistAPI.feedback(session.id, draft.run_id, 'adopted'); setContent(draft.reply_original); setLanguage(draft.language); setRole('agent'); setAdoptedRun(draft.run_id); setNotice('已填入编辑框，请核验内容后保存或复制');
      })}>采纳到编辑框</button><button disabled={busy || !!snapshot.error || !!running} className="btn-secondary" onClick={() => void act(async () => {
        await assistAPI.draft(session.id, draft.run_id); await navigator.clipboard.writeText(draft.reply_original); setNotice('已复制草稿，请在平台核验后发送');
      })}>复制草稿</button></div>
      <div className="flex flex-wrap gap-2"><label className="text-xs flex-1">修改或拒绝原因<input className={inputClass} maxLength={2000} value={feedbackReason} onChange={e => setFeedbackReason(e.target.value)} /></label>
        <select aria-label="记录反馈" className={inputClass + ' sm:!w-auto'} defaultValue="" disabled={busy} onChange={e => { const kind = e.target.value; e.target.value = ''; if (kind) void act(async () => { await assistAPI.feedback(session.id, draft.run_id, kind, content, feedbackReason); setNotice('反馈已记录'); }); }}><option value="">记录反馈</option><option value="rejected">建议不适用</option><option value="data_incorrect">数据错误</option><option value="policy_incorrect">政策错误</option><option value="tone_inappropriate">语气需调整</option></select></div>
      <form className="flex flex-wrap gap-2 items-end" onSubmit={e => { e.preventDefault(); void act(async () => { const result = await assistAPI.handoff(session.id, draft.run_id, responsible, feedbackReason || '客服问题需人工核验'); setNotice(`工单 ${result.ticket_id} 已创建，交接包已保存`); }); }}>
        <label className="text-xs">人工处理负责人<input required maxLength={100} className={inputClass} value={responsible} onChange={e => setResponsible(e.target.value)} /></label><button disabled={busy || !!snapshot.error || !!running} className="btn-secondary">创建人工交接工单</button>
      </form>
    </div>}
  </section>;
}
