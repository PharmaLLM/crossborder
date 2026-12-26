import { useState } from 'react';
import { motion } from 'framer-motion';
import { ShieldCheck, AlertTriangle, FileText, DollarSign } from 'lucide-react';
import { useAppStore } from '../store';
import { complianceCheckerAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type { ComplianceData, ComplianceItem } from '../types';

export default function ComplianceCheckerPage() {
  const { addToast } = useAppStore();
  const [productName, setProductName] = useState('');
  const [targetMarket, setTargetMarket] = useState('');
  const [category, setCategory] = useState('');
  const [activeTab, setActiveTab] = useState<'product' | 'listing' | 'tax'>('product');
  const [loading, setLoading] = useState(false);
  const [productData, setProductData] = useState<ComplianceData | null>(null);
  const [listingData, setListingData] = useState<ComplianceData | null>(null);
  const [taxData, setTaxData] = useState<ComplianceData | null>(null);

  const handleCheck = () => {
    if (!productName.trim()) return;
    setLoading(true);
    const apiCall = activeTab === 'product'
      ? complianceCheckerAPI.checkProduct(productName, targetMarket, category)
      : activeTab === 'listing'
      ? complianceCheckerAPI.checkListing(productName, targetMarket)
      : complianceCheckerAPI.checkTax(productName, targetMarket, 0);

    apiCall.then((data) => {
      let parsed: ComplianceData | ComplianceItem[] = (data as ComplianceData) || (Array.isArray(data) ? (data as ComplianceItem[]) : []);
      try { if (typeof data === 'string') parsed = JSON.parse(data) as ComplianceData; } catch {}
      if (activeTab === 'product') setProductData(parsed as ComplianceData);
      else if (activeTab === 'listing') setListingData(parsed as ComplianceData);
      else setTaxData(parsed as ComplianceData);
      setLoading(false);
      addToast({ type: 'action', title: '合规检查完成', message: `${productName} 检查结果已更新` });
    }).catch(() => { setLoading(false); });
  };

  const parseItems = (data: ComplianceData | ComplianceItem[] | null): ComplianceItem[] => {
    if (!data) return [];
    if (Array.isArray(data)) return data;
    if (data.items) return data.items;
    if (data.checks) return data.checks;
    if (data.requirements) return data.requirements;
    return [data as unknown as ComplianceItem];
  };

  const tabs = [
    { key: 'product' as const, label: '产品合规', icon: ShieldCheck },
    { key: 'listing' as const, label: 'Listing合规', icon: FileText },
    { key: 'tax' as const, label: '税务合规', icon: DollarSign },
  ];

  const currentData = activeTab === 'product' ? productData : activeTab === 'listing' ? listingData : taxData;

  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="合规检查" value={productData ? parseItems(productData).length : 0} icon={ShieldCheck} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="法规认证" value={productData?.certifications_required || 0} icon={FileText} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="Listing合规" value={listingData ? parseItems(listingData).length : 0} icon={AlertTriangle} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="税务合规" value={taxData ? parseItems(taxData).length : 0} icon={DollarSign} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <ShieldCheck size={16} className="text-info-400" />
            合规检查
          </h3>
        </div>
        <div className="p-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input type="text" value={productName} onChange={(e) => setProductName(e.target.value)} placeholder="产品名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
          <select value={targetMarket} onChange={(e) => setTargetMarket(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">选择目标市场</option>
            <option value="us">美国</option>
            <option value="eu">欧洲</option>
            <option value="sea">东南亚</option>
            <option value="jp">日本</option>
          </select>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
            <option value="">选择品类</option>
            <option value="electronics">电子产品</option>
            <option value="clothing">服装</option>
            <option value="food">食品</option>
            <option value="toys">玩具</option>
          </select>
        </div>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
          <div className="flex gap-2">
            {tabs.map((tab) => (
              <button key={tab.key} onClick={() => setActiveTab(tab.key)} className={`flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${activeTab === tab.key ? 'bg-brand-500/15 text-brand-400' : 'text-neutral-400 hover:text-neutral-200'}`}>
                <tab.icon size={14} /> {tab.label}
              </button>
            ))}
          </div>
          <button onClick={handleCheck} disabled={loading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
            {loading ? '检查中...' : '开始检查'}
          </button>
        </div>

        {!currentData ? (
          <EmptyState title="暂无检查结果" description="输入产品信息后开始合规检查" />
        ) : (
          <div className="divide-y divide-neutral-800">
            {parseItems(currentData).map((item: ComplianceItem, i: number) => (
              <div key={i} className="p-4 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                <div>
                  <p className="text-sm font-medium text-neutral-100">{item.name || item.requirement || item.rule || `检查项 ${i + 1}`}</p>
                  {item.description && <p className="text-xs text-neutral-400 mt-1">{item.description}</p>}
                </div>
                <StatusBadge status={item.status || item.compliance_level || item.level || 'normal'} />
              </div>
            ))}
            {currentData.summary && (
              <div className="p-4">
                <p className="text-xs text-neutral-400">{currentData.summary}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </motion.div>
  );
}
