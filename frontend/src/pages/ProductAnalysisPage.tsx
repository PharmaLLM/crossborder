import { useCallback, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { TrendingUp, DollarSign, BarChart3, AlertTriangle } from 'lucide-react';
import api, { productAnalysisAPI } from '../services/api';
import { selectionAPI, type Candidate, type CandidateInput, type Economics, type MarketEvidence,
  type SelectionConstraints, type SelectionItem, type TrialPlan, type UnitInput } from '../services/assist';
import { runsAPI, errorText, runLabels } from '../services/runs';
import { usePolling } from '../hooks/usePolling';
import FetchState from '../components/FetchState';
import StatCard from '../components/StatCard';
import { UnitFields, EconomicsResult } from '../components/UnitEconomicsForm';
import { newUnitInput, localDateValue } from '../services/unitEconomics';
import type { Product, ProductTrend, ProductAnalysisStats } from '../types';

const panel = 'rounded-xl border border-neutral-800 bg-neutral-900/80 p-4 space-y-3';
const input = 'w-full rounded-lg border border-neutral-700 bg-neutral-950 px-3 py-2 text-sm text-neutral-100';
const statusLabels: Record<string, string> = { awaiting_evidence: '待补证', eliminated: '已淘汰', ready_for_trial: '可拟定试销计划' };
const freshCandidate = (): CandidateInput => ({ name: '', platform: '', market: '', category: '', source: '', product_url: '',
  supplier: '', moq: null, lead_time_days: null, compliance_confirmed: null, logistics_compatible: null,
  demand: null, competition: null, differentiation: null, economics: null });
const loadOverview = async (signal: AbortSignal) => {
  const [products, trends, stats, candidates, trials] = await Promise.all([
    api.get<Product[]>('/product-analysis/products', { params: { limit: 500 }, signal }),
    api.get<ProductTrend[]>('/product-analysis/trends', { signal }),
    api.get<ProductAnalysisStats>('/product-analysis/stats', { signal }), selectionAPI.candidates(signal), selectionAPI.trials(signal),
  ]);
  return { products: products.data, trends: trends.data, stats: stats.data, candidates, trials };
};

export default function ProductAnalysisPage() {
  const overview = usePolling(loadOverview, 10000);
  const loadTasks = useCallback((signal: AbortSignal) => runsAPI.list({ session_id: 'product_selection', mode: 'product_selection', limit: 1 }, signal), []);
  const tasks = usePolling(loadTasks, 2000);
  const [tab, setTab] = useState<'new' | 'existing'>('new');
  const [editing, setEditing] = useState<Candidate | 'new'>();
  const [constraints, setConstraints] = useState<SelectionConstraints>({ platform: '', market: '', currency: 'USD', budget: 1000, max_moq: 100, max_lead_time_days: 30, min_margin: .15 });
  const [checked, setChecked] = useState<string[]>([]);
  const [csv, setCsv] = useState(''), [showCsv, setShowCsv] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [trialItem, setTrialItem] = useState<SelectionItem>();
  const requestKey = useRef<{ key: string; payload: string } | null>(null);
  const data = overview.data;
  const latest = tasks.data?.data.find(r => r.mode === 'product_selection');
  const running = latest && ['queued', 'running'].includes(latest.status);
  const selection = latest?.result.selection;
  const act = async (operation: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try { await operation(); await overview.refresh(); await tasks.refresh(); }
    catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  const selectionStale = (item: SelectionItem) => {
    const current = data?.candidates.find(c => c.id === item.candidate_id);
    return !current || JSON.stringify(current) !== JSON.stringify(item.evidence_snapshot.candidate);
  };
  return <div className="space-y-4 pb-6">
    <h1 className="text-xl font-semibold">AI 智能选品工作区</h1><p className="text-xs text-neutral-400">按市场与预算筛选候选，补齐证据和费用后再拟定试销计划。</p>
    <FetchState {...overview} onRetry={() => void overview.refresh()} />
    {error && <p role="alert" className="text-sm text-danger-400">{error}</p>}{notice && <p role="status" className="text-sm text-success-400">{notice}</p>}
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      <StatCard title="已有商品" value={data?.stats.total_products ?? '—'} icon={TrendingUp} color="text-info-400" />
      <StatCard title="已记录的上升关键词" value={data?.stats.trending_count ?? '—'} icon={BarChart3} color="text-success-500" />
      <StatCard title="平均毛利率 仅扣采购" value={data?.stats.avg_gross_margin == null ? '—' : `${data.stats.avg_gross_margin.toFixed(1)}%`} icon={DollarSign} color="text-brand-400" />
      <StatCard title="候选待补证" value={selection ? selection.items.filter(i => i.status === 'awaiting_evidence').length : '未分析'} icon={AlertTriangle} color="text-warning-400" />
    </div>
    <div className="flex gap-2"><button className={tab === 'new' ? 'btn-primary' : 'btn-secondary'} onClick={() => setTab('new')}>寻找新品</button><button className={tab === 'existing' ? 'btn-primary' : 'btn-secondary'} onClick={() => setTab('existing')}>优化已有商品</button></div>
    {tab === 'existing' ? <ExistingProducts products={data?.products || []} trends={data?.trends || []} onSaved={() => overview.refresh()} /> : <>
      <section className={panel}><div className="flex flex-wrap justify-between gap-2"><h2 className="font-semibold">候选池</h2><div className="flex gap-2"><button className="btn-secondary" onClick={() => setShowCsv(v => !v)}>CSV 导入</button><button className="btn-primary" onClick={() => setEditing('new')}>添加候选</button></div></div>
        {showCsv && <form className="space-y-2" onSubmit={e => { e.preventDefault(); void act(async () => { const result = await selectionAPI.importCsv(csv); setCsv(''); setNotice(`已导入 ${result.imported} 个候选，需补充证据后分析`); }); }}>
          <label className="text-xs text-neutral-400 block">选择 CSV 文件<input type="file" accept=".csv,text/csv" disabled={busy} className={input} onChange={async e => {
            const file = e.target.files?.[0]; if (!file) return;
            if (file.size > 250000) { setError('CSV 文件请控制在 250 KB 以内'); return; }
            try { setCsv(await file.text()); setError(''); } catch (err) { setError(errorText(err)); }
          }} /></label>
          <label className="text-xs text-neutral-400 block">CSV 内容<textarea required maxLength={250000} rows={5} className={input} value={csv} onChange={e => setCsv(e.target.value)} placeholder={'name,platform,market,category,source,supplier,moq,lead_time_days\n商品名称,shopify,US,品类,供应商报价来源,供应商,20,14'} /></label><p className="text-xs text-neutral-500">支持上列字段及 product_url，最多 200 行；全部校验后一次性导入。不会生成虚构市场数据。</p><button disabled={busy} className="btn-secondary">校验并导入</button>
        </form>}
        <div className="overflow-x-auto"><table className="w-full text-sm text-left min-w-[650px]"><thead className="text-xs text-neutral-400"><tr><th>选择</th><th>候选</th><th>市场</th><th>来源</th><th>供应条件</th><th>资料</th></tr></thead><tbody>
        {data?.candidates.map(candidate => <tr key={candidate.id} className="border-t border-neutral-800"><td className="py-3"><input aria-label={`选择${candidate.name}`} type="checkbox" checked={checked.includes(candidate.id)} onChange={e => setChecked(e.target.checked ? [...checked, candidate.id] : checked.filter(id => id !== candidate.id))} /></td><td>{candidate.name}<p className="text-xs text-neutral-500">{candidate.category || '品类待补充'}</p></td><td>{candidate.platform} / {candidate.market}</td><td className="max-w-48 break-words text-xs">{candidate.source}</td><td className="text-xs">MOQ {candidate.moq ?? '未知'} · {candidate.lead_time_days ?? '未知'} 天</td><td><button className="text-brand-400 underline text-xs" onClick={() => setEditing(candidate)}>编辑与补证</button></td></tr>)}
        </tbody></table></div>{data && !data.candidates.length && <p className="text-sm text-neutral-500">先导入供应商候选或手工添加，系统不会凭空生成市场热销商品。</p>}
      </section>
      {editing && <CandidateForm key={editing === 'new' ? 'new' : editing.id} candidate={editing === 'new' ? undefined : editing} onClose={() => setEditing(undefined)} onSaved={async () => { setEditing(undefined); await overview.refresh(); }} />}
      <section className={panel}><h2 className="font-semibold">商家约束</h2><form className="space-y-3" onSubmit={e => { e.preventDefault(); void act(async () => {
        const ids = checked.filter(id => data?.candidates.some(c => c.id === id));
        if (!ids.length) throw new Error('请先选择候选商品');
        const payload = JSON.stringify({ ids, constraints });
        if (requestKey.current?.payload !== payload) requestKey.current = { payload, key: crypto.randomUUID() };
        await selectionAPI.analyze(ids, constraints, requestKey.current!.key); requestKey.current = null; setNotice('选品分析任务已创建');
      }); }}><div className="grid sm:grid-cols-4 gap-3">
        {Object.entries({ platform: '平台', market: '目标市场', currency: '报告币种', budget: '最大现金预算', max_moq: '最大 MOQ', max_lead_time_days: '最长交期 天', min_margin: '最低贡献利润率 %' }).map(([key, label]) => <label key={key} className="text-xs text-neutral-400">{label}<input required className={input} type={['platform', 'market', 'currency'].includes(key) ? 'text' : 'number'}
          min={key === 'min_margin' || key === 'max_lead_time_days' ? 0 : key === 'budget' ? .01 : 1} max={key === 'min_margin' ? 100 : undefined} step={key === 'budget' || key === 'min_margin' ? .01 : 1}
          value={key === 'min_margin' ? constraints.min_margin * 100 : constraints[key as keyof SelectionConstraints]}
          onChange={e => setConstraints({ ...constraints, [key]: ['platform', 'market', 'currency'].includes(key) ? e.target.value : Number(e.target.value) / (key === 'min_margin' ? 100 : 1) })} /></label>)}
        </div><button disabled={busy || !!running || !!overview.error || !checked.length} className="btn-primary">{running ? '分析中…' : `分析 ${checked.length} 个候选`}</button></form>
        <FetchState {...tasks} onRetry={() => void tasks.refresh()} />
        {latest && <div className="flex flex-wrap gap-3 text-xs"><Link to={`/tasks/${latest.id}`} className="text-brand-400 underline">分析任务 · {runLabels[latest.status]}</Link>{latest.error && <span className="text-warning-300" role="alert">{latest.error}</span>}{running && <button disabled={busy} className="underline" onClick={() => void act(async () => { await runsAPI.act(latest.id, 'cancel'); })}>取消任务</button>}</div>}
      </section>
      {selection && <section className={panel}><h2 className="font-semibold">分析结果与证据</h2><p className="text-xs text-neutral-500">分析于 {new Date(selection.observed_at).toLocaleString()} · {selection.constraints.platform} / {selection.constraints.market} · {selection.constraints.currency} · 预算 {selection.constraints.budget}。修改资料或约束后请重新分析。</p>
        {selection.items.map(item => <article key={item.candidate_id} className="border-t border-neutral-800 pt-4 space-y-3"><div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{item.name} · {statusLabels[item.status]}</h3><p className="text-xs text-neutral-400">{item.score == null ? '资料不足或已淘汰，不评分' : `${item.category || '未分类'} 内规则分 ${item.score}`}</p></div>
          {selectionStale(item) && <p className="text-xs text-warning-300">候选资料已变化，请重新分析。</p>}
          {!!item.missing_fields.length && <p className="text-xs text-warning-300">待补证：{item.missing_fields.join('；')}</p>}{!!item.elimination_reasons.length && <p className="text-xs text-danger-400">淘汰原因：{item.elimination_reasons.join('；')}</p>}
          <p className="text-xs text-neutral-400">下一步：{item.next_step}</p>{item.economics && <EconomicsResult value={item.economics} />}
          <details className="text-xs"><summary className="cursor-pointer text-neutral-400">查看来源快照与评分口径</summary><p className="mt-2 text-neutral-500">{item.score_basis}</p><pre className="whitespace-pre-wrap break-all mt-2 max-h-80 overflow-auto">{JSON.stringify(item.evidence_snapshot, null, 2)}</pre></details>
          {item.status === 'ready_for_trial' && <button disabled={busy || !!overview.error || !!tasks.error || selectionStale(item)} className="btn-secondary" onClick={() => setTrialItem(item)}>拟定试销计划</button>}
        </article>)}
      </section>}
      {trialItem && <TrialForm key={trialItem.candidate_id} item={trialItem} onClose={() => setTrialItem(undefined)} onSaved={async () => { setTrialItem(undefined); await overview.refresh(); }} />}
      <section className={panel}><h2 className="font-semibold">试销草稿</h2><p className="text-xs text-neutral-500">仅保存本地计划，尚未采购、上架或投放。</p>{data?.trials.map(trial => <details key={trial.id} className="text-xs border-t border-neutral-800 pt-2"><summary className="cursor-pointer">{data.candidates.find(c => c.id === trial.candidate_id)?.name || trial.candidate_id} · {trial.plan.responsible_person} · {trial.plan.quantity} 件 · {trial.plan.observation_days} 天</summary><pre className="whitespace-pre-wrap break-all mt-2">{JSON.stringify(trial.plan, null, 2)}</pre></details>)}</section>
    </>}
    <Calculator />
  </div>;
}

function CandidateForm({ candidate, onClose, onSaved }: { candidate?: Candidate; onClose: () => void; onSaved: () => Promise<void> }) {
  const [value, setValue] = useState<CandidateInput>(() => candidate ? Object.fromEntries(Object.entries(candidate).filter(([k]) => !['id', 'created_at', 'updated_at'].includes(k))) as unknown as CandidateInput : freshCandidate());
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <form className={panel} onSubmit={async e => { e.preventDefault(); setBusy(true); setError(''); try { await selectionAPI.saveCandidate(value, candidate?.id); await onSaved(); } catch (err) { setError(errorText(err)); } finally { setBusy(false); } }}>
    <div className="flex justify-between"><h2 className="font-semibold">{candidate ? '编辑候选与补充依据' : '添加候选'}</h2><button type="button" className="text-xs underline" onClick={onClose}>关闭</button></div>
    <div className="grid sm:grid-cols-3 gap-3">{Object.entries({ name: '商品名称', platform: '平台', market: '目标市场', category: '品类', source: '候选来源', product_url: '商品链接', supplier: '供应商', moq: 'MOQ', lead_time_days: '交期 天' }).map(([key, label]) => <label key={key} className="text-xs text-neutral-400">{label}<input className={input} required={['name', 'platform', 'market', 'source'].includes(key)} type={['moq', 'lead_time_days'].includes(key) ? 'number' : 'text'} min={key === 'moq' ? 1 : 0} step={1} value={(value[key as keyof CandidateInput] as string | number | null) ?? ''} onChange={e => setValue({ ...value, [key]: ['moq', 'lead_time_days'].includes(key) ? e.target.value === '' ? null : Number(e.target.value) : e.target.value })} /></label>)}</div>
    <div className="grid sm:grid-cols-2 gap-3">{Object.entries({ compliance_confirmed: '合规资格 已由人工核验', logistics_compatible: '物流条件 已由人工核验' }).map(([key, label]) => <label key={key} className="text-xs text-neutral-400">{label}<select className={input} value={value[key as 'compliance_confirmed'] == null ? '' : String(value[key as 'compliance_confirmed'])} onChange={e => setValue({ ...value, [key]: e.target.value === '' ? null : e.target.value === 'true' })}><option value="">未知</option><option value="true">满足</option><option value="false">不满足</option></select></label>)}</div>
    {(['demand', 'competition', 'differentiation'] as const).map(key => <EvidenceEditor key={key} title={{ demand: '需求依据与稳定性', competition: '竞争进入机会 高分表示更易进入', differentiation: '差异化与团队适配' }[key]} value={value[key]} onChange={evidence => setValue({ ...value, [key]: evidence })} />)}
    <label className="text-xs flex gap-2"><input type="checkbox" checked={!!value.economics} onChange={e => setValue({ ...value, economics: e.target.checked ? newUnitInput() : null })} />填写费用与首批现金测算</label>
    {value.economics && <UnitFields value={value.economics} onChange={economics => setValue({ ...value, economics })} />}
    {error && <p role="alert" className="text-sm text-danger-400">{error}</p>}<button disabled={busy} className="btn-primary">{busy ? '保存中…' : '保存候选资料'}</button>
  </form>;
}

function EvidenceEditor({ title, value, onChange }: { title: string; value: MarketEvidence | null; onChange: (evidence: MarketEvidence | null) => void }) {
  return <div className="space-y-2 border-t border-neutral-800 pt-3"><label className="text-sm flex gap-2"><input type="checkbox" checked={!!value} onChange={e => onChange(e.target.checked ? { source: '', observed_at: '', description: '', score: null, estimated: true } : null)} />{title}</label>
    {value && <><div className="grid sm:grid-cols-3 gap-2"><label className="text-xs text-neutral-400">资料来源<input required className={input} value={value.source} onChange={e => onChange({ ...value, source: e.target.value })} /></label><label className="text-xs text-neutral-400">采样时间<input required type="datetime-local" className={input} value={localDateValue(value.observed_at)} onChange={e => onChange({ ...value, observed_at: e.target.value ? new Date(e.target.value).toISOString() : '' })} /></label><label className="text-xs text-neutral-400">人工评价 0 至 100<input required type="number" min={0} max={100} step={.1} className={input} value={value.score ?? ''} onChange={e => onChange({ ...value, score: e.target.value === '' ? null : Number(e.target.value) })} /></label></div>
    <label className="text-xs text-neutral-400 block">结论与原始指标<textarea required rows={2} maxLength={3000} className={input} value={value.description} onChange={e => onChange({ ...value, description: e.target.value })} /></label><label className="text-xs text-neutral-400 flex gap-2"><input type="checkbox" checked={value.estimated} onChange={e => onChange({ ...value, estimated: e.target.checked })} />包含估算，非已核验市场事实</label></>}
  </div>;
}

function Calculator() {
  const [value, setValue] = useState<UnitInput>(newUnitInput);
  const [result, setResult] = useState<{ input: string; value: Economics }>();
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const current = result?.input === JSON.stringify(value) ? result.value : undefined;
  return <section className={panel}><h2 className="font-semibold">单位贡献利润与压力测算</h2><form className="space-y-3" onSubmit={async e => { e.preventDefault(); setBusy(true); setError(''); const snapshot = JSON.stringify(value); try { const answer = await selectionAPI.calculate(value); setResult({ input: snapshot, value: answer }); } catch (err) { setError(errorText(err)); } finally { setBusy(false); } }}>
    <UnitFields value={value} onChange={setValue} /><button disabled={busy} className="btn-primary">{busy ? '测算中…' : '计算并比较情景'}</button>{error && <p role="alert" className="text-sm text-danger-400">{error}</p>}
    {current && <EconomicsResult value={current} />}{result && !current && <p className="text-xs text-warning-300">参数已修改，请重新计算。</p>}
  </form></section>;
}

function TrialForm({ item, onClose, onSaved }: { item: SelectionItem; onClose: () => void; onSaved: () => Promise<void> }) {
  const constraints = item.evidence_snapshot.constraints;
  const [value, setValue] = useState<TrialPlan>({ context_version: item.context_version, constraints, responsible_person: '', quantity: item.evidence_snapshot.candidate.moq || 1, max_cash: constraints.budget, advertising_budget: 0, observation_days: 30, stop_rule: '', target_margin: constraints.min_margin, max_return_rate: .05 });
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <form className={panel} onSubmit={async e => { e.preventDefault(); setBusy(true); setError(''); try { await selectionAPI.createTrial(item.candidate_id, value); await onSaved(); } catch (err) { setError(errorText(err)); } finally { setBusy(false); } }}>
    <div className="flex justify-between"><h2 className="font-semibold">{item.name} 的试销草稿</h2><button type="button" className="text-xs underline" onClick={onClose}>关闭</button></div>
    <div className="grid sm:grid-cols-3 gap-3">{Object.entries({ responsible_person: '负责人', quantity: '首批数量', max_cash: `最大现金 ${constraints.currency}`, advertising_budget: `广告预算 ${constraints.currency}`, observation_days: '观察窗口 天', target_margin: '目标贡献利润率 %', max_return_rate: '允许退货率 %' }).map(([key, label]) => <label key={key} className="text-xs text-neutral-400">{label}<input required className={input} type={key === 'responsible_person' ? 'text' : 'number'} min={key === 'quantity' ? 1 : key === 'observation_days' ? 7 : 0} step={['quantity', 'observation_days'].includes(key) ? 1 : .01} max={['target_margin', 'max_return_rate'].includes(key) ? 100 : undefined} value={['target_margin', 'max_return_rate'].includes(key) ? (value[key as 'target_margin'] * 100) : value[key as 'responsible_person']} onChange={e => setValue({ ...value, [key]: key === 'responsible_person' ? e.target.value : Number(e.target.value) / (['target_margin', 'max_return_rate'].includes(key) ? 100 : 1) })} /></label>)}</div>
    <label className="text-xs text-neutral-400 block">明确止损规则<textarea required maxLength={2000} className={input} rows={2} value={value.stop_rule} onChange={e => setValue({ ...value, stop_rule: e.target.value })} placeholder="达到什么预算、利润或售后条件时停止测试" /></label>
    <p className="text-xs text-neutral-500">保存时重新核验候选资料、费用和预算。只创建本地草稿，不采购、不投放。</p>{error && <p role="alert" className="text-sm text-danger-400">{error}</p>}<button disabled={busy} className="btn-primary">确认并保存试销草稿</button>
  </form>;
}

function ExistingProducts({ products, trends, onSaved }: { products: Product[]; trends: ProductTrend[]; onSaved: () => Promise<void> }) {
  const [value, setValue] = useState({ name: '', platform: '', price: '', cost: '', category: '', currency: '' });
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  return <section className={panel}><h2 className="font-semibold">已有商品与已记录趋势</h2><form className="space-y-3" onSubmit={async e => { e.preventDefault(); setBusy(true); setError(''); try { await productAnalysisAPI.addProduct(value.name, value.platform, Number(value.price), Number(value.cost), value.category, value.currency || undefined); setValue({ ...value, name: '', price: '', cost: '' }); await onSaved(); } catch (err) { setError(errorText(err)); } finally { setBusy(false); } }}>
    <div className="grid sm:grid-cols-3 gap-3">{Object.entries({ name: '商品名称', platform: '平台', price: '售价', cost: '采购成本', category: '品类', currency: '币种 如 USD' }).map(([key, label]) => <label key={key} className="text-xs text-neutral-400">{label}<input className={input} required={['name', 'price', 'cost'].includes(key)} type={['price', 'cost'].includes(key) ? 'number' : 'text'} min={0} step={.01} value={value[key as keyof typeof value]} onChange={e => setValue({ ...value, [key]: e.target.value })} /></label>)}</div>{error && <p role="alert" className="text-sm text-danger-400">{error}</p>}<button disabled={busy} className="btn-secondary">添加已有商品</button></form>
    {products.map(product => <div key={product.id} className="border-t border-neutral-800 py-3 flex justify-between text-sm"><span>{product.name} <span className="text-xs text-neutral-500">{product.platform} / {product.category}</span></span><span>{product.price} {product.currency || '币种未记录'} · 采购毛利率 {product.gross_margin == null ? '未知' : `${product.gross_margin.toFixed(1)}%`}</span></div>)}
    <p className="text-xs text-neutral-500">列表最多显示 500 条，汇总指标基于全部记录。新品推荐需进入候选池补证，采购毛利不能替代贡献利润。</p>
    <h3 className="text-sm font-semibold">已记录的关键词趋势</h3>{trends.length ? trends.map(trend => <p key={trend.id} className="text-xs text-neutral-400">{trend.keyword} · {trend.platform} · 搜索量 {trend.search_volume ?? '未知'} · {trend.trend_direction || '方向未知'} · {trend.recorded_at}</p>) : <p className="text-xs text-neutral-500">暂无授权或导入的趋势记录，添加商品不会自动生成市场数据。</p>}
  </section>;
}
