import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  BookOpen,
  Shield,
  Edit3,
  Save,
  X,
  CheckCircle,
  AlertCircle,
  TrendingUp,
} from 'lucide-react';
import { rulesAPI } from '../services/api';
import { useAppStore } from '../store';

type Platform = 'amazon' | 'shopify' | 'shopee';
type RuleTab = 'domain' | 'platform';

/* ------------------------------------------------------------------ */
/*  Weight bar helper                                                  */
/* ------------------------------------------------------------------ */
function WeightBar({ weight, label }: { weight: number; label: string }) {
  const pct = Math.round(weight * 100);
  const color =
    pct >= 20 ? 'bg-indigo-500' : pct >= 10 ? 'bg-violet-500' : 'bg-fuchsia-500/70';
  return (
    <div className="flex items-center gap-3 py-1.5">
      <span className="text-xs text-neutral-300 w-36 shrink-0 truncate" title={label}>
        {label}
      </span>
      <div className="flex-1 h-2 bg-neutral-800 rounded-full overflow-hidden">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.5, ease: 'easeOut' }}
          className={`h-full rounded-full ${color}`}
        />
      </div>
      <span className="text-xs text-neutral-400 w-10 text-right">{pct}%</span>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Section card wrapper                                               */
/* ------------------------------------------------------------------ */
function Section({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon: React.ElementType;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
      <div className="px-4 py-3 border-b border-neutral-800 flex items-center gap-2">
        <Icon size={16} className="text-indigo-400" />
        <h3 className="text-sm font-semibold text-neutral-200">{title}</h3>
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Rule row for compliance lists                                      */
/* ------------------------------------------------------------------ */
function RuleRow({
  label,
  value,
  pass,
}: {
  label: string;
  value?: string;
  pass?: boolean;
}) {
  return (
    <div className="flex items-start gap-3 py-2">
      {pass === true ? (
        <CheckCircle size={16} className="text-emerald-400 mt-0.5 shrink-0" />
      ) : pass === false ? (
        <AlertCircle size={16} className="text-red-400 mt-0.5 shrink-0" />
      ) : (
        <div className="w-4 h-4 rounded-full bg-neutral-700 mt-0.5 shrink-0" />
      )}
      <div className="min-w-0">
        <p className="text-sm text-neutral-200">{label}</p>
        {value && <p className="text-xs text-neutral-400 mt-0.5">{value}</p>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Listing sub-card                                                   */
/* ------------------------------------------------------------------ */
function ListingCard({
  title,
  rules,
}: {
  title: string;
  rules: Record<string, unknown>;
}) {
  const entries = Object.entries(rules);
  return (
    <div className="bg-neutral-800/60 rounded-lg p-3 space-y-1.5">
      <p className="text-xs font-semibold text-indigo-300 uppercase tracking-wider mb-2">
        {title}
      </p>
      {entries.map(([k, v]) => {
        const display =
          typeof v === 'boolean' ? (v ? '✓' : '✗') : Array.isArray(v) ? v.join(', ') : String(v);
        return (
          <div key={k} className="flex justify-between text-xs">
            <span className="text-neutral-400">{k}</span>
            <span className="text-neutral-200 text-right max-w-[60%] truncate" title={display}>
              {display}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main page                                                          */
/* ------------------------------------------------------------------ */
export default function RulesPage() {
  const { addToast } = useAppStore();

  const [platform, setPlatform] = useState<Platform>('amazon');
  const [ruleTab, setRuleTab] = useState<RuleTab>('domain');
  const [domainData, setDomainData] = useState<Record<string, any> | null>(null);
  const [platformData, setPlatformData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [rawYaml, setRawYaml] = useState('');
  const [saving, setSaving] = useState(false);

  /* ---------- fetch helpers ---------- */
  const fetchDomain = useCallback(
    (p: Platform) => {
      setLoading(true);
      rulesAPI
        .getDomainRules(p)
        .then((d) => setDomainData(d))
        .catch(() => setDomainData(null))
        .finally(() => setLoading(false));
    },
    [],
  );

  const fetchPlatform = useCallback(
    (p: Platform) => {
      setLoading(true);
      rulesAPI
        .getPlatformRules(p)
        .then((d) => setPlatformData(d))
        .catch(() => setPlatformData(null))
        .finally(() => setLoading(false));
    },
    [],
  );

  useEffect(() => {
    if (ruleTab === 'domain') fetchDomain(platform);
    else fetchPlatform(platform);
  }, [platform, ruleTab, fetchDomain, fetchPlatform]);

  /* ---------- edit / save ---------- */
  const handleEdit = () => {
    const data = ruleTab === 'domain' ? domainData : platformData;
    if (!data) return;
    setRawYaml(typeof data === 'string' ? data : JSON.stringify(data, null, 2));
    setEditing(true);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(rawYaml);
      } catch {
        addToast({ type: 'alert', title: '格式错误', message: '请输入有效的 JSON 格式' });
        setSaving(false);
        return;
      }
      if (ruleTab === 'domain') {
        await rulesAPI.updateDomainRules(platform, parsed);
        setDomainData(parsed);
      } else {
        await rulesAPI.updatePlatformRules(platform, parsed);
        setPlatformData(parsed);
      }
      setEditing(false);
      addToast({ type: 'action', title: '保存成功', message: `${platform} 规则已更新` });
    } catch {
      addToast({ type: 'alert', title: '保存失败', message: '请稍后重试' });
    } finally {
      setSaving(false);
    }
  };

  /* ---------- derived data ---------- */
  const currentData = ruleTab === 'domain' ? domainData : platformData;
  const version = currentData?.version || currentData?.updated_at?.slice(0, 7) || '—';

  const platforms: { key: Platform; label: string }[] = [
    { key: 'amazon', label: 'Amazon' },
    { key: 'shopify', label: 'Shopify' },
    { key: 'shopee', label: 'Shopee' },
  ];

  const ruleTabs: { key: RuleTab; label: string; icon: React.ElementType }[] = [
    { key: 'domain', label: '领域规则', icon: BookOpen },
    { key: 'platform', label: '合规规则', icon: Shield },
  ];

  /* ================================================================ */
  /*  Domain rules render                                              */
  /* ================================================================ */
  const renderDomain = () => {
    if (!domainData) return <EmptyRules />;
    const sa = domainData.search_algorithm || {};
    const lr = domainData.listing_rules || {};
    const pb = domainData.pricing_benchmarks || {};
    const ar = domainData.advertising_rules || {};
    const rr = domainData.review_rules || {};
    const ir = domainData.inventory_rules || {};
    const seor = domainData.seo_rules || {};
    const co = domainData.conversion_optimization || {};
    const mr = domainData.marketing_rules || {};
    const ra = domainData.recommended_apps || {};
    const cr = domainData.campaign_rules || {};
    const csr = domainData.customer_service_rules || {};
    const logr = domainData.logistics_rules || {};

    return (
      <div className="space-y-4">
        {/* Search Algorithm (Amazon / Shopee) */}
        {Object.keys(sa).length > 0 && (
          <Section title={sa.name || '搜索算法'} icon={TrendingUp}>
            {sa.description && (
              <p className="text-xs text-neutral-400 mb-3">{sa.description}</p>
            )}
            {Array.isArray(sa.key_factors) &&
              sa.key_factors.map((f: any) => (
                <WeightBar
                  key={f.factor}
                  weight={f.weight}
                  label={`${f.factor} — ${f.description || ''}`}
                />
              ))}
            {sa.cosmo_layer && (
              <div className="mt-3 p-3 bg-neutral-800/50 rounded-lg">
                <p className="text-xs font-semibold text-indigo-300 mb-1">COSMO 语义层</p>
                <p className="text-xs text-neutral-400">{sa.cosmo_layer.description}</p>
                {Array.isArray(sa.cosmo_layer.impact) && (
                  <ul className="mt-1 space-y-0.5">
                    {sa.cosmo_layer.impact.map((s: string, i: number) => (
                      <li key={i} className="text-xs text-neutral-400 flex gap-1">
                        <span className="text-indigo-400">•</span> {s}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            {sa.rufus_assistant && (
              <div className="mt-3 p-3 bg-neutral-800/50 rounded-lg">
                <p className="text-xs font-semibold text-indigo-300 mb-1">Rufus AI 购物助手</p>
                <p className="text-xs text-neutral-400">{sa.rufus_assistant.description}</p>
                {sa.rufus_assistant.adoption && (
                  <p className="text-xs text-neutral-500 mt-1">采用率: {sa.rufus_assistant.adoption}</p>
                )}
              </div>
            )}
          </Section>
        )}

        {/* SEO Rules (Shopify) */}
        {Object.keys(seor).length > 0 && (
          <Section title="SEO 规则" icon={TrendingUp}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(seor).map(([key, val]) =>
                typeof val === 'object' && val !== null ? (
                  <ListingCard key={key} title={key} rules={val as Record<string, unknown>} />
                ) : (
                  <div key={key} className="flex justify-between text-xs py-1">
                    <span className="text-neutral-400">{key}</span>
                    <span className="text-neutral-200">{String(val)}</span>
                  </div>
                ),
              )}
            </div>
          </Section>
        )}

        {/* Conversion Optimization (Shopify) */}
        {Object.keys(co).length > 0 && (
          <Section title="转化优化" icon={TrendingUp}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(co).map(([key, val]) => {
                if (typeof val === 'object' && val !== null && !Array.isArray(val)) {
                  return <ListingCard key={key} title={key} rules={val as Record<string, unknown>} />;
                }
                if (Array.isArray(val)) {
                  return (
                    <div key={key} className="bg-neutral-800/60 rounded-lg p-3">
                      <p className="text-xs font-semibold text-indigo-300 mb-2">{key}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {val.map((item: any, i: number) => (
                          <span key={i} className="px-2 py-0.5 text-xs bg-indigo-500/15 text-indigo-300 rounded">
                            {String(item)}
                          </span>
                        ))}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={key} className="flex justify-between text-xs py-1">
                    <span className="text-neutral-400">{key}</span>
                    <span className="text-neutral-200">{String(val)}</span>
                  </div>
                );
              })}
            </div>
          </Section>
        )}

        {/* Marketing Rules (Shopify) */}
        {Object.keys(mr).length > 0 && (
          <Section title="营销规则" icon={TrendingUp}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(mr).map(([key, val]) => {
                if (typeof val === 'object' && val !== null && !Array.isArray(val)) {
                  return <ListingCard key={key} title={key} rules={val as Record<string, unknown>} />;
                }
                if (Array.isArray(val)) {
                  return (
                    <div key={key} className="bg-neutral-800/60 rounded-lg p-3">
                      <p className="text-xs font-semibold text-indigo-300 mb-2">{key}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {val.map((item: any, i: number) => (
                          <span key={i} className="px-2 py-0.5 text-xs bg-indigo-500/15 text-indigo-300 rounded">
                            {String(item)}
                          </span>
                        ))}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={key} className="flex justify-between text-xs py-1">
                    <span className="text-neutral-400">{key}</span>
                    <span className="text-neutral-200">{String(val)}</span>
                  </div>
                );
              })}
            </div>
          </Section>
        )}

        {/* Recommended Apps (Shopify) */}
        {Object.keys(ra).length > 0 && (
          <Section title="推荐 Apps" icon={BookOpen}>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {Object.entries(ra).map(([category, apps]) => (
                <div key={category} className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs font-semibold text-indigo-300 mb-2">{category}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(Array.isArray(apps) ? apps : []).map((app: string) => (
                      <span key={app} className="px-2 py-0.5 text-xs bg-indigo-500/15 text-indigo-300 rounded">
                        {app}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Section>
        )}

        {/* Campaign Rules (Shopee) */}
        {Object.keys(cr).length > 0 && (
          <Section title="活动与促销规则" icon={TrendingUp}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(cr).map(([key, val]) => {
                if (typeof val === 'object' && val !== null && !Array.isArray(val)) {
                  return <ListingCard key={key} title={key} rules={val as Record<string, unknown>} />;
                }
                return (
                  <div key={key} className="flex justify-between text-xs py-1">
                    <span className="text-neutral-400">{key}</span>
                    <span className="text-neutral-200">{String(val)}</span>
                  </div>
                );
              })}
            </div>
          </Section>
        )}

        {/* Customer Service Rules (Shopee) */}
        {Object.keys(csr).length > 0 && (
          <Section title="客服规则" icon={BookOpen}>
            <ListingCard title="客服规则" rules={csr as Record<string, unknown>} />
          </Section>
        )}

        {/* Logistics Rules (Shopee) */}
        {Object.keys(logr).length > 0 && (
          <Section title="物流规则" icon={BookOpen}>
            <div className="space-y-2">
              {Array.isArray(logr.shipping_options) && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {logr.shipping_options.map((opt: any, i: number) => (
                    <div key={i} className="bg-neutral-800/60 rounded-lg p-3">
                      <p className="text-xs font-semibold text-indigo-300 mb-1">{opt.name}</p>
                      <div className="flex justify-between text-xs py-0.5">
                        <span className="text-neutral-400">时效</span>
                        <span className="text-neutral-200">{opt.days} 天</span>
                      </div>
                      {opt.free_threshold && (
                        <div className="flex justify-between text-xs py-0.5">
                          <span className="text-neutral-400">免运费门槛</span>
                          <span className="text-neutral-200">{opt.free_threshold}</span>
                        </div>
                      )}
                      {opt.surcharge && (
                        <div className="flex justify-between text-xs py-0.5">
                          <span className="text-neutral-400">附加费</span>
                          <span className="text-neutral-200">{opt.surcharge}</span>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {logr.preparation_time && (
                <ListingCard title="备货时间" rules={logr.preparation_time as Record<string, unknown>} />
              )}
            </div>
          </Section>
        )}

        {/* Listing Rules */}
        {Object.keys(lr).length > 0 && (
          <Section title="Listing 规则" icon={BookOpen}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(lr).map(([key, val]) =>
                typeof val === 'object' && val !== null ? (
                  <ListingCard key={key} title={key} rules={val as Record<string, unknown>} />
                ) : (
                  <div key={key} className="flex justify-between text-xs py-1">
                    <span className="text-neutral-400">{key}</span>
                    <span className="text-neutral-200">{String(val)}</span>
                  </div>
                ),
              )}
            </div>
          </Section>
        )}

        {/* Pricing Benchmarks */}
        {Object.keys(pb).length > 0 && (
          <Section title="定价基准" icon={TrendingUp}>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {pb.average_conversion_rate != null && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">平均转化率</p>
                  <p className="text-lg font-semibold text-indigo-300">
                    {typeof pb.average_conversion_rate === 'number'
                      ? `${(pb.average_conversion_rate * 100).toFixed(0)}%`
                      : String(pb.average_conversion_rate)}
                  </p>
                </div>
              )}
              {pb.buy_box_win_rate_by_pricing && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400 mb-2">Buy Box 胜率</p>
                  {Object.entries(pb.buy_box_win_rate_by_pricing).map(([k, v]) => (
                    <div key={k} className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">{k}</span>
                      <span className="text-neutral-200">{typeof v === 'number' ? `${(v as number * 100).toFixed(0)}%` : String(v)}</span>
                    </div>
                  ))}
                </div>
              )}
              {pb.competitive_price_threshold && (
                <div className="bg-neutral-800/60 rounded-lg p-3 sm:col-span-2">
                  <p className="text-xs text-neutral-400">竞争价格阈值</p>
                  <p className="text-sm text-neutral-200">{pb.competitive_price_threshold}</p>
                </div>
              )}
              {pb.price_change_rules && (
                <div className="bg-neutral-800/60 rounded-lg p-3 sm:col-span-2">
                  <p className="text-xs text-neutral-400 mb-2">调价规则</p>
                  {Object.entries(pb.price_change_rules).map(([k, v]) => (
                    <div key={k} className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">{k}</span>
                      <span className="text-neutral-200">{String(v)}</span>
                    </div>
                  ))}
                </div>
              )}
              {pb.free_shipping_threshold && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">免运费门槛</p>
                  <p className="text-sm text-neutral-200">{pb.free_shipping_threshold}</p>
                </div>
              )}
              {pb.price_anchoring && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">价格锚定</p>
                  <p className="text-sm text-neutral-200">{pb.price_anchoring}</p>
                </div>
              )}
              {pb.free_shipping && (
                <div className="bg-neutral-800/60 rounded-lg p-3 sm:col-span-2">
                  <p className="text-xs text-neutral-400">免运费策略</p>
                  <p className="text-sm text-neutral-200">{pb.free_shipping}</p>
                </div>
              )}
              {pb.bundle_deal && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">捆绑优惠</p>
                  <p className="text-sm text-neutral-200">{pb.bundle_deal}</p>
                </div>
              )}
              {Array.isArray(pb.new_rule_2026) && (
                <div className="bg-neutral-800/60 rounded-lg p-3 sm:col-span-2">
                  <p className="text-xs text-neutral-400 mb-2">2026 新规</p>
                  {pb.new_rule_2026.map((r: string, i: number) => (
                    <p key={i} className="text-xs text-neutral-300 flex gap-1 py-0.5">
                      <span className="text-indigo-400">•</span> {r}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </Section>
        )}

        {/* Advertising Rules */}
        {Object.keys(ar).length > 0 && (
          <Section title="广告规则" icon={TrendingUp}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {ar.sponsored_products && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs font-semibold text-indigo-300 mb-2">Sponsored Products</p>
                  {ar.sponsored_products.default_bid && (
                    <div className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">默认竞价</span>
                      <span className="text-neutral-200">{ar.sponsored_products.default_bid}</span>
                    </div>
                  )}
                  {ar.sponsored_products.acos_target && (
                    <div className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">ACOS 目标</span>
                      <span className="text-neutral-200">{ar.sponsored_products.acos_target}</span>
                    </div>
                  )}
                  {ar.sponsored_products.roas_target && (
                    <div className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">ROAS 目标</span>
                      <span className="text-neutral-200">{ar.sponsored_products.roas_target}</span>
                    </div>
                  )}
                </div>
              )}
              {ar.sponsored_brands && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs font-semibold text-indigo-300 mb-2">Sponsored Brands</p>
                  {Object.entries(ar.sponsored_brands).map(([k, v]) => (
                    <div key={k} className="flex justify-between text-xs py-0.5">
                      <span className="text-neutral-400">{k}</span>
                      <span className="text-neutral-200">{String(v)}</span>
                    </div>
                  ))}
                </div>
              )}
              {ar.external_traffic && (
                <div className="bg-neutral-800/60 rounded-lg p-3 md:col-span-2">
                  <p className="text-xs font-semibold text-indigo-300 mb-2">站外流量</p>
                  <p className="text-xs text-neutral-400">{ar.external_traffic.importance}</p>
                  {Array.isArray(ar.external_traffic.channels) && (
                    <div className="flex flex-wrap gap-2 mt-2">
                      {ar.external_traffic.channels.map((ch: string) => (
                        <span
                          key={ch}
                          className="px-2 py-0.5 text-xs bg-indigo-500/15 text-indigo-300 rounded"
                        >
                          {ch}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </Section>
        )}

        {/* Review Rules */}
        {Object.keys(rr).length > 0 && (
          <Section title="评论规则" icon={BookOpen}>
            <div className="space-y-2">
              {rr.response_time && (
                <div className="flex justify-between text-xs py-1">
                  <span className="text-neutral-400">回复时效</span>
                  <span className="text-neutral-200">{rr.response_time}</span>
                </div>
              )}
              {rr.negative_review_threshold != null && (
                <div className="flex justify-between text-xs py-1">
                  <span className="text-neutral-400">差评阈值</span>
                  <span className="text-neutral-200">{rr.negative_review_threshold}</span>
                </div>
              )}
              {rr.vip_reviewer_threshold && (
                <div className="flex justify-between text-xs py-1">
                  <span className="text-neutral-400">VIP 评论者</span>
                  <span className="text-neutral-200">{rr.vip_reviewer_threshold}</span>
                </div>
              )}
              {Array.isArray(rr.prohibited_actions) && (
                <div className="mt-2">
                  <p className="text-xs text-neutral-400 mb-1">禁止行为</p>
                  {rr.prohibited_actions.map((a: string, i: number) => (
                    <RuleRow key={i} label={a} pass={false} />
                  ))}
                </div>
              )}
              {Array.isArray(rr.new_rule_2026) && (
                <div className="mt-2 p-3 bg-neutral-800/50 rounded-lg">
                  <p className="text-xs text-neutral-400 mb-1">2026 新规</p>
                  {rr.new_rule_2026.map((r: string, i: number) => (
                    <p key={i} className="text-xs text-neutral-300 flex gap-1 py-0.5">
                      <span className="text-indigo-400">•</span> {r}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </Section>
        )}

        {/* Inventory Rules */}
        {Object.keys(ir).length > 0 && (
          <Section title="库存规则" icon={BookOpen}>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {ir.restock_lead_time_days != null && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">补货前置时间</p>
                  <p className="text-lg font-semibold text-indigo-300">{ir.restock_lead_time_days} 天</p>
                </div>
              )}
              {ir.safety_stock_days != null && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">安全库存天数</p>
                  <p className="text-lg font-semibold text-indigo-300">{ir.safety_stock_days} 天</p>
                </div>
              )}
              {ir.long_term_storage_threshold != null && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">长期仓储阈值</p>
                  <p className="text-lg font-semibold text-indigo-300">{ir.long_term_storage_threshold} 天</p>
                </div>
              )}
              {ir.iul_threshold != null && (
                <div className="bg-neutral-800/60 rounded-lg p-3">
                  <p className="text-xs text-neutral-400">IUL 阈值</p>
                  <p className="text-lg font-semibold text-indigo-300">{ir.iul_threshold}</p>
                </div>
              )}
              {ir.stock_display && (
                <ListingCard title="库存显示" rules={ir.stock_display as Record<string, unknown>} />
              )}
              {ir.reorder_rules && (
                <ListingCard title="补货规则" rules={ir.reorder_rules as Record<string, unknown>} />
              )}
              {Array.isArray(ir.new_rule_2026) && (
                <div className="bg-neutral-800/60 rounded-lg p-3 sm:col-span-2">
                  <p className="text-xs text-neutral-400 mb-1">2026 新规</p>
                  {ir.new_rule_2026.map((r: string, i: number) => (
                    <p key={i} className="text-xs text-neutral-300 flex gap-1 py-0.5">
                      <span className="text-indigo-400">•</span> {r}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </Section>
        )}
      </div>
    );
  };

  /* ================================================================ */
  /*  Platform (compliance) rules render                               */
  /* ================================================================ */
  const renderPlatform = () => {
    if (!platformData) return <EmptyRules />;

    const lc = platformData.listing_compliance || {};
    const pc = platformData.pricing_compliance || {};
    const rc = platformData.review_compliance || {};
    const dc = platformData.data_compliance || {};
    const ks = platformData.keyword_stuffing_compliance || {};
    const ac = platformData.advertising_compliance || {};
    const pr = platformData.product_restrictions || {};

    const renderComplianceSection = (
      title: string,
      data: Record<string, any>,
      icon: React.ElementType,
    ) => {
      const entries = Object.entries(data);
      if (entries.length === 0) return null;
      return (
        <Section title={title} icon={icon}>
          <div className="space-y-1">
            {entries.map(([k, v]) => {
              if (typeof v === 'boolean') {
                return <RuleRow key={k} label={k} pass={v} />;
              }
              if (typeof v === 'string') {
                return <RuleRow key={k} label={k} value={v} />;
              }
              if (Array.isArray(v)) {
                return (
                  <div key={k} className="py-1.5">
                    <p className="text-xs text-neutral-300 font-medium mb-1">{k}</p>
                    {v.map((item: any, i: number) => {
                      if (typeof item === 'string') {
                        return <RuleRow key={i} label={item} />;
                      }
                      if (typeof item === 'object' && item !== null) {
                        return (
                          <RuleRow
                            key={i}
                            label={item.rule || item.type || item.category || JSON.stringify(item)}
                            value={item.description || item.use_case || item.enforcement || ''}
                            pass={item.compliant}
                          />
                        );
                      }
                      return null;
                    })}
                  </div>
                );
              }
              if (typeof v === 'object' && v !== null) {
                return (
                  <div key={k} className="py-1.5">
                    <p className="text-xs text-neutral-300 font-medium mb-1">{k}</p>
                    {Object.entries(v).map(([sk, sv]) => {
                      if (typeof sv === 'boolean') {
                        return <RuleRow key={sk} label={sk} pass={sv} />;
                      }
                      return <RuleRow key={sk} label={sk} value={String(sv)} />;
                    })}
                  </div>
                );
              }
              return null;
            })}
          </div>
        </Section>
      );
    };

    return (
      <div className="space-y-4">
        {renderComplianceSection('Listing 合规', lc, BookOpen)}
        {Object.keys(ks).length > 0 && renderComplianceSection('关键词堆砌合规', ks, AlertCircle)}
        {renderComplianceSection('定价合规', pc, TrendingUp)}
        {renderComplianceSection('评论合规', rc, BookOpen)}
        {Object.keys(ac).length > 0 && renderComplianceSection('广告合规', ac, TrendingUp)}
        {renderComplianceSection('数据合规', dc, Shield)}
        {Object.keys(pr).length > 0 && renderComplianceSection('商品限制', pr, AlertCircle)}
      </div>
    );
  };

  /* ================================================================ */
  /*  Empty state                                                      */
  /* ================================================================ */
  const EmptyRules = () => (
    <div className="flex flex-col items-center justify-center py-20 text-neutral-500">
      <BookOpen size={40} className="mb-3 opacity-40" />
      <p className="text-sm">暂无规则数据</p>
      <p className="text-xs mt-1">请确认后端服务已启动并返回规则配置</p>
    </div>
  );

  /* ================================================================ */
  /*  Render                                                           */
  /* ================================================================ */
  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-neutral-100">规则引擎</h1>
          <p className="text-sm text-neutral-400">查看与编辑各平台领域规则与合规规则</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="px-2.5 py-1 text-xs font-medium bg-indigo-500/15 text-indigo-300 rounded-lg border border-indigo-500/20">
            {version}
          </span>
          {!editing ? (
            <button
              onClick={handleEdit}
              disabled={!currentData}
              className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-indigo-500/15 text-indigo-300 rounded-lg hover:bg-indigo-500/25 transition-colors disabled:opacity-40 border border-indigo-500/20"
            >
              <Edit3 size={14} /> 编辑
            </button>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={handleSave}
                disabled={saving}
                className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-indigo-500 text-white rounded-lg hover:bg-indigo-600 transition-colors disabled:opacity-50"
              >
                <Save size={14} /> {saving ? '保存中...' : '保存'}
              </button>
              <button
                onClick={() => setEditing(false)}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-neutral-400 rounded-lg hover:text-neutral-200 hover:bg-neutral-800 transition-colors"
              >
                <X size={14} /> 取消
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Platform tabs */}
      <div className="flex gap-1 p-1 bg-neutral-900/80 rounded-xl border border-neutral-800 w-fit">
        {platforms.map((p) => (
          <button
            key={p.key}
            onClick={() => {
              setPlatform(p.key);
              setEditing(false);
            }}
            className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
              platform === p.key
                ? 'bg-indigo-500 text-white shadow-lg shadow-indigo-500/25'
                : 'text-neutral-400 hover:text-neutral-200 hover:bg-neutral-800'
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Rule type tabs */}
      <div className="flex gap-2">
        {ruleTabs.map((t) => (
          <button
            key={t.key}
            onClick={() => {
              setRuleTab(t.key);
              setEditing(false);
            }}
            className={`flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
              ruleTab === t.key
                ? 'bg-indigo-500/15 text-indigo-300 border border-indigo-500/30'
                : 'text-neutral-400 hover:text-neutral-200 border border-transparent'
            }`}
          >
            <t.icon size={15} /> {t.label}
          </button>
        ))}
      </div>

      {/* Edit textarea */}
      <AnimatePresence>
        {editing && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
              <textarea
                value={rawYaml}
                onChange={(e) => setRawYaml(e.target.value)}
                rows={20}
                className="w-full bg-neutral-950 text-neutral-200 text-xs font-mono p-3 rounded-lg border border-neutral-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 resize-y"
                spellCheck={false}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Content */}
      {loading ? (
        <div className="flex items-center justify-center py-20">
          <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
        </div>
      ) : ruleTab === 'domain' ? (
        renderDomain()
      ) : (
        renderPlatform()
      )}
    </motion.div>
  );
}
