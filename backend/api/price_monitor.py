from fastapi import APIRouter, Query
from services.price_monitor import PriceMonitorService

router = APIRouter()
pm = PriceMonitorService()


@router.get("/api/price-monitor/trend/{product_id}")
async def price_trend(product_id: str, platform: str = "", days: int = Query(default=30)):
    return {"success": True, "data": pm.get_price_trend(product_id, platform, days)}


@router.get("/api/price-monitor/anomalies")
async def price_anomalies(threshold: float = Query(default=10.0)):
    return {"success": True, "data": pm.detect_anomalies(threshold)}


@router.get("/api/price-monitor/comparison")
async def price_comparison(platform: str = ""):
    return {"success": True, "data": pm.get_price_comparison(platform)}


@router.get("/api/price-monitor/alerts")
async def price_alerts():
    return {"success": True, "data": pm.get_alerts()}


@router.post("/api/price-monitor/record")
async def record_price(body: dict):
    result = pm.record_price(
        product_id=body["product_id"],
        platform=body.get("platform", ""),
        price=body["price"],
        competitor_price=body.get("competitor_price"),
        source=body.get("source", "manual"),
    )
    return {"success": True, "data": result}
