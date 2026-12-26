import type { UnitInput } from './assist';

export const unitLabels: Record<string, string> = {
  net_revenue: '折后不含代收税的单位收入', purchase_cost: '采购成本', packaging_cost: '包装', inbound_shipping: '头程',
  duties: '关税及不可抵扣税', platform_fee_rate: '平台佣金率 %', fulfillment_cost: '履约尾程', storage_cost: '仓储分摊',
  advertising_cost: '每成交订单广告成本', after_sales_loss: '售后增量净损失 含退款及回收价值', payment_cost: '支付与汇兑',
  target_margin: '目标贡献利润率 %', initial_quantity: '首批数量', fixed_launch_cost: '打样等固定启动成本', cash_buffer: '现金缓冲',
};
export const newUnitInput = (): UnitInput => ({ currency: 'USD', net_revenue: 0, purchase_cost: null, packaging_cost: null,
  inbound_shipping: null, duties: null, platform_fee_rate: null, fulfillment_cost: null, storage_cost: null,
  advertising_cost: null, after_sales_loss: null, payment_cost: null, target_margin: .15, initial_quantity: 1,
  fixed_launch_cost: 0, cash_buffer: 0, source: '', observed_at: '', estimated: true });
export function localDateValue(value: string) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
