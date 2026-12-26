import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import { Shield, DollarSign, Package, Tag, FileText, Clock, Save, RotateCcw, Plus, X, Loader2 } from 'lucide-react';
import { guardrailsAPI } from '../services/api';
import { useAppStore } from '../store';

interface SafetyConfig {
  daily_max_spend: number;
  campaign_max_budget: number;
  budget_increase_max_pct: number;
  auto_pause_roas_threshold: number;
  auto_pause_acos_threshold: number;

  min_stock_threshold: number;
  stock_lock_threshold: number;
  max_reorder_quantity: number;
  prevent_oversell: boolean;

  max_price_change_pct: number;
  min_price: number;
  max_price: number;
  prevent_below_cost: boolean;

  max_daily_posts: number;
  post_cooldown_minutes: number;
  forbidden_keywords: string[];
  max_reply_length: number;

  api_calls_per_minute: number;
  listing_updates_per_hour: number;
  price_updates_per_hour: number;
}

const DEFAULT_CONFIG: SafetyConfig = {
  daily_max_spend: 500,
  campaign_max_budget: 200,
  budget_increase_max_pct: 20,
  auto_pause_roas_threshold: 0.8,
  auto_pause_acos_threshold: 0.5,

  min_stock_threshold: 5,
  stock_lock_threshold: 10,
  max_reorder_quantity: 1000,
  prevent_oversell: true,

  max_price_change_pct: 30,
  min_price: 0.99,
  max_price: 9999.99,
  prevent_below_cost: true,

  max_daily_posts: 10,
  post_cooldown_minutes: 30,
  forbidden_keywords: [],
  max_reply_length: 500,

  api_calls_per_minute: 60,
  listing_updates_per_hour: 20,
  price_updates_per_hour: 10,
};

function NumberInput({
  label,
  value,
  onChange,
  suffix,
  step = 1,
  min,
  max,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  suffix?: string;
  step?: number;
  min?: number;
  max?: number;
}) {
  return (
    <div className="space-y-1.5">
      <label className="text-xs text-neutral-400">{label}</label>
      <div className="relative">
        <input
          type="number"
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          step={step}
          min={min}
          max={max}
          className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500/50 text-neutral-200 tabular-nums"
        />
        {suffix && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-neutral-500">{suffix}</span>
        )}
      </div>
    </div>
  );
}

function ToggleSwitch({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between">
      <label className="text-xs text-neutral-400">{label}</label>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${
          checked ? 'bg-indigo-500' : 'bg-neutral-700'
        }`}
      >
        <span
          className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform ${
            checked ? 'translate-x-4.5' : 'translate-x-0.5'
          }`}
        />
      </button>
    </div>
  );
}

function TagList({
  label,
  tags,
  onAdd,
  onRemove,
}: {
  label: string;
  tags: string[];
  onAdd: (tag: string) => void;
  onRemove: (tag: string) => void;
}) {
  const [input, setInput] = useState('');

  const handleAdd = () => {
    const trimmed = input.trim();
    if (trimmed && !tags.includes(trimmed)) {
      onAdd(trimmed);
      setInput('');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleAdd();
    }
  };

  return (
    <div className="space-y-1.5">
      <label className="text-xs text-neutral-400">{label}</label>
      <div className="flex flex-wrap gap-1.5 mb-2">
        {tags.map((tag) => (
          <span
            key={tag}
            className="inline-flex items-center gap-1 px-2 py-0.5 text-xs bg-indigo-500/15 text-indigo-300 rounded-md"
          >
            {tag}
            <button
              type="button"
              onClick={() => onRemove(tag)}
              className="hover:text-indigo-100 transition-colors"
            >
              <X size={10} />
            </button>
          </span>
        ))}
        {tags.length === 0 && (
          <span className="text-xs text-neutral-600">暂无关键词</span>
        )}
      </div>
      <div className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="输入关键词后回车添加"
          className="flex-1 px-3 py-1.5 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500/50 text-neutral-200 placeholder:text-neutral-600"
        />
        <button
          type="button"
          onClick={handleAdd}
          disabled={!input.trim()}
          className="px-2.5 py-1.5 text-xs font-medium rounded-lg bg-indigo-500/15 text-indigo-400 hover:bg-indigo-500/25 transition-colors disabled:opacity-50 flex items-center gap-1"
        >
          <Plus size={12} />
          添加
        </button>
      </div>
    </div>
  );
}

const cardVariants = {
  hidden: { opacity: 0, y: 16 },
  visible: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.08, duration: 0.35, ease: 'easeOut' as const },
  }),
};

export default function SafetyValvesPage() {
  const { addToast } = useAppStore();
  const [config, setConfig] = useState<SafetyConfig>({ ...DEFAULT_CONFIG });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const fetchConfig = useCallback(async () => {
    setLoading(true);
    try {
      const res = await guardrailsAPI.getConfig();
      const data = res?.data || res || {};
      setConfig({
        daily_max_spend: data.daily_max_spend ?? DEFAULT_CONFIG.daily_max_spend,
        campaign_max_budget: data.campaign_max_budget ?? DEFAULT_CONFIG.campaign_max_budget,
        budget_increase_max_pct: data.budget_increase_max_pct ?? DEFAULT_CONFIG.budget_increase_max_pct,
        auto_pause_roas_threshold: data.auto_pause_roas_threshold ?? DEFAULT_CONFIG.auto_pause_roas_threshold,
        auto_pause_acos_threshold: data.auto_pause_acos_threshold ?? DEFAULT_CONFIG.auto_pause_acos_threshold,

        min_stock_threshold: data.min_stock_threshold ?? DEFAULT_CONFIG.min_stock_threshold,
        stock_lock_threshold: data.stock_lock_threshold ?? DEFAULT_CONFIG.stock_lock_threshold,
        max_reorder_quantity: data.max_reorder_quantity ?? DEFAULT_CONFIG.max_reorder_quantity,
        prevent_oversell: data.prevent_oversell ?? DEFAULT_CONFIG.prevent_oversell,

        max_price_change_pct: data.max_price_change_pct ?? DEFAULT_CONFIG.max_price_change_pct,
        min_price: data.min_price ?? DEFAULT_CONFIG.min_price,
        max_price: data.max_price ?? DEFAULT_CONFIG.max_price,
        prevent_below_cost: data.prevent_below_cost ?? DEFAULT_CONFIG.prevent_below_cost,

        max_daily_posts: data.max_daily_posts ?? DEFAULT_CONFIG.max_daily_posts,
        post_cooldown_minutes: data.post_cooldown_minutes ?? DEFAULT_CONFIG.post_cooldown_minutes,
        forbidden_keywords: data.forbidden_keywords ?? DEFAULT_CONFIG.forbidden_keywords,
        max_reply_length: data.max_reply_length ?? DEFAULT_CONFIG.max_reply_length,

        api_calls_per_minute: data.api_calls_per_minute ?? DEFAULT_CONFIG.api_calls_per_minute,
        listing_updates_per_hour: data.listing_updates_per_hour ?? DEFAULT_CONFIG.listing_updates_per_hour,
        price_updates_per_hour: data.price_updates_per_hour ?? DEFAULT_CONFIG.price_updates_per_hour,
      });
    } catch {
      setConfig({ ...DEFAULT_CONFIG });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchConfig();
  }, [fetchConfig]);

  const updateField = <K extends keyof SafetyConfig>(key: K, value: SafetyConfig[K]) => {
    setConfig((prev) => ({ ...prev, [key]: value }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await guardrailsAPI.updateConfig(config as unknown as Record<string, unknown>);
      addToast({ type: 'action', title: '保存成功', message: '安全阀配置已更新' });
    } catch {
      addToast({ type: 'alert', title: '保存失败', message: '请稍后重试' });
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => {
    setConfig({ ...DEFAULT_CONFIG });
    addToast({ type: 'action', title: '已重置', message: '已恢复为默认配置，请保存以生效' });
  };

  const handleAddKeyword = async (keyword: string) => {
    updateField('forbidden_keywords', [...config.forbidden_keywords, keyword]);
    try {
      await guardrailsAPI.addForbiddenKeyword(keyword);
    } catch {
      // silent
    }
  };

  const handleRemoveKeyword = async (keyword: string) => {
    updateField(
      'forbidden_keywords',
      config.forbidden_keywords.filter((k) => k !== keyword)
    );
    try {
      await guardrailsAPI.removeForbiddenKeyword(keyword);
    } catch {
      // silent
    }
  };

  const sections = [
    {
      id: 'ad_budget',
      title: '广告预算安全阀',
      icon: DollarSign,
      color: 'emerald',
      content: (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <NumberInput
            label="日最大支出 (daily_max_spend)"
            value={config.daily_max_spend}
            onChange={(v) => updateField('daily_max_spend', v)}
            suffix="USD"
            min={0}
          />
          <NumberInput
            label="活动最大预算 (campaign_max_budget)"
            value={config.campaign_max_budget}
            onChange={(v) => updateField('campaign_max_budget', v)}
            suffix="USD"
            min={0}
          />
          <NumberInput
            label="预算调整上限 (budget_increase_max_pct)"
            value={config.budget_increase_max_pct}
            onChange={(v) => updateField('budget_increase_max_pct', v)}
            suffix="%"
            min={0}
            max={100}
          />
          <NumberInput
            label="ROAS 自动暂停阈值 (auto_pause_roas_threshold)"
            value={config.auto_pause_roas_threshold}
            onChange={(v) => updateField('auto_pause_roas_threshold', v)}
            step={0.1}
            min={0}
          />
          <NumberInput
            label="ACOS 自动暂停阈值 (auto_pause_acos_threshold)"
            value={config.auto_pause_acos_threshold}
            onChange={(v) => updateField('auto_pause_acos_threshold', v)}
            step={0.01}
            min={0}
            max={1}
          />
        </div>
      ),
    },
    {
      id: 'inventory',
      title: '库存安全阀',
      icon: Package,
      color: 'amber',
      content: (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <NumberInput
            label="最低库存警戒线 (min_stock_threshold)"
            value={config.min_stock_threshold}
            onChange={(v) => updateField('min_stock_threshold', v)}
            min={0}
          />
          <NumberInput
            label="库存锁单阈值 (stock_lock_threshold)"
            value={config.stock_lock_threshold}
            onChange={(v) => updateField('stock_lock_threshold', v)}
            min={0}
          />
          <NumberInput
            label="最大补货量 (max_reorder_quantity)"
            value={config.max_reorder_quantity}
            onChange={(v) => updateField('max_reorder_quantity', v)}
            min={0}
          />
          <ToggleSwitch
            label="防止超卖 (prevent_oversell)"
            checked={config.prevent_oversell}
            onChange={(v) => updateField('prevent_oversell', v)}
          />
        </div>
      ),
    },
    {
      id: 'pricing',
      title: '价格安全阀',
      icon: Tag,
      color: 'rose',
      content: (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <NumberInput
            label="最大调整幅度 (max_price_change_pct)"
            value={config.max_price_change_pct}
            onChange={(v) => updateField('max_price_change_pct', v)}
            suffix="%"
            min={0}
            max={100}
          />
          <NumberInput
            label="最低限价 (min_price)"
            value={config.min_price}
            onChange={(v) => updateField('min_price', v)}
            step={0.01}
            min={0}
          />
          <NumberInput
            label="最高限价 (max_price)"
            value={config.max_price}
            onChange={(v) => updateField('max_price', v)}
            step={0.01}
            min={0}
          />
          <ToggleSwitch
            label="防止低于成本价 (prevent_below_cost)"
            checked={config.prevent_below_cost}
            onChange={(v) => updateField('prevent_below_cost', v)}
          />
        </div>
      ),
    },
    {
      id: 'content',
      title: '内容发布安全阀',
      icon: FileText,
      color: 'sky',
      content: (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <NumberInput
            label="每日最大发布数 (max_daily_posts)"
            value={config.max_daily_posts}
            onChange={(v) => updateField('max_daily_posts', v)}
            min={1}
          />
          <NumberInput
            label="发布冷却期 (post_cooldown_minutes)"
            value={config.post_cooldown_minutes}
            onChange={(v) => updateField('post_cooldown_minutes', v)}
            suffix="分钟"
            min={0}
          />
          <div className="md:col-span-2">
            <TagList
              label="禁止关键词列表 (forbidden_keywords)"
              tags={config.forbidden_keywords}
              onAdd={handleAddKeyword}
              onRemove={handleRemoveKeyword}
            />
          </div>
          <NumberInput
            label="最大回复长度 (max_reply_length)"
            value={config.max_reply_length}
            onChange={(v) => updateField('max_reply_length', v)}
            min={1}
          />
        </div>
      ),
    },
    {
      id: 'rate_limits',
      title: '操作频率限制',
      icon: Clock,
      color: 'violet',
      content: (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <NumberInput
            label="每分钟API调用上限 (api_calls_per_minute)"
            value={config.api_calls_per_minute}
            onChange={(v) => updateField('api_calls_per_minute', v)}
            min={1}
          />
          <NumberInput
            label="每小时Listing更新上限 (listing_updates_per_hour)"
            value={config.listing_updates_per_hour}
            onChange={(v) => updateField('listing_updates_per_hour', v)}
            min={1}
          />
          <NumberInput
            label="每小时价格更新上限 (price_updates_per_hour)"
            value={config.price_updates_per_hour}
            onChange={(v) => updateField('price_updates_per_hour', v)}
            min={1}
          />
        </div>
      ),
    },
  ];

  const colorMap: Record<string, { bg: string; icon: string; gradient: string }> = {
    emerald: { bg: 'bg-emerald-500/15', icon: 'text-emerald-400', gradient: 'from-emerald-500/5' },
    amber: { bg: 'bg-amber-500/15', icon: 'text-amber-400', gradient: 'from-amber-500/5' },
    rose: { bg: 'bg-rose-500/15', icon: 'text-rose-400', gradient: 'from-rose-500/5' },
    sky: { bg: 'bg-sky-500/15', icon: 'text-sky-400', gradient: 'from-sky-500/5' },
    violet: { bg: 'bg-violet-500/15', icon: 'text-violet-400', gradient: 'from-violet-500/5' },
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin text-indigo-400" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-indigo-500/15">
            <Shield size={20} className="text-indigo-400" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-neutral-100">安全阀</h1>
            <p className="text-sm text-neutral-400 mt-0.5">配置广告预算、库存、价格与内容发布的安全阈值</p>
          </div>
        </div>
      </div>

      {/* Section Cards */}
      <div className="space-y-4">
        {sections.map((section, i) => {
          const Icon = section.icon;
          const colors = colorMap[section.color] || colorMap.violet;
          return (
            <motion.div
              key={section.id}
              custom={i}
              variants={cardVariants}
              initial="hidden"
              animate="visible"
              className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden"
            >
              <div className={`p-5 border-b border-neutral-800 bg-gradient-to-r ${colors.gradient} to-transparent`}>
                <div className="flex items-center gap-3">
                  <div className={`p-2 rounded-lg ${colors.bg}`}>
                    <Icon size={18} className={colors.icon} />
                  </div>
                  <h3 className="text-sm font-semibold text-neutral-100">{section.title}</h3>
                </div>
              </div>
              <div className="p-5">
                {section.content}
              </div>
            </motion.div>
          );
        })}
      </div>

      {/* Action Buttons */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.5, duration: 0.3 }}
        className="flex items-center justify-end gap-3 pt-2 pb-4"
      >
        <button
          onClick={handleReset}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg bg-neutral-800 text-neutral-300 hover:bg-neutral-700 transition-colors border border-neutral-700"
        >
          <RotateCcw size={14} />
          恢复默认
        </button>
        <button
          onClick={handleSave}
          disabled={saving}
          className="flex items-center gap-1.5 px-5 py-2 text-sm font-medium rounded-lg bg-indigo-500 text-white hover:bg-indigo-600 transition-colors disabled:opacity-50"
        >
          {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
          保存配置
        </button>
      </motion.div>
    </div>
  );
}
