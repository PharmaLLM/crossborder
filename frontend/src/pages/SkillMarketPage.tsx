import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  Store, Search, Loader2, Star, GitFork, Tag, TrendingUp,
  CheckCircle2, Sparkles, RefreshCw, Package,
} from 'lucide-react';
import { skillMarketAPI } from '../services/api';
import { useAppStore } from '../store';
import type { SkillMarketEntry, SkillMarketStats } from '../types';

const SOURCE_LABELS: Record<string, string> = {
  builtin: '内置',
  market: '市场',
  cloned: '克隆',
};

const SOURCE_COLORS: Record<string, string> = {
  builtin: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300',
  market: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300',
  cloned: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300',
};

const CATEGORIES = ['', 'content', 'ads', 'supply_chain', 'analytics', 'customer', 'other'];
const SOURCES = ['', 'builtin', 'market', 'cloned'];

export default function SkillMarketPage() {
  const [skills, setSkills] = useState<SkillMarketEntry[]>([]);
  const [stats, setStats] = useState<SkillMarketStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [selectedSkill, setSelectedSkill] = useState<SkillMarketEntry | null>(null);
  const [cloneName, setCloneName] = useState('');
  const [cloning, setCloning] = useState(false);
  const addToast = useAppStore((s) => s.addToast);

  const loadSkills = useCallback(async () => {
    setLoading(true);
    try {
      const res = await skillMarketAPI.list(categoryFilter, '', '', sourceFilter, 100, 0);
      if (res?.success && res.data) {
        setSkills(res.data);
      }
    } catch (err) {
      console.error('Load skills failed:', err);
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, sourceFilter]);

  const loadStats = useCallback(async () => {
    try {
      const res = await skillMarketAPI.stats();
      if (res?.success && res.data) {
        setStats(res.data);
      }
    } catch (err) {
      console.error('Load stats failed:', err);
    }
  }, []);

  useEffect(() => {
    loadSkills();
    loadStats();
  }, [loadSkills, loadStats]);

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      loadSkills();
      return;
    }
    setSearching(true);
    try {
      const res = await skillMarketAPI.search(searchQuery.trim(), 30);
      if (res?.success && res.data) {
        setSkills(res.data);
      }
    } catch (err) {
      console.error('Search failed:', err);
      addToast({ type: 'alert', title: '搜索失败', message: '请稍后重试' });
    } finally {
      setSearching(false);
    }
  };

  const handleClone = async () => {
    if (!selectedSkill || !cloneName.trim()) {
      addToast({ type: 'alert', title: '信息缺失', message: '请输入新名称' });
      return;
    }
    setCloning(true);
    try {
      const res = await skillMarketAPI.clone(selectedSkill.skill_id, cloneName.trim());
      if (res?.success) {
        addToast({ type: 'action', title: '克隆成功', message: `新 Skill: ${cloneName}` });
        setCloneName('');
        loadSkills();
        loadStats();
      } else {
        addToast({ type: 'alert', title: '克隆失败', message: res?.error || '未知错误' });
      }
    } catch (err) {
      console.error('Clone failed:', err);
      addToast({ type: 'alert', title: '克隆失败', message: '请稍后重试' });
    } finally {
      setCloning(false);
    }
  };

  const handleRate = async (skillId: string, rating: number) => {
    try {
      const res = await skillMarketAPI.rate(skillId, rating);
      if (res?.success) {
        addToast({ type: 'action', title: '评分成功', message: `${rating} 星已记录` });
        loadSkills();
      }
    } catch (err) {
      console.error('Rate failed:', err);
    }
  };

  return (
    <div className="min-h-full bg-neutral-950 p-4 md:p-6 text-neutral-100 [&_.bg-white]:!bg-neutral-900 [&_.bg-gray-50]:!bg-neutral-950 [&_.bg-gray-800]:!bg-neutral-900 [&_.bg-gray-900]:!bg-neutral-950 [&_.text-gray-900]:!text-neutral-100 [&_.text-gray-800]:!text-neutral-200 [&_.text-gray-700]:!text-neutral-300 [&_.text-gray-600]:!text-neutral-400 [&_.text-gray-500]:!text-neutral-500 [&_.border-gray-100]:!border-neutral-800 [&_.border-gray-200]:!border-neutral-800 [&_.border-gray-300]:!border-neutral-700 [&_.border-gray-700]:!border-neutral-800">
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="max-w-7xl mx-auto"
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Store className="w-8 h-8 text-indigo-600 dark:text-indigo-400" />
            <div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Skill Market</h1>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                专家工作中沉淀的可复用技能 · v2.1.0
              </p>
            </div>
          </div>
          <button
            onClick={() => { loadSkills(); loadStats(); }}
            className="flex items-center gap-2 px-3 py-2 text-sm bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300"
          >
            <RefreshCw className="w-4 h-4" /> 刷新
          </button>
        </div>

        {/* Stats cards */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            <StatCard label="Skill 总数" value={stats.total} icon={<Package className="w-5 h-5" />} color="indigo" />
            <StatCard
              label="市场 Skill"
              value={stats.by_source.find((s) => s.source === 'market')?.cnt || 0}
              icon={<Sparkles className="w-5 h-5" />}
              color="emerald"
            />
            <StatCard
              label="克隆 Skill"
              value={stats.by_source.find((s) => s.source === 'cloned')?.cnt || 0}
              icon={<GitFork className="w-5 h-5" />}
              color="purple"
            />
            <StatCard
              label="分类数"
              value={stats.by_category.filter((c) => c.category).length}
              icon={<Tag className="w-5 h-5" />}
              color="amber"
            />
          </div>
        )}

        {/* Search + Filters */}
        <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700 mb-6">
          <div className="flex flex-wrap gap-3">
            <div className="flex-1 min-w-[240px] relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                placeholder="搜索 Skill 名称 / 描述 / 标签..."
                className="w-full pl-10 pr-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 text-gray-900 dark:text-white"
              />
            </div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c || '全部分类'}</option>
              ))}
            </select>
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
            >
              {SOURCES.map((s) => (
                <option key={s} value={s}>{s ? SOURCE_LABELS[s] : '全部来源'}</option>
              ))}
            </select>
            <button
              onClick={handleSearch}
              disabled={searching}
              className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
            >
              {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : '搜索'}
            </button>
          </div>
        </div>

        {/* Skill grid */}
        {loading ? (
          <div className="flex justify-center py-20">
            <Loader2 className="w-8 h-8 text-indigo-500 animate-spin" />
          </div>
        ) : skills.length === 0 ? (
          <div className="text-center py-20 text-gray-500 dark:text-gray-400">
            <Package className="w-12 h-12 mx-auto mb-3 opacity-40" />
            <p>暂无 Skill,可在对话中给 AI 点赞以自动沉淀</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {skills.map((skill) => (
              <SkillCard
                key={skill.skill_id}
                skill={skill}
                onSelect={() => setSelectedSkill(skill)}
              />
            ))}
          </div>
        )}

        {/* Detail drawer */}
        {selectedSkill && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="fixed inset-0 bg-black/40 z-50 flex justify-end"
            onClick={() => setSelectedSkill(null)}
          >
            <motion.div
              initial={{ x: 400 }}
              animate={{ x: 0 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-2xl bg-white dark:bg-gray-800 h-full overflow-y-auto p-6 shadow-2xl"
            >
              <div className="flex items-start justify-between mb-4">
                <div>
                  <h2 className="text-xl font-bold text-gray-900 dark:text-white">{selectedSkill.name}</h2>
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
                    v{selectedSkill.version} · by {selectedSkill.creator}
                  </p>
                </div>
                <button
                  onClick={() => setSelectedSkill(null)}
                  className="text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
                >
                  ✕
                </button>
              </div>

              <div className="flex flex-wrap gap-2 mb-4">
                <span className={`px-2 py-1 text-xs rounded ${SOURCE_COLORS[selectedSkill.source]}`}>
                  {SOURCE_LABELS[selectedSkill.source]}
                </span>
                {selectedSkill.category && (
                  <span className="px-2 py-1 text-xs rounded bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300">
                    {selectedSkill.category}
                  </span>
                )}
                {selectedSkill.tags?.map((tag) => (
                  <span key={tag} className="px-2 py-1 text-xs rounded bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300">
                    #{tag}
                  </span>
                ))}
              </div>

              <p className="text-sm text-gray-700 dark:text-gray-300 mb-4">{selectedSkill.description}</p>

              {/* Stats */}
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="bg-gray-50 dark:bg-gray-900 rounded p-3 text-center">
                  <TrendingUp className="w-4 h-4 mx-auto text-indigo-500 mb-1" />
                  <div className="text-lg font-bold text-gray-900 dark:text-white">{selectedSkill.usage_count}</div>
                  <div className="text-xs text-gray-500">使用次数</div>
                </div>
                <div className="bg-gray-50 dark:bg-gray-900 rounded p-3 text-center">
                  <CheckCircle2 className="w-4 h-4 mx-auto text-emerald-500 mb-1" />
                  <div className="text-lg font-bold text-gray-900 dark:text-white">
                    {(selectedSkill.success_rate * 100).toFixed(0)}%
                  </div>
                  <div className="text-xs text-gray-500">成功率</div>
                </div>
                <div className="bg-gray-50 dark:bg-gray-900 rounded p-3 text-center">
                  <Star className="w-4 h-4 mx-auto text-amber-500 mb-1" />
                  <div className="text-lg font-bold text-gray-900 dark:text-white">
                    {selectedSkill.avg_rating.toFixed(1)}
                  </div>
                  <div className="text-xs text-gray-500">平均评分</div>
                </div>
              </div>

              {/* Rate buttons */}
              <div className="flex items-center gap-1 mb-6">
                <span className="text-sm text-gray-600 dark:text-gray-400 mr-2">我的评分:</span>
                {[1, 2, 3, 4, 5].map((r) => (
                  <button
                    key={r}
                    onClick={() => handleRate(selectedSkill.skill_id, r)}
                    className="text-amber-500 hover:scale-110 transition"
                  >
                    <Star className="w-5 h-5" />
                  </button>
                ))}
              </div>

              {/* YAML */}
              <div className="mb-4">
                <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">YAML Frontmatter</h3>
                <pre className="bg-gray-900 text-gray-100 text-xs p-3 rounded-lg overflow-x-auto max-h-48">
{selectedSkill.skill_yaml}
                </pre>
              </div>

              {/* Body preview */}
              <div className="mb-4">
                <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">Skill Body</h3>
                <pre className="bg-gray-50 dark:bg-gray-900 text-gray-800 dark:text-gray-200 text-xs p-3 rounded-lg overflow-x-auto max-h-64 whitespace-pre-wrap">
{selectedSkill.skill_body}
                </pre>
              </div>

              {/* Clone */}
              {selectedSkill.source !== 'cloned' && (
                <div className="border-t border-gray-200 dark:border-gray-700 pt-4">
                  <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">克隆此 Skill</h3>
                  <div className="flex gap-2">
                    <input
                      value={cloneName}
                      onChange={(e) => setCloneName(e.target.value)}
                      placeholder="新 Skill 名称"
                      className="flex-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                    />
                    <button
                      onClick={handleClone}
                      disabled={cloning || !cloneName.trim()}
                      className="flex items-center gap-2 px-4 py-2 text-sm bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
                    >
                      {cloning ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitFork className="w-4 h-4" />}
                      克隆
                    </button>
                  </div>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </motion.div>
    </div>
  );
}

// ============================================================
// 子组件
// ============================================================

function StatCard({ label, value, icon, color }: {
  label: string;
  value: number;
  icon: React.ReactNode;
  color: 'indigo' | 'emerald' | 'purple' | 'amber';
}) {
  const colorMap = {
    indigo: 'text-indigo-600 dark:text-indigo-400 bg-indigo-50 dark:bg-indigo-900/20',
    emerald: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-900/20',
    purple: 'text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-900/20',
    amber: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/20',
  };
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700">
      <div className={`inline-flex p-2 rounded-lg mb-2 ${colorMap[color]}`}>{icon}</div>
      <div className="text-2xl font-bold text-gray-900 dark:text-white">{value}</div>
      <div className="text-xs text-gray-500 dark:text-gray-400">{label}</div>
    </div>
  );
}

function SkillCard({ skill, onSelect }: {
  skill: SkillMarketEntry;
  onSelect: () => void;
}) {
  return (
    <motion.div
      whileHover={{ y: -2 }}
      onClick={onSelect}
      className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700 cursor-pointer hover:shadow-md transition"
    >
      <div className="flex items-start justify-between mb-2">
        <h3 className="font-semibold text-gray-900 dark:text-white line-clamp-1">{skill.name}</h3>
        <span className={`px-2 py-0.5 text-xs rounded ${SOURCE_COLORS[skill.source]}`}>
          {SOURCE_LABELS[skill.source]}
        </span>
      </div>
      <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2 mb-3">{skill.description}</p>

      <div className="flex items-center gap-3 text-xs text-gray-500 dark:text-gray-400 mb-2">
        <span className="flex items-center gap-1">
          <TrendingUp className="w-3 h-3" /> {skill.usage_count}
        </span>
        <span className="flex items-center gap-1">
          <CheckCircle2 className="w-3 h-3 text-emerald-500" />
          {(skill.success_rate * 100).toFixed(0)}%
        </span>
        <span className="flex items-center gap-1">
          <Star className="w-3 h-3 text-amber-500" />
          {skill.avg_rating.toFixed(1)}
        </span>
      </div>

      {skill.tags && skill.tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {skill.tags.slice(0, 3).map((tag) => (
            <span key={tag} className="px-1.5 py-0.5 text-xs rounded bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300">
              #{tag}
            </span>
          ))}
        </div>
      )}
    </motion.div>
  );
}
