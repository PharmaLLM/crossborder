"""Business metric definitions and transparent, scope-aware summaries."""
from fastapi import APIRouter
from models.database import DatabaseManager

router = APIRouter(prefix="/api/business-metrics", tags=["business metrics"])

DEFINITIONS = [
    {"id": "sales", "name": "销售额", "formula": "未取消订单的 total_amount，按原币种分组", "unit": "货币", "source": "orders", "limits": "不含汇率换算、退款和利润"},
    {"id": "ad_spend", "name": "广告花费", "formula": "时间范围内 SUM(ad_metrics.spend)", "unit": "货币", "source": "ad_metrics", "limits": "需与收入使用同一归因范围"},
    {"id": "acos", "name": "ACOS", "formula": "SUM(spend) / SUM(revenue)", "unit": "%", "source": "ad_metrics", "limits": "收入为零时不可计算"},
    {"id": "roas", "name": "ROAS", "formula": "SUM(revenue) / SUM(spend)", "unit": "倍", "source": "ad_metrics", "limits": "花费为零时不可计算"},
    {"id": "reply_rate", "name": "评论回复率", "formula": "已回复评论 / 全部评论", "unit": "%", "source": "comments", "limits": "仅反映已同步评论"},
    {"id": "inventory_coverage", "name": "库存覆盖天数", "formula": "可售库存 / 日均销量", "unit": "天", "source": "inventory + sales_forecast", "limits": "预测缺失时不可计算"},
    {"id": "contribution_profit", "name": "贡献利润", "formula": "销售额 - 已知货品成本 - 广告费 - 已知履约/售后成本", "unit": "货币", "source": "orders/products/ad_metrics", "limits": "成本字段不完整时不展示为完整利润"},
]

@router.get("/definitions")
async def definitions():
    return {"data": DEFINITIONS}

@router.get("/summary")
async def summary(days: int = 30):
    days = min(max(days, 1), 365)
    mgr = DatabaseManager(); conn = mgr._get_conn()
    revenue_rows = conn.execute("SELECT UPPER(COALESCE(NULLIF(currency,''), 'UNKNOWN')), SUM(total_amount) FROM orders WHERE LOWER(status) NOT IN ('cancelled','canceled') AND COALESCE(order_date, created_at) >= date('now', ?) GROUP BY 1", (f"-{days} day",)).fetchall()
    revenue = {row[0]: round(row[1] or 0, 2) for row in revenue_rows}
    spend, ad_revenue = conn.execute("SELECT SUM(spend), SUM(revenue) FROM ad_metrics WHERE date >= date('now', ?)", (f"-{days} day",)).fetchone()
    spend, ad_revenue = spend or 0, ad_revenue or 0
    # 评论表由评论服务按需初始化；报告页不能因该可选数据源尚未创建而失败。
    try:
        total_comments, replied = conn.execute("SELECT COUNT(*), SUM(CASE WHEN replied THEN 1 ELSE 0 END) FROM comments").fetchone()
        reply_rate = round((replied or 0) / total_comments * 100, 2) if total_comments else None
        comment_note = None
    except Exception as exc:
        if "no such table" not in str(exc).lower():
            raise
        reply_rate = None
        comment_note = "评论数据源尚未初始化，暂无回复率。"
    return {"data": {
        "window": f"last_{days}_days", "revenue_by_currency": revenue,
        "ad_spend": round(spend, 2), "ad_revenue": round(ad_revenue, 2),
        "acos": round(spend / ad_revenue * 100, 2) if ad_revenue else None,
        "roas": round(ad_revenue / spend, 2) if spend else None,
        "reply_rate": reply_rate,
        "reply_rate_note": comment_note,
        "contribution_profit": None,
        "contribution_profit_note": "缺少完整的平台费、履约费和售后成本，暂不计算完整贡献利润。",
        "methodology": "原币分别汇总；广告指标为同一时间窗口聚合计算；不做汇率换算。",
    }}
