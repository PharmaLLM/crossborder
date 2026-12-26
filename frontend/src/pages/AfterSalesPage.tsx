import { useState } from 'react';
import { motion } from 'framer-motion';
import { RotateCcw, AlertTriangle, FileText, ArrowUpCircle, Send } from 'lucide-react';
import { useAppStore } from '../store';
import { afterSalesAPI, ordersAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type { ClassifyIssueData, RefundPlanData, ReturnLabelData, CompensationData } from '../types';

export default function AfterSalesPage() {
  const { addToast } = useAppStore();
  const [orderId, setOrderId] = useState('');
  const [issueDescription, setIssueDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [currency, setCurrency] = useState('');
  const [error, setError] = useState('');
  const [classifyData, setClassifyData] = useState<ClassifyIssueData | null>(null);
  const [refundData, setRefundData] = useState<RefundPlanData | null>(null);
  const [returnLabelData, setReturnLabelData] = useState<ReturnLabelData | null>(null);
  const [compensationData, setCompensationData] = useState<CompensationData | null>(null);

  const parse = (value: unknown): Record<string, unknown> => {
    let data = typeof value === 'string' ? JSON.parse(value) : value;
    if (data && typeof data === 'object' && 'result' in data) data = data.result;
    data = typeof data === 'string' ? JSON.parse(data) : data;
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('结果格式无效');
    if (data.error) throw new Error(String(data.error));
    return data as Record<string, unknown>;
  };
  const handleClassify = async () => {
    if (!orderId.trim() || !issueDescription.trim() || loading) return;
    setLoading(true);
    setError('');
    setClassifyData(null); setRefundData(null); setReturnLabelData(null); setCompensationData(null);
    try {
      const response = await ordersAPI.get(orderId.trim());
      if (!response.success || !response.data) throw new Error('订单不存在，请先导入或同步订单');
      const order = response.data;
      setCurrency(order.currency || '币种未知');
      const classify = parse(await afterSalesAPI.classifyIssue(orderId.trim(), issueDescription));
      setClassifyData({ ...classify, category: String(classify.issue_type || 'unknown') });
      const results = await Promise.allSettled([
        afterSalesAPI.generateRefundPlan(orderId.trim(), String(classify.issue_type || 'refund'), issueDescription),
        afterSalesAPI.generateReturnLabel(orderId.trim(), issueDescription, order.platform || ''),
        afterSalesAPI.suggestCompensation('normal', String(classify.severity || 'P2'), Number(order.total_amount)),
      ]);
      const setters = [setRefundData, setReturnLabelData, setCompensationData];
      const failures: string[] = [];
      results.forEach((result, index) => {
        try {
          if (result.status === 'rejected') throw new Error('请求失败');
          const data = parse(result.value);
          if (index === 2) {
            const options = data.compensation_options as { type?: string; value?: number }[] | undefined;
            setters[index]({ ...data, type: String(data.recommended_type || ''), value: options?.[0]?.value });
          } else setters[index](data);
        } catch (err) { failures.push(err instanceof Error ? err.message : '分析失败'); }
      });
      if (failures.length) setError(`部分结果未生成：${failures.join('；')}`);
      else addToast({ type: 'action', title: '售后建议已生成', message: '仅供审核，尚未退款、发送面单或补偿' });
    } catch (err) { setError(err instanceof Error ? err.message : '售后分析失败'); }
    finally { setLoading(false); }
  };

  const handleEscalate = () => {
    if (!orderId.trim()) return;
    afterSalesAPI.escalateIssue(orderId, issueDescription || '需要升级处理', 'high').then((data) => {
      let parsed: Record<string, unknown> = {};
      try { parsed = typeof data === 'string' ? (JSON.parse(data) as Record<string, unknown>) : (data as Record<string, unknown>); } catch { parsed = (data as Record<string, unknown>) || {}; }
      addToast({ type: 'action', title: '问题已升级', message: (parsed.message as string) || '问题已提交升级处理' });
    }).catch(() => {});
  };

  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
      <p className="text-sm text-warning-300">此页面生成处理建议和退货申请草稿，不执行退款或签发物流面单。</p>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="本次问题分析" value={classifyData ? 1 : 0} icon={RotateCcw} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="退款建议" value={refundData ? 1 : 0} icon={FileText} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="退货申请草稿" value={returnLabelData ? 1 : 0} icon={RotateCcw} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="问题升级" value={0} icon={ArrowUpCircle} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <RotateCcw size={16} className="text-info-400" />
            售后服务
          </h3>
        </div>
        <div className="p-4 space-y-3">
          <input type="text" value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="订单ID" className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
          <textarea value={issueDescription} onChange={(e) => setIssueDescription(e.target.value)} placeholder="问题描述" rows={3} className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 resize-none" />
          <div className="flex gap-2">
            <button onClick={handleClassify} disabled={loading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
              <Send size={14} /> {loading ? '分析中...' : '提交分析'}
            </button>
            <button onClick={handleEscalate} className="flex items-center gap-1 px-4 py-2 bg-warning-500/15 text-warning-400 text-sm font-medium rounded-lg hover:bg-warning-500/20 transition-colors">
              <ArrowUpCircle size={14} /> 升级处理
            </button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <AlertTriangle size={16} className="text-warning-400" />
                问题分类
              </h3>
            </div>
            {!classifyData ? (
              <EmptyState title="暂无分类" description="提交问题描述后自动分类" />
            ) : (
              <div className="p-4 space-y-3">
                <div className="flex justify-between text-sm"><span className="text-neutral-400">问题类型</span><StatusBadge status={classifyData.category || classifyData.type || 'normal'} /></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">严重程度</span><span className="text-neutral-200">{classifyData.severity || classifyData.priority || '-'}</span></div>
                {classifyData.description && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{classifyData.description}</p>}
              </div>
            )}
          </div>

          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <FileText size={16} className="text-success-500" />
                退款方案
              </h3>
            </div>
            {!refundData ? (
              <EmptyState title="暂无退款方案" description="提交问题后生成退款方案" />
            ) : (
              <div className="p-4 space-y-3">
                <div className="flex justify-between text-sm"><span className="text-neutral-400">退款金额</span><span className="text-brand-400 font-semibold">{currency} {refundData.amount ?? refundData.refund_amount ?? '-'}</span></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">退款方式</span><span className="text-neutral-200">{refundData.method || refundData.refund_method || '-'}</span></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">处理时效</span><span className="text-neutral-200">{refundData.processing_time || refundData.eta || '-'}</span></div>
                {refundData.note && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{refundData.note}</p>}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <RotateCcw size={16} className="text-brand-400" />
                退货标签
              </h3>
            </div>
            {!returnLabelData ? (
              <EmptyState title="暂无退货标签" description="提交问题后生成退货标签" />
            ) : (
              <div className="p-4 space-y-3">
                <p className="text-xs text-warning-400">尚未签发面单；请在平台核对退货仓并获取真实物流单号。</p>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">退货地址</span><span className="text-neutral-200">{returnLabelData.return_address || returnLabelData.address || '-'}</span></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">物流商</span><span className="text-neutral-200">{returnLabelData.carrier || returnLabelData.shipping_carrier || '-'}</span></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">追踪号</span><span className="text-neutral-200">{returnLabelData.tracking_number || returnLabelData.tracking || '-'}</span></div>
                {returnLabelData.label_url && (
                  <a href={returnLabelData.label_url} target="_blank" rel="noreferrer" className="inline-block mt-2 text-xs text-brand-400 hover:text-brand-300">下载退货标签 →</a>
                )}
              </div>
            )}
          </div>

          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <ArrowUpCircle size={16} className="text-warning-400" />
                补偿建议
              </h3>
            </div>
            {!compensationData ? (
              <EmptyState title="暂无补偿建议" description="提交问题后生成补偿方案" />
            ) : (
              <div className="p-4 space-y-3">
                <div className="flex justify-between text-sm"><span className="text-neutral-400">补偿类型</span><span className="text-neutral-200">{compensationData.type || compensationData.compensation_type || '-'}</span></div>
                <div className="flex justify-between text-sm"><span className="text-neutral-400">补偿价值</span><span className="text-brand-400 font-semibold">{currency} {compensationData.value ?? compensationData.amount ?? '-'}</span></div>
                {compensationData.reason && <p className="text-xs text-neutral-400 mt-3 pt-3 border-t border-neutral-800">{compensationData.reason}</p>}
              </div>
            )}
          </div>
        </div>
      </div>
    </motion.div>
  );
}
