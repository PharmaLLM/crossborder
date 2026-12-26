import type { Economics, UnitInput } from '../services/assist';

import { unitLabels, localDateValue } from '../services/unitEconomics';

const inputClass = 'w-full rounded-lg border border-neutral-700 bg-neutral-950 px-3 py-2 text-sm text-neutral-100';
const rateKeys = ['platform_fee_rate', 'target_margin'];
export function UnitFields({ value, onChange }: { value: UnitInput; onChange: (value: UnitInput) => void }) {
  return <div className="space-y-3"><p className="text-xs text-neutral-400">全部金额使用同一币种，每件成本；未知留空，确认无费用才填 0。收入未扣退款，退款损失只在售后项计入一次。</p>
    <div className="grid sm:grid-cols-3 gap-3"><label className="text-xs text-neutral-400">币种<input required pattern="[A-Z]{3}" className={inputClass} value={value.currency} onChange={e => onChange({ ...value, currency: e.target.value.toUpperCase() })} /></label>
    {Object.entries(unitLabels).map(([key, label]) => {
      const current = value[key as keyof UnitInput] as number | null;
      const isRate = rateKeys.includes(key);
      return <label key={key} className="text-xs text-neutral-400">{label}<input className={inputClass} type="number"
        required={['net_revenue', 'initial_quantity', 'target_margin', 'fixed_launch_cost', 'cash_buffer'].includes(key)}
        min={key === 'initial_quantity' ? 1 : key === 'net_revenue' ? .01 : 0} max={isRate ? 100 : undefined}
        step={key === 'initial_quantity' ? 1 : .01} value={current == null ? '' : isRate ? current * 100 : current}
        onChange={e => onChange({ ...value, [key]: e.target.value === '' ? null : Number(e.target.value) / (isRate ? 100 : 1) })} /></label>;
    })}</div>
    <div className="grid sm:grid-cols-2 gap-3"><label className="text-xs text-neutral-400">费用来源与报价说明<input className={inputClass} maxLength={1000} value={value.source} onChange={e => onChange({ ...value, source: e.target.value })} /></label>
      <label className="text-xs text-neutral-400">报价时间<input type="datetime-local" className={inputClass} value={localDateValue(value.observed_at)} onChange={e => onChange({ ...value, observed_at: e.target.value ? new Date(e.target.value).toISOString() : '' })} /></label></div>
    <label className="text-xs text-neutral-400 flex gap-2 items-center"><input type="checkbox" checked={value.estimated} onChange={e => onChange({ ...value, estimated: e.target.checked })} />包含估算费用，尚需核验</label>
  </div>;
}
export function EconomicsResult({ value }: { value: Economics }) {
  if (!value.complete) return <p className="text-xs text-warning-300">无法完整测算，待补充：{value.missing_fields.map(k => unitLabels[k] || k).join('、')}</p>;
  return <div className="space-y-3"><div className="grid sm:grid-cols-3 gap-3 text-sm">
    <p>单位贡献利润 <strong>{value.contribution_profit?.toFixed(2)} {value.currency}</strong></p>
    <p>贡献利润率 <strong>{value.contribution_margin?.toFixed(2)}%</strong></p><p>首批现金需求 <strong>{value.initial_cash_required?.toFixed(2)} {value.currency}</strong></p>
    </div><div className="overflow-x-auto"><table className="w-full text-xs text-left min-w-[450px]"><thead className="text-neutral-400"><tr><th className="py-2">情景</th><th>单位收入</th><th>单位成本</th><th>单位贡献利润</th><th>贡献利润率</th></tr></thead>
    <tbody>{value.scenarios.map(s => <tr key={s.name} className="border-t border-neutral-800"><td className="py-2">{{ base: '基准', conservative: '保守', optimistic: '乐观' }[s.name]}</td><td>{s.net_revenue.toFixed(2)}</td><td>{s.total_variable_cost.toFixed(2)}</td><td className={s.contribution_profit < 0 ? 'text-danger-400' : 'text-success-400'}>{s.contribution_profit.toFixed(2)}</td><td>{s.contribution_margin.toFixed(2)}%</td></tr>)}</tbody></table></div>
    <p className="text-xs text-neutral-500">保守情景：售价 −10%、头程 +20%、获客成本 +40%；乐观情景：售价 +5%、获客成本 −10%。仅为敏感性分析。</p>
    <p className="text-xs text-neutral-400">盈亏平衡 ROAS {value.break_even_roas ?? '不可达'} · 目标 ROAS {value.target_roas ?? '不可达'}。仅适用于广告销售额与测算收入同口径且成交均归因广告的情况。</p>
    {value.warnings?.map(w => <p key={w} className="text-xs text-warning-300">{w}</p>)}
    <p className="text-xs text-neutral-500">贡献利润未扣固定经营开支，不等于会计净利润。现金需求含采购包装、头程税费、推广、固定启动成本及缓冲。</p>
  </div>;
}
