from fastapi import APIRouter
from services.ad_optimization import ad_optimization_db

router = APIRouter()

@router.get("/api/ad-optimization/campaigns")
async def get_ad_campaigns(status: str = "all", limit: int = 50):
    return ad_optimization_db.get_campaigns(status, limit)

@router.post("/api/ad-optimization/campaigns")
async def create_ad_campaign(name: str, platform: str = "", budget: float = 0, start_date: str = ""):
    campaign_id = ad_optimization_db.add_campaign(name, platform, budget, start_date)
    return {"campaign_id": campaign_id}

@router.get("/api/ad-optimization/campaigns/{campaign_id}/metrics")
async def get_ad_metrics(campaign_id: str, limit: int = 30):
    return ad_optimization_db.get_metrics(campaign_id, limit)

@router.get("/api/ad-optimization/campaigns/{campaign_id}/chart")
async def get_campaign_chart(campaign_id: str):
    with ad_optimization_db._mgr.get_connection() as conn:
        cursor = conn.execute(
            "SELECT date, impressions, clicks, spend, revenue, acos, roas, ctr "
            "FROM ad_metrics WHERE campaign_id = ? ORDER BY date DESC LIMIT 14",
            (campaign_id,),
        )
        rows = cursor.fetchall()
    return [
        {"name": row[0][-5:], "展示": row[1], "点击": row[2], "花费": row[3], "销售额": row[4], "ACOS": row[5], "ROAS": row[6], "CTR": row[7]}
        for row in rows[::-1]
    ]

@router.post("/api/ad-optimization/negative-keywords")
async def add_negative_keyword(campaign_id: str, keyword: str):
    ad_optimization_db.add_negative_keyword(campaign_id, keyword)
    return {"status": "ok"}

@router.get("/api/ad-optimization/stats")
async def get_ad_optimization_stats():
    return ad_optimization_db.get_stats()
