import { motion } from 'framer-motion';
import { Sparkles, MessageCircle, Video, TrendingUp, Zap, Package } from 'lucide-react';

const agentConfig: Record<string, { icon: typeof Sparkles; color: string; features: string[] }> = {
  cs: {
    icon: MessageCircle,
    color: 'text-brand-400',
    features: ['7x24 多语言客服', '意图识别与自动回复', '订单/物流查询', '情感分析与安抚'],
  },
  content: {
    icon: Video,
    color: 'text-health-400',
    features: ['TikTok  trending 监控', '多语言脚本生成', 'AI 视频/图片生成', '自动发布与排期'],
  },
  selection: {
    icon: TrendingUp,
    color: 'text-purple-400',
    features: ['全网趋势监控', '差评痛点挖掘', '爆款预测', '利润测算'],
  },
  ads: {
    icon: Zap,
    color: 'text-warning-400',
    features: ['ACOS/ROAS 实时监控', '自动调价与否定词', '素材 A/B 测试', '日报生成'],
  },
  inventory: {
    icon: Package,
    color: 'text-danger-500',
    features: ['安全库存计算', '断货风险预警', '销量预测', '智能补货'],
  },
};

export default function AgentPlaceholderPage({ agentId }: { agentId: string }) {
  const config = agentConfig[agentId];
  if (!config) return null;
  const Icon = config.icon;

  return (
    <div className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="bg-gradient-to-r from-brand-500/5 via-brand-500/5 to-brand-500/5 rounded-2xl border border-brand-500/10 p-6"
      >
        <div className="flex items-center gap-4">
          <div className={`p-3 rounded-xl bg-brand-500/15 ring-1 ring-brand-500/30`}>
            <Icon size={24} className={config.color} />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-neutral-100">功能开发中</h2>
            <p className="text-sm text-neutral-400 mt-1">该 Agent 模块正在构建中，敬请期待</p>
          </div>
        </div>
      </motion.div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {config.features.map((feature, index) => (
          <motion.div
            key={feature}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.1 }}
            className="data-card flex items-center gap-3"
          >
            <div className="w-2 h-2 rounded-full bg-brand-500 animate-pulse" />
            <span className="text-sm text-neutral-200">{feature}</span>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
