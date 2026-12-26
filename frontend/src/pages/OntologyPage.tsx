import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  Network, Search, Loader2, Database, Link2, Sparkles, RefreshCw, Box,
} from 'lucide-react';
import { ontologyAPI } from '../services/api';
import EntityGraph from '../components/EntityGraph';
import { useAppStore } from '../store';
import type { OntologySchema, GraphData, OntologyStats } from '../types';

export default function OntologyPage() {
  const [schema, setSchema] = useState<OntologySchema | null>(null);
  const [stats, setStats] = useState<OntologyStats | null>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(true);
  const [graphLoading, setGraphLoading] = useState(false);
  const [inferring, setInferring] = useState(false);
  const [entityType, setEntityType] = useState('');
  const [entityId, setEntityId] = useState('');
  const addToast = useAppStore((s) => s.addToast);

  // 初始加载 schema 和 stats
  useEffect(() => {
    const loadInitial = async () => {
      try {
        const [schemaRes, statsRes] = await Promise.all([
          ontologyAPI.getSchema().catch(() => null),
          ontologyAPI.getStats().catch(() => null),
        ]);
        if (schemaRes?.success && schemaRes.data) {
          setSchema(schemaRes.data);
          const firstType = Object.keys(schemaRes.data.object_types || {})[0];
          if (firstType) setEntityType(firstType);
        }
        if (statsRes?.success && statsRes.data) {
          setStats(statsRes.data);
        }
      } catch (err) {
        console.error('Ontology init failed:', err);
      } finally {
        setLoading(false);
      }
    };
    loadInitial();
  }, []);

  // 查询实体关系图
  const handleQuery = useCallback(async () => {
    if (!entityType.trim() || !entityId.trim()) return;
    setGraphLoading(true);
    try {
      const res = await ontologyAPI.getGraph(entityType.trim(), entityId.trim());
      if (res?.success && res.data) {
        setGraphData(res.data);
      } else {
        setGraphData(null);
        addToast({
          type: 'info',
          title: '未找到实体',
          message: `${entityType}/${entityId} 不存在或无关系数据`,
        });
      }
    } catch (err) {
      console.error('Graph query failed:', err);
      addToast({ type: 'alert', title: '查询失败', message: '请检查实体类型和 ID' });
    } finally {
      setGraphLoading(false);
    }
  }, [entityType, entityId, addToast]);

  // 推断关系
  const handleInfer = async () => {
    setInferring(true);
    try {
      const res = await ontologyAPI.inferRelations('all');
      if (res?.success) {
        addToast({
          type: 'action',
          title: '关系推断完成',
          message: res.message || '已更新实体关系',
        });
        // 刷新统计
        const statsRes = await ontologyAPI.getStats();
        if (statsRes?.success && statsRes.data) setStats(statsRes.data);
      } else {
        addToast({ type: 'alert', title: '推断失败', message: res?.error || '请稍后重试' });
      }
    } catch (err) {
      console.error('Infer failed:', err);
      addToast({ type: 'alert', title: '推断失败', message: '网络错误' });
    } finally {
      setInferring(false);
    }
  };

  const objectTypes = schema?.object_types ? Object.entries(schema.object_types) : [];
  const currentTypeDef = entityType ? schema?.object_types?.[entityType] : null;
  const entityProperties = graphData?.entity?.properties || {};

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        <div className="grid grid-cols-3 gap-4">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-20 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
        <div className="h-96 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">本体图谱</h1>
          <p className="text-sm text-neutral-400 mt-1">Palantir Ontology 风格的实体关系图浏览与推断</p>
        </div>
        <button
          onClick={handleInfer}
          disabled={inferring}
          className="flex items-center gap-2 px-3 py-2 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 transition-colors"
        >
          {inferring ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
          推断关系
        </button>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">Object Types</p>
            <Box size={14} className="text-brand-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">
            {stats?.object_type_count ?? objectTypes.length}
          </p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">Link Types</p>
            <Link2 size={14} className="text-purple-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">
            {stats?.link_type_count ?? Object.keys(schema?.link_types || {}).length}
          </p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">动态关系</p>
            <Database size={14} className="text-info-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">
            {stats?.dynamic_relation_count ?? 0}
          </p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">Action Types</p>
            <Sparkles size={14} className="text-warning-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">
            {stats?.action_type_count ?? Object.keys(schema?.action_types || {}).length}
          </p>
        </div>
      </div>

      {/* 实体查询 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-neutral-400 mb-1 block">实体类型</label>
            <select
              value={entityType}
              onChange={(e) => setEntityType(e.target.value)}
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            >
              {objectTypes.map(([key, def]) => (
                <option key={key} value={key}>
                  {def.display_name || key} ({key})
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[200px]">
            <label className="text-xs text-neutral-400 mb-1 block">实体 ID</label>
            <input
              type="text"
              value={entityId}
              onChange={(e) => setEntityId(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleQuery()}
              placeholder="例如:SKU-001 或 ORD-2024-001"
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            />
          </div>
          <button
            onClick={handleQuery}
            disabled={!entityType || !entityId.trim() || graphLoading}
            className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            {graphLoading ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
            查询关系
          </button>
        </div>
        {currentTypeDef?.description && (
          <p className="text-xs text-neutral-500 mt-2">{currentTypeDef.description}</p>
        )}
      </div>

      {/* 关系图 + 属性面板 */}
      {graphData && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="grid grid-cols-1 lg:grid-cols-3 gap-4"
        >
          {/* 左侧:实体属性 */}
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Database size={16} className="text-brand-400" />
              <h3 className="text-sm font-semibold text-neutral-200">
                {graphData.entity.type} · {graphData.entity.id}
              </h3>
            </div>
            <div className="space-y-2">
              {Object.entries(entityProperties).length > 0 ? (
                Object.entries(entityProperties).slice(0, 12).map(([key, value]) => (
                  <div key={key} className="flex justify-between gap-2 text-xs">
                    <span className="text-neutral-500 flex-shrink-0">{key}</span>
                    <span className="text-neutral-300 text-right truncate max-w-[160px]">
                      {typeof value === 'object' ? JSON.stringify(value).slice(0, 40) : String(value).slice(0, 60)}
                    </span>
                  </div>
                ))
              ) : (
                <p className="text-xs text-neutral-500 text-center py-4">无属性数据</p>
              )}
            </div>
          </div>

          {/* 右侧:关系图 */}
          <div className="lg:col-span-2 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Network size={16} className="text-purple-400" />
              <h3 className="text-sm font-semibold text-neutral-200">实体关系图</h3>
            </div>
            <EntityGraph data={graphData} height={380} />

            {/* 邻居分组列表 */}
            {graphData.neighbors && graphData.neighbors.length > 0 && (
              <div className="mt-4 space-y-2">
                <h4 className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">关联实体</h4>
                {graphData.neighbors.map((group, idx) => (
                  <div key={idx} className="p-2 bg-neutral-800/50 rounded-lg">
                    <div className="flex items-center gap-2 mb-1">
                      <Link2 size={12} className="text-neutral-500" />
                      <span className="text-xs text-neutral-300 font-medium">{group.link_name}</span>
                      <span className="text-[10px] text-neutral-600">
                        → {group.target_type} ({group.direction})
                      </span>
                      <span className="text-[10px] text-neutral-500 ml-auto">
                        {group.items?.length || 0} 项
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* 图概览 */}
            {graphData.summary && (
              <div className="mt-4 p-3 bg-neutral-800/30 rounded-lg">
                <div className="flex items-center gap-2 mb-1">
                  <RefreshCw size={12} className="text-neutral-500" />
                  <span className="text-xs text-neutral-400 font-medium">关系概览</span>
                </div>
                <p className="text-xs text-neutral-300 leading-relaxed">{graphData.summary}</p>
              </div>
            )}
          </div>
        </motion.div>
      )}

      {/* 空状态提示 */}
      {!graphData && !graphLoading && (
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-12 text-center">
          <Network size={40} className="text-neutral-700 mx-auto mb-3" />
          <p className="text-sm text-neutral-400">输入实体类型和 ID 查询关系图</p>
          <p className="text-xs text-neutral-600 mt-1">
            可用类型: {objectTypes.map(([k]) => k).join(' · ') || '无'}
          </p>
        </div>
      )}
    </div>
  );
}

