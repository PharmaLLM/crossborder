from fastapi import APIRouter
from models.database import vector_store
from services.agent_service import CommentService

router = APIRouter()


@router.get("/api/dashboard/trends")
async def get_dashboard_trends(days: int = 7):
    comments = vector_store.get_comments(limit=500)
    from collections import defaultdict
    daily = defaultdict(lambda: {"评论数": 0, "正面": 0, "中性": 0, "负面": 0})
    for c in comments:
        ts = c.get("timestamp", "")
        date = ts[:10] if len(ts) >= 10 else ""
        if date:
            daily[date]["评论数"] += 1
            sentiment = c.get("sentiment", "neutral")
            if sentiment in daily[date]:
                daily[date][sentiment] += 1
    sorted_days = sorted(daily.keys())
    return [{"name": d[-5:], **daily[d]} for d in sorted_days]


@router.get("/api/dashboard/platform-distribution")
async def get_platform_distribution():
    comments = vector_store.get_comments(limit=1000)
    from collections import Counter
    counts = Counter(c.get("platform", "unknown") for c in comments)
    return [{"name": k, "value": v} for k, v in counts.most_common()]


@router.get("/api/comments/sentiment-chart")
async def get_sentiment_chart():
    comments = vector_store.get_comments(limit=500)
    from collections import defaultdict
    daily = defaultdict(lambda: {"正面": 0, "中性": 0, "负面": 0})
    for c in comments:
        ts = c.get("timestamp", "")
        date = ts[:10] if len(ts) >= 10 else ""
        if date:
            sentiment = c.get("sentiment", "neutral")
            mapping = {"positive": "正面", "neutral": "中性", "negative": "负面"}
            key = mapping.get(sentiment, "中性")
            if key in daily[date]:
                daily[date][key] += 1
    sorted_days = sorted(daily.keys())[-30:]
    return [{"name": d[-5:], **daily[d]} for d in sorted_days]


@router.get("/api/product-analysis/trends-chart")
async def get_product_trends_chart():
    from services.product_analysis import product_analysis_db
    products = product_analysis_db.get_products(limit=10)
    return [
        {"name": (p.get("name") or p.get("product_id", ""))[:15], "价格": p.get("price", 0), "利润率": p.get("profit_margin", 0), "评分": p.get("rating", 0)}
        for p in sorted(products, key=lambda x: x.get("profit_margin", 0), reverse=True)
    ]


@router.get("/api/supply-chain/forecast-chart")
async def get_forecast_chart():
    from services.supply_chain import supply_chain_db
    inventory = supply_chain_db.get_inventory()
    sorted_inv = sorted(inventory, key=lambda x: x.get("quantity", 0))[:10]
    return [
        {"name": (i.get("product_name", "") or "")[:12], "当前库存": i.get("quantity", 0), "补货点": i.get("reorder_point", 0)}
        for i in sorted_inv
    ]


@router.get("/api/dashboard/metrics")
async def get_dashboard_metrics():
    comments = CommentService.get_comments()
    total_comments = len(comments)
    replied = sum(1 for c in comments if c.get("replied", False))
    negative = sum(1 for c in comments if c.get("sentiment") == "negative")
    return {
        "pendingComments": total_comments - replied,
        "autoReplyRate": round((replied / total_comments * 100) if total_comments > 0 else 0, 1),
        "activeSessions": 24,
        "todaySales": 2456.80,
        "adSpend": 342.50,
        "acos": 28.3,
        "customerSatisfaction": round(100 - (negative / total_comments * 100) if total_comments > 0 else 0, 1),
    }
