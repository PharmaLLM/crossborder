/**
 * v2.1.0 Agentic Landing Page 预览与生成页面
 *
 * 给 AI Agent 看的商品信息页
 *
 * 功能:
 *  - 选择商品 → 一键生成 Landing Page(LLM 4 子任务并发:卖点/打标/FAQ/图片)
 *  - 预览 JSON-LD(schema.org/Product,可复制)
 *  - 预览自然语言打标(chips)
 *  - 预览核心卖点列表
 *  - 预览 FAQ 折叠
 *  - 版本切换(同商品多版本)
 *  - 删除 Landing Page
 */
import { useState, useEffect, useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import {
  Sparkles, FileJson, Tag, HelpCircle, Image as ImageIcon, Loader2,
  Trash2, Copy, Check, RefreshCw, ChevronDown, ChevronRight, Plus,
} from 'lucide-react';
import { ontologyAPI, productAnalysisAPI } from '../services/api';
import { useAppStore } from '../store';
import type { AgenticLandingPage } from '../types';

// 简单的 JSON 语法高亮(用 dangerouslySetInnerHTML)
function syntaxHighlightJson(json: string): string {
  try {
    const parsed = JSON.parse(json);
    const formatted = JSON.stringify(parsed, null, 2);
    return formatted
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g, (match) => {
        let cls = 'text-amber-600 dark:text-amber-400'; // number
        if (/^"/.test(match)) {
          if (/:$/.test(match)) {
            cls = 'text-indigo-600 dark:text-indigo-400'; // key
          } else {
            cls = 'text-emerald-600 dark:text-emerald-400'; // string
          }
        } else if (/true|false/.test(match)) {
          cls = 'text-purple-600 dark:text-purple-400'; // boolean
        } else if (/null/.test(match)) {
          cls = 'text-gray-500 dark:text-gray-400'; // null
        }
        return `<span class="${cls}">${match}</span>`;
      });
  } catch {
    return json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
}

export default function LandingPagePreviewPage() {
  const [products, setProducts] = useState<Array<{ product_id: string; name: string; category?: string; price?: number }>>([]);
  const [selectedProductId, setSelectedProductId] = useState('');
  const [targetAudience, setTargetAudience] = useState('');
  const [landing, setLanding] = useState<AgenticLandingPage | null>(null);
  const [landingsList, setLandingsList] = useState<AgenticLandingPage[]>([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [expandedFaqs, setExpandedFaqs] = useState<Set<number>>(new Set());

  const addToast = useAppStore((s) => s.addToast);

  // 加载商品列表 + 已有 Landing Page 列表
  const loadInitial = useCallback(async () => {
    setLoading(true);
    try {
      const [prodRes, listRes] = await Promise.all([
        productAnalysisAPI.getProducts(200).catch(() => null),
        ontologyAPI.listLandings(100).catch(() => null),
      ]);
      if (prodRes) {
        // 兼容不同返回结构
        const prods = Array.isArray(prodRes) ? prodRes : (prodRes.data || prodRes.products || []);
        setProducts(prods);
        if (prods.length > 0 && !selectedProductId) {
          setSelectedProductId(prods[0].product_id);
        }
      }
      if (listRes?.success && listRes.data) {
        setLandingsList(listRes.data);
      }
    } catch (err) {
      console.error('LandingPage init failed:', err);
    } finally {
      setLoading(false);
    }
  }, [selectedProductId]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  // 选中商品时自动加载其最新 Landing Page
  useEffect(() => {
    if (!selectedProductId) return;
    ontologyAPI
      .getLanding(selectedProductId, 0)
      .then((res) => {
        if (res?.success && res.data) {
          setLanding(res.data);
        } else {
          setLanding(null);
        }
      })
      .catch(() => setLanding(null));
  }, [selectedProductId]);

  const handleGenerate = async () => {
    if (!selectedProductId) {
      addToast({ type: 'alert', title: '未选择商品', message: '请先选择一个商品' });
      return;
    }
    setGenerating(true);
    try {
      const res = await ontologyAPI.generateLanding(selectedProductId, targetAudience);
      if (res?.success && res.data) {
        setLanding(res.data);
        addToast({ type: 'info', title: '生成成功', message: `Landing Page v${res.data.version} 已生成` });
        // 刷新列表
        const listRes = await ontologyAPI.listLandings(100);
        if (listRes?.success && listRes.data) {
          setLandingsList(listRes.data);
        }
      } else {
        addToast({ type: 'alert', title: '生成失败', message: res?.error || '未知错误' });
      }
    } catch (err) {
      console.error('Generate failed:', err);
      addToast({ type: 'alert', title: '生成失败', message: String(err) });
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async () => {
    if (!landing) return;
    if (!confirm(`确认删除 Landing Page v${landing.version}?`)) return;
    try {
      const res = await ontologyAPI.deleteLanding(landing.landing_id);
      if (res?.success) {
        addToast({ type: 'info', title: '已删除', message: 'Landing Page 已删除' });
        setLanding(null);
        const listRes = await ontologyAPI.listLandings(100);
        if (listRes?.success && listRes.data) {
          setLandingsList(listRes.data);
        }
      } else {
        addToast({ type: 'alert', title: '删除失败', message: res?.error || '未知错误' });
      }
    } catch (err) {
      addToast({ type: 'alert', title: '删除失败', message: String(err) });
    }
  };

  const handleCopyJson = async () => {
    if (!landing) return;
    const text = typeof landing.structured_jsonld === 'string'
      ? landing.structured_jsonld
      : JSON.stringify(landing.structured_jsonld, null, 2);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
      addToast({ type: 'info', title: '已复制', message: 'JSON-LD 已复制到剪贴板' });
    } catch (err) {
      addToast({ type: 'alert', title: '复制失败', message: String(err) });
    }
  };

  const toggleFaq = (idx: number) => {
    const next = new Set(expandedFaqs);
    if (next.has(idx)) {
      next.delete(idx);
    } else {
      next.add(idx);
    }
    setExpandedFaqs(next);
  };

  // 解析 JSON-LD(可能是 string 或 object)
  const jsonldString = useMemo(() => {
    if (!landing) return '';
    return typeof landing.structured_jsonld === 'string'
      ? landing.structured_jsonld
      : JSON.stringify(landing.structured_jsonld, null, 2);
  }, [landing]);

  const highlightedJson = useMemo(() => syntaxHighlightJson(jsonldString), [jsonldString]);

  return (
    <div className="min-h-full max-w-7xl mx-auto space-y-6 bg-neutral-950 p-4 md:p-6 text-neutral-100 [&_.bg-white]:!bg-neutral-900 [&_.bg-gray-50]:!bg-neutral-950 [&_.bg-gray-800]:!bg-neutral-900 [&_.bg-gray-900]:!bg-neutral-950 [&_.text-gray-900]:!text-neutral-100 [&_.text-gray-800]:!text-neutral-200 [&_.text-gray-700]:!text-neutral-300 [&_.text-gray-600]:!text-neutral-400 [&_.text-gray-500]:!text-neutral-500 [&_.border-gray-100]:!border-neutral-800 [&_.border-gray-300]:!border-neutral-700 [&_.border-gray-700]:!border-neutral-800">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col md:flex-row md:items-center md:justify-between gap-4"
      >
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-md">
            <Sparkles size={20} className="text-white" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">智能体商品页</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              v2.1.0 Agentic Landing Page · 给 AI Agent 看的商品信息页(JSON-LD + 自然语言打标)
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadInitial}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800 disabled:opacity-50"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            刷新
          </button>
        </div>
      </motion.div>

      {/* 商品选择 + 生成按钮 */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700"
      >
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-5">
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1">
              选择商品
            </label>
            <select
              value={selectedProductId}
              onChange={(e) => setSelectedProductId(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900 text-gray-900 dark:text-white"
            >
              {products.length === 0 && <option value="">(无商品,请先在产品分析页添加)</option>}
              {products.map((p) => (
                <option key={p.product_id} value={p.product_id}>
                  {p.name} ({p.product_id})
                </option>
              ))}
            </select>
          </div>
          <div className="md:col-span-5">
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1">
              目标受众(可选)
            </label>
            <input
              type="text"
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
              placeholder="如:加州户外露营爱好者"
              className="w-full px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900 text-gray-900 dark:text-white"
            />
          </div>
          <div className="md:col-span-2">
            <button
              onClick={handleGenerate}
              disabled={generating || !selectedProductId}
              className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {generating ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
              {generating ? '生成中...' : '生成'}
            </button>
          </div>
        </div>
        {generating && (
          <div className="mt-3 text-xs text-indigo-600 dark:text-indigo-400 flex items-center gap-2">
            <Loader2 size={12} className="animate-spin" />
            LLM 正在解构商品,4 个子任务并发:卖点提取 / 自然语言打标 / FAQ 预测 / 图片描述...
          </div>
        )}
      </motion.div>

      {/* 主体内容 */}
      {!landing ? (
        <div className="bg-white dark:bg-gray-800 rounded-xl p-12 shadow-sm border border-gray-100 dark:border-gray-700 text-center">
          <FileJson size={48} className="mx-auto text-gray-300 dark:text-gray-600 mb-3" />
          <p className="text-gray-500 dark:text-gray-400">
            {selectedProductId ? '该商品暂无 Landing Page,点击上方"生成"按钮创建' : '请先选择一个商品'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* 左:JSON-LD */}
          <motion.div
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden"
          >
            <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 dark:border-gray-700">
              <div className="flex items-center gap-2">
                <FileJson size={16} className="text-indigo-600 dark:text-indigo-400" />
                <span className="text-sm font-semibold text-gray-900 dark:text-white">JSON-LD(schema.org/Product)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-gray-500 dark:text-gray-400">v{landing.version}</span>
                <button
                  onClick={handleCopyJson}
                  className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700"
                >
                  {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
                  {copied ? '已复制' : '复制'}
                </button>
              </div>
            </div>
            <pre className="text-xs font-mono p-4 overflow-auto max-h-[600px] bg-gray-50 dark:bg-gray-900 text-gray-800 dark:text-gray-200">
              <code dangerouslySetInnerHTML={{ __html: highlightedJson }} />
            </pre>
          </motion.div>

          {/* 右:自然语言字段 */}
          <motion.div
            initial={{ opacity: 0, x: 10 }}
            animate={{ opacity: 1, x: 0 }}
            className="space-y-4"
          >
            {/* 自然语言打标 */}
            <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700">
              <div className="flex items-center gap-2 mb-3">
                <Tag size={16} className="text-emerald-600 dark:text-emerald-400" />
                <span className="text-sm font-semibold text-gray-900 dark:text-white">自然语言打标</span>
                <span className="text-xs text-gray-500 dark:text-gray-400">
                  ({landing.natural_language_tags?.length || 0})
                </span>
              </div>
              {landing.natural_language_tags?.length ? (
                <div className="flex flex-wrap gap-2">
                  {landing.natural_language_tags.map((tag, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center px-2.5 py-1 text-xs rounded-full bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-400 dark:text-gray-500">(无打标数据)</p>
              )}
            </div>

            {/* 核心卖点 */}
            <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700">
              <div className="flex items-center gap-2 mb-3">
                <Sparkles size={16} className="text-amber-600 dark:text-amber-400" />
                <span className="text-sm font-semibold text-gray-900 dark:text-white">核心卖点</span>
                <span className="text-xs text-gray-500 dark:text-gray-400">
                  ({landing.primary_selling_points?.length || 0})
                </span>
              </div>
              {landing.primary_selling_points?.length ? (
                <ul className="space-y-1.5">
                  {landing.primary_selling_points.map((sp, i) => (
                    <li key={i} className="text-sm text-gray-700 dark:text-gray-200 flex items-start gap-2">
                      <span className="text-amber-500 mt-0.5">•</span>
                      <span>{sp}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-gray-400 dark:text-gray-500">(无卖点数据)</p>
              )}
            </div>

            {/* FAQ */}
            <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700">
              <div className="flex items-center gap-2 mb-3">
                <HelpCircle size={16} className="text-purple-600 dark:text-purple-400" />
                <span className="text-sm font-semibold text-gray-900 dark:text-white">AI Agent 可能问的 FAQ</span>
                <span className="text-xs text-gray-500 dark:text-gray-400">
                  ({landing.faqs?.length || 0})
                </span>
              </div>
              {landing.faqs?.length ? (
                <div className="space-y-1.5">
                  {landing.faqs.map((faq, i) => (
                    <div key={i} className="border border-gray-100 dark:border-gray-700 rounded-lg overflow-hidden">
                      <button
                        onClick={() => toggleFaq(i)}
                        className="w-full flex items-center justify-between px-3 py-2 text-left text-sm font-medium text-gray-800 dark:text-gray-100 hover:bg-gray-50 dark:hover:bg-gray-700/50"
                      >
                        <span>Q{i + 1}: {faq.question}</span>
                        {expandedFaqs.has(i) ? (
                          <ChevronDown size={14} className="text-gray-400 flex-shrink-0" />
                        ) : (
                          <ChevronRight size={14} className="text-gray-400 flex-shrink-0" />
                        )}
                      </button>
                      {expandedFaqs.has(i) && (
                        <div className="px-3 py-2 text-sm text-gray-600 dark:text-gray-300 bg-gray-50 dark:bg-gray-900/50 border-t border-gray-100 dark:border-gray-700">
                          {faq.answer}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-400 dark:text-gray-500">(无 FAQ 数据)</p>
              )}
            </div>
          </motion.div>
        </div>
      )}

      {/* 图片描述 + 删除按钮 */}
      {landing && (landing.image_descriptions?.length || 0) > 0 && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700"
        >
          <div className="flex items-center gap-2 mb-3">
            <ImageIcon size={16} className="text-blue-600 dark:text-blue-400" />
            <span className="text-sm font-semibold text-gray-900 dark:text-white">图片描述</span>
            <span className="text-xs text-gray-500 dark:text-gray-400">
              ({landing.image_descriptions?.length || 0})
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {landing.image_descriptions?.map((img, i) => (
              <div
                key={i}
                className="border border-gray-100 dark:border-gray-700 rounded-lg p-3 bg-gray-50 dark:bg-gray-900/50"
              >
                {img.url && (
                  <div className="text-xs text-blue-600 dark:text-blue-400 truncate mb-1.5 font-mono">
                    {img.url}
                  </div>
                )}
                <div className="text-sm text-gray-700 dark:text-gray-200 mb-1.5">{img.desc}</div>
                {img.objects && img.objects.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {img.objects.map((obj, j) => (
                      <span
                        key={j}
                        className="inline-flex px-1.5 py-0.5 text-[10px] rounded bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                      >
                        {obj}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="mt-4 pt-4 border-t border-gray-100 dark:border-gray-700 flex justify-end">
            <button
              onClick={handleDelete}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border border-red-300 dark:border-red-800 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20"
            >
              <Trash2 size={14} />
              删除此 Landing Page
            </button>
          </div>
        </motion.div>
      )}

      {/* 所有 Landing Page 列表 */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700"
      >
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <FileJson size={16} className="text-gray-600 dark:text-gray-400" />
            <span className="text-sm font-semibold text-gray-900 dark:text-white">所有 Landing Page</span>
            <span className="text-xs text-gray-500 dark:text-gray-400">({landingsList.length})</span>
          </div>
        </div>
        {landingsList.length === 0 ? (
          <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-6">暂无 Landing Page,先生成一个吧</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-gray-500 dark:text-gray-400 border-b border-gray-100 dark:border-gray-700">
                <tr>
                  <th className="py-2 px-3 text-left">Landing ID</th>
                  <th className="py-2 px-3 text-left">商品 ID</th>
                  <th className="py-2 px-3 text-right">版本</th>
                  <th className="py-2 px-3 text-right">卖点数</th>
                  <th className="py-2 px-3 text-right">打标数</th>
                  <th className="py-2 px-3 text-right">FAQ 数</th>
                  <th className="py-2 px-3 text-right">生成时间</th>
                </tr>
              </thead>
              <tbody>
                {landingsList.map((l) => (
                  <tr
                    key={l.landing_id}
                    className="border-b border-gray-100 dark:border-gray-700/50 hover:bg-gray-50 dark:hover:bg-gray-700/30 cursor-pointer"
                    onClick={() => {
                      setSelectedProductId(l.product_id);
                      setLanding(l);
                    }}
                  >
                    <td className="py-2 px-3 font-mono text-xs text-indigo-600 dark:text-indigo-400">{l.landing_id}</td>
                    <td className="py-2 px-3 text-gray-700 dark:text-gray-200">{l.product_id}</td>
                    <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">v{l.version}</td>
                    <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{l.primary_selling_points?.length || 0}</td>
                    <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{l.natural_language_tags?.length || 0}</td>
                    <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{l.faqs?.length || 0}</td>
                    <td className="py-2 px-3 text-right text-gray-500 dark:text-gray-400 text-xs">
                      {new Date(l.generated_at * 1000).toLocaleString('zh-CN')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </motion.div>
    </div>
  );
}
