# 订单状态流转规则

## 订单状态机

### 状态定义

| 状态 | 英文 | 说明 |
|------|------|------|
| 待付款 | pending | 订单已创建，等待买家付款 |
| 已付款 | paid | 买家已完成付款，等待卖家发货 |
| 已发货 | shipped | 卖家已发货，物流在途 |
| 已签收 | delivered | 买家已签收，等待确认收货 |
| 已完成 | completed | 买家确认收货或自动确认，交易完成 |
| 已退货 | returned | 买家发起退货并完成退货流程 |
| 已取消 | cancelled | 订单被取消（付款前） |
| 已退款 | refunded | 退款已完成 |

### 状态流转图

```
pending ──→ paid ──→ shipped ──→ delivered ──→ completed
  │           │          │            │
  ↓           ↓          ↓            ↓
cancelled  cancelled  returned    returned
                        ↓            ↓
                      refunded    refunded
```

### 状态转换条件

| 从 | 到 | 触发条件 |
|----|------|---------|
| pending | paid | 买家完成付款/支付平台确认 |
| pending | cancelled | 买家取消/超时未付款 |
| paid | shipped | 卖家上传物流单号/确认发货 |
| paid | cancelled | 卖家缺货取消/买卖双方协商取消 |
| shipped | delivered | 物流显示已签收 |
| shipped | returned | 买家拒收/物流异常退回 |
| delivered | completed | 买家确认收货/自动确认期到期 |
| delivered | returned | 买家在退货期内发起退货 |
| returned | refunded | 退货商品验收通过，退款处理完成 |

## 自动升级规则

### 超时升级

| 状态 | 超时阈值 | 升级动作 | 优先级 |
|------|---------|---------|--------|
| pending | 30 分钟 | 提醒买家付款 | P2 |
| pending | 24 小时 | 标记为可能取消 | P2 |
| pending | 48 小时 | 自动取消订单 | P1 |
| paid | 24 小时 | 提醒卖家发货 | P1 |
| paid | 48 小时 | 标记为超时未发货 | P0 |
| paid | 72 小时 | 自动升级至主管 | P0 |
| shipped | 7 天（国内）/ 21 天（跨境） | 标记为物流异常 | P1 |
| shipped | 14 天（国内）/ 35 天（跨境） | 自动升级至主管 | P0 |
| delivered | 7 天 | 提醒买家确认收货 | P2 |
| delivered | 15 天 | 自动确认收货 | P2 |

### 异常升级

| 异常类型 | 首次检测 | 升级动作 | 二次升级 |
|---------|---------|---------|---------|
| 物流停滞（>3 天无更新） | 自动标记 | 联系物流方 | 48 小时后升级主管 |
| 签收异常（买家称未收到） | 创建工单 | 核实物流信息 | 24 小时后升级主管 |
| 退款申请 | 审核退款原因 | 判断责任方 | 争议订单升级主管 |
| 差评关联订单 | 标记关联 | 联系买家沟通 | 48 小时未解决升级 |

## 各平台 SLA 定义

### Amazon

| 指标 | 标准 | 处罚 |
|------|------|------|
| 迟发率 | < 4% | 账户警告/限制 |
| 订单缺陷率（ODR） | < 1% | 账户暂停 |
| 取消率 | < 2.5% | 账户警告 |
| 有效追踪率 | > 95% | 限制自发货权限 |
| 发货时效 | 24-48 小时（FBA 即时） | 影响卖家绩效 |

### Shopee

| 指标 | 标准 | 处罚 |
|------|------|------|
| 发货时效 | 2-3 天（DTS） | 订单取消/扣分 |
| 准时发货率 | > 85% | 扣分 |
| 订单完成率 | > 90% | 影响店铺评分 |
| 退款率 | < 5% | 扣分/限制 |

### TikTok Shop

| 指标 | 标准 | 处罚 |
|------|------|------|
| 发货时效 | 3 天 | 订单取消/罚款 |
| 履约率 | > 95% | 限制/暂停 |
| 退款率 | < 5% | 警告/限制 |
| 差评率 | < 2% | 影响流量分配 |

## 状态映射规则

不同平台的状态名称可能不同，统一映射如下：

| 平台状态 | 统一状态 |
|---------|---------|
| Amazon: Pending | pending |
| Amazon: Unshipped | paid |
| Amazon: Shipped | shipped |
| Amazon: Delivered | delivered |
| Amazon: Completed | completed |
| Shopee: Ready to Ship | paid |
| Shopee: Shipped | shipped |
| Shopee: Completed | completed |
| Shopee: Cancelled | cancelled |
| TikTok: Awaiting Shipment | paid |
| TikTok: Shipped | shipped |
| TikTok: Delivered | delivered |
| TikTok: Completed | completed |
