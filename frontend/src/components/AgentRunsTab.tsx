import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Play, Loader2 } from 'lucide-react';
import api from '../services/api';
import { runsAPI, runLabels, errorText, type AgentRun } from '../services/runs';
import { usePolling } from '../hooks/usePolling';
import FetchState from './FetchState';
import type { InventoryItem } from '../types';

export default function AgentRunsTab() {
  const [params] = useSearchParams();
  return <RunsPanel key={`${params.get('product') || ''}:${params.get('warehouse') || ''}`} />;
}

function RunsPanel() {
  const [params] = useSearchParams();
  const [productId, setProductId] = useState(params.get('product') || '');
  const [warehouse, setWarehouse] = useState(params.get('warehouse') || '');
  const [horizon, setHorizon] = useState(14);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [inventoryError, setInventoryError] = useState('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [created, setCreated] = useState('');
  const [status, setStatus] = useState(params.get('status') || '');
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const request = useRef<{ signature: string; key: string } | undefined>(undefined);
  const load = useCallback((signal: AbortSignal) => runsAPI.list({ limit: 20, offset, status: status || undefined, search: query }, signal), [offset, status, query]);
  const { data, error, loading, updatedAt, refresh } = usePolling(load, 5000);
  useEffect(() => {
    const controller = new AbortController();
    api.get<InventoryItem[]>('/supply-chain/inventory', { params: { limit: 200 }, signal: controller.signal })
      .then(r => { if (!controller.signal.aborted) setInventory(r.data); })
      .catch(e => { if (!controller.signal.aborted) setInventoryError(errorText(e)); });
    return () => controller.abort();
  }, []);
  const create = async () => {
    if (busy) return;
    setBusy(true); setActionError(''); setCreated('');
    const body = { mode: 'replenishment', prompt: '核对库存、销量和在途采购，生成补货建议与采购草稿',
      context: { ...(productId.trim() ? { product_id: productId.trim() } : {}), ...(warehouse.trim() ? { warehouse: warehouse.trim() } : {}), horizon_days: horizon } };
    const signature = JSON.stringify(body);
    if (request.current?.signature !== signature) request.current = { signature, key: crypto.randomUUID() };
    try {
      const response = await api.post<{ data: AgentRun }>('/runs', { ...body, idempotency_key: request.current.key });
      request.current = undefined; setCreated(response.data.data.id); await refresh();
    } catch (e) { setActionError(errorText(e)); }
    finally { setBusy(false); }
  };
  return <div className="space-y-4 overflow-auto pb-6">
    <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-4 space-y-3">
      <h2 className="text-sm font-semibold text-neutral-200">补货任务</h2>
      <p className="text-xs text-neutral-400">核对库存、近 30 天销量与在途采购，审阅建议后保存采购草稿。</p>
      {inventoryError && <p className="text-xs text-warning-300">商品列表暂不可用，可手动输入商品 ID 和仓库。{inventoryError}</p>}
      <form onSubmit={e => { e.preventDefault(); void create(); }} className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-neutral-400">商品（选填）<input list="run-products" value={productId} onChange={e => setProductId(e.target.value)}
          className="block mt-1 w-full rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-neutral-200" placeholder="全部商品 / 搜索商品 ID" />
          <datalist id="run-products">{[...new Map(inventory.map(item => [item.product_id, item])).values()].map(item => <option key={item.product_id} value={item.product_id}>{item.product_name}</option>)}</datalist></label>
        <label className="text-xs text-neutral-400">仓库（选填）<input list="run-warehouses" value={warehouse} onChange={e => setWarehouse(e.target.value)}
          className="block mt-1 w-full rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-neutral-200" placeholder="全部仓库" />
          <datalist id="run-warehouses">{[...new Set(inventory.filter(item => !productId || item.product_id === productId).map(item => item.warehouse))].map(name => <option key={name} value={name} />)}</datalist></label>
        <label className="text-xs text-neutral-400">覆盖天数<input type="number" min={1} max={90} required value={horizon} onChange={e => setHorizon(Number(e.target.value))}
          className="block mt-1 w-24 rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-neutral-200" /></label>
        <button disabled={busy} type="submit" className="btn-primary flex items-center gap-2 disabled:opacity-50">{busy ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}开始分析</button>
      </form>
      {actionError && <p role="alert" className="text-sm text-danger-400">{actionError}</p>}
      {created && <p role="status" className="text-sm text-brand-300">任务已创建，<Link to={`/tasks/${created}`} className="underline">查看分析进度 →</Link></p>}
    </section>
    <div className="flex flex-wrap justify-between items-center gap-2"><h2 className="text-sm text-neutral-200">任务记录</h2><Link to="/inbox" className="text-sm text-brand-400">待我处理 →</Link></div>
    <form onSubmit={e => { e.preventDefault(); setOffset(0); setQuery(search.trim()); }} className="flex flex-wrap gap-2">
      <input aria-label="搜索任务" value={search} onChange={e => setSearch(e.target.value)} placeholder="搜索任务内容或 ID" className="flex-1 min-w-0 bg-neutral-900 border border-neutral-700 rounded-lg px-3 py-2 text-sm" />
      <button className="btn-secondary" type="submit">搜索</button>
      <select aria-label="任务状态" value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }} className="bg-neutral-900 border border-neutral-700 rounded-lg px-3 py-2 text-sm">
        <option value="">全部状态</option>{Object.entries(runLabels).filter(([key]) => !['pending', 'paused'].includes(key)).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
      <button className="btn-secondary" type="button" onClick={() => void refresh()}>刷新</button>
    </form>
    <FetchState {...{ error, loading, updatedAt }} onRetry={() => void refresh()} />
    {data && !data.data.length && <p className="text-sm text-neutral-400 py-8 text-center">暂无符合条件的任务</p>}
    {data?.data.map(run => <Link key={run.id} to={`/tasks/${run.id}`} className="block rounded-xl border border-neutral-800 bg-neutral-900 p-4 hover:border-brand-500">
      <div className="flex flex-wrap justify-between gap-2"><p className="text-sm text-neutral-200 break-words min-w-0">{run.prompt}</p><span className="text-xs text-brand-300">{run.cancel_requested && run.status === 'running' ? '正在取消' : runLabels[run.status] || run.status}</span></div>
      <p className="text-xs text-neutral-500 mt-2">{new Date(run.created_at * 1000).toLocaleString('zh-CN')} · {run.mode === 'chat' ? '对话任务' : '补货任务'} · 查看详情 →</p>
      {run.error && <p className="text-xs text-warning-300 mt-1">{run.error}</p>}
    </Link>)}
    {data && <div className="flex flex-wrap justify-between gap-3 text-xs text-neutral-400"><span>共 {data.total} 条 · 第 {Math.floor(offset / 20) + 1} 页</span><div className="flex gap-4">
      <button disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 20))} className="disabled:opacity-30">上一页</button>
      <button disabled={offset + 20 >= data.total || loading} onClick={() => setOffset(offset + 20)} className="disabled:opacity-30">下一页</button></div></div>}
  </div>;
}
