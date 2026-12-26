import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Zap, CheckCircle2, Clock, AlertTriangle } from 'lucide-react';
import { approvalAPI } from '../services/api';
import type { ActionResult } from '../types';

export interface AgentActionPayload {
  type: string;
  params?: Record<string, unknown>;
  description?: string;
  requires_confirmation?: boolean;
}
interface ActionCardProps {
  actions: AgentActionPayload[];
  scope?: string;
  onExecuted?: (action: AgentActionPayload, result: unknown) => void;
}

export default function ActionCard({ actions, scope = 'action', onExecuted }: ActionCardProps) {
  return <div className="mt-2 space-y-2">{actions?.map((action, index) => (
    <ActionItem key={`${scope}:${index}:${action.type}`} action={action} scope={`${scope}:${index}`} onExecuted={onExecuted} />
  ))}</div>;
}

function ActionItem({ action, scope, onExecuted }: {
  action: AgentActionPayload; scope: string; onExecuted?: ActionCardProps['onExecuted'];
}) {
  const storageKey = `action-request:${scope}:${JSON.stringify(action)}`;
  const [key] = useState(() => {
    const existing = sessionStorage.getItem(storageKey);
    if (existing) return existing;
    const value = crypto.randomUUID();
    sessionStorage.setItem(storageKey, value);
    return value;
  });
  const [receipt, setReceipt] = useState<ActionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [preview, setPreview] = useState(false);
  const inFlight = useRef(false);
  const execution = receipt?.approval?.execution;
  const resolved = execution || receipt;
  const waiting = receipt?.kind === 'approval' && !execution;
  const approved = receipt?.approval?.status === 'approved';
  const rejected = receipt?.approval?.status === 'rejected';
  const succeeded = Boolean(resolved?.ok && resolved.kind !== 'approval');
  const uncertain = resolved?.kind === 'verification_required';
  const unsupported = resolved?.kind === 'unsupported';
  const label = busy ? '提交中' : rejected ? '已拒绝' : waiting ? (approved ? '已批准，待执行核验' : '待审批')
    : uncertain ? '待核验' : unsupported ? '需人工处理' : succeeded ? (resolved?.kind === 'read' ? '查询完成' : '本地已保存')
      : receipt ? '未完成' : '待确认';

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const response = await approvalAPI.actionStatus(key);
        if (active && response.success) setReceipt(response.data);
      } catch { /* No receipt exists until the first submission. */ }
    };
    void refresh();
    const timer = waiting || uncertain ? setInterval(refresh, 10000) : undefined;
    return () => { active = false; if (timer) clearInterval(timer); };
  }, [key, waiting, uncertain]);

  const execute = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError('');
    try {
      const response = await approvalAPI.execute({ ...action, agent: 'chat', idempotency_key: key });
      const result: ActionResult = response.data || { ok: false, error: response.error || '请求失败' };
      setReceipt(result);
      setPreview(false);
      if (result.ok) onExecuted?.(action, result);
    } catch {
      setError('请求结果尚未确认。可使用下方按钮查询或重试同一请求，系统会阻止重复执行。');
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  const StatusIcon = succeeded ? CheckCircle2 : unsupported || rejected || error || (receipt && !receipt.ok) ? AlertTriangle : Clock;
  return (
    <div className="bg-neutral-900/70 border border-neutral-700/70 rounded-xl p-3 space-y-2">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs text-neutral-200 flex gap-2"><Zap size={14} className="text-warning-400 shrink-0" />{action.description || action.type}</p>
        <span className={`text-xs flex items-center gap-1 shrink-0 ${succeeded ? 'text-emerald-400' : 'text-warning-400'}`}><StatusIcon size={13} />{label}</span>
      </div>
      {(resolved?.message || resolved?.error) && <p className="text-xs text-neutral-400">{resolved.message || resolved.error}</p>}
      {resolved?.kind === 'read' && <p className="text-xs text-neutral-300 whitespace-pre-wrap break-words">{String(resolved.result || '')}</p>}
      {error && <p role="alert" className="text-xs text-warning-400">{error}</p>}
      {receipt?.approval_id && <Link className="text-xs text-brand-400 underline" to="/approval">查看审批及执行结果 · {receipt.approval_id}</Link>}
      {!receipt && !busy && <button className="text-xs px-3 py-1.5 rounded-lg bg-brand-600 text-white" onClick={() => setPreview(!preview)}>查看参数并确认</button>}
      {preview && !receipt && <div className="space-y-2 border-t border-neutral-700 pt-2">
        <p className="text-xs text-neutral-400">请核对业务对象及参数。平台能力未接通时会提示人工处理，本地保存不会改变平台数据。</p>
        <pre className="text-xs text-neutral-300 whitespace-pre-wrap break-all">{JSON.stringify(action.params || {}, null, 2)}</pre>
        <button disabled={busy} onClick={execute} className="text-xs px-3 py-1.5 rounded-lg bg-brand-600 text-white disabled:opacity-50">确认提交</button>
      </div>}
      {error && <button disabled={busy} onClick={execute} className="text-xs text-brand-400 underline">查询或重试同一请求</button>}
    </div>
  );
}
