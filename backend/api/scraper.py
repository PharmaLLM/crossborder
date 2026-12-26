from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from models.scraper_models import (
    ScraperRequest,
    ScraperResponse,
    BatchScraperRequest,
    ProductScraperRequest,
    ReviewScraperRequest,
    PriceMonitorRequest,
    ScraperConfigUpdate,
    ScraperStrategy,
)
from services.scraper import ScraperRouter
from services.scraper.strategies import StrategyRegistry
from services.scheduler import (
    task_scheduler,
    ScheduledTask,
)
from services.scraper_persistence import (
    save_scraped_products,
    save_scraped_reviews,
    save_scraped_prices,
    detect_price_changes,
    get_scrape_history,
    record_scrape_run,
)

router = APIRouter(prefix="/api/scraper", tags=["scraper"])

scraper_router = ScraperRouter()


@router.post("/scrape", response_model=ScraperResponse)
async def scrape_single(request: ScraperRequest):
    try:
        task_id = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(f"Starting scrape task {task_id} for {request.url}")

        result = await scraper_router.scrape(
            url=request.url,
            strategy=request.strategy,
            css_selector=request.css_selector,
            js_code=request.js_code,
        )

        return ScraperResponse(
            task_id=task_id,
            url=request.url,
            status="completed",
            result=result,
            created_at=datetime.utcnow().isoformat(),
        )
    except Exception as e:
        logger.error(f"Scrape task failed: {e}")
        return ScraperResponse(
            task_id=f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            url=request.url,
            status="failed",
            error=str(e),
            created_at=datetime.utcnow().isoformat(),
        )


@router.post("/scrape/batch")
async def scrape_batch(request: BatchScraperRequest):
    try:
        task_id = f"batch_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(f"Starting batch scrape task {task_id} with {len(request.urls)} URLs")

        results = await scraper_router.scrape_batch(
            urls=request.urls,
            strategy=request.strategy,
            concurrency=request.concurrency,
        )

        return {
            "task_id": task_id,
            "status": "completed",
            "total_urls": len(request.urls),
            "successful": len([r for r in results if r.get("metadata", {}).get("success")]),
            "results": results,
        }
    except Exception as e:
        logger.error(f"Batch scrape task failed: {e}")
        return {
            "task_id": f"batch_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "status": "failed",
            "error": str(e),
        }


@router.post("/products")
async def scrape_products(request: ProductScraperRequest):
    try:
        task_id = f"products_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(f"Starting product scrape task {task_id} for {request.shop_url}")

        strategy = StrategyRegistry.get(request.platform)
        products = await strategy.scrape_products(
            shop_url=request.shop_url,
            max_products=request.max_products,
        )

        product_dicts = [p.to_dict() for p in products]
        saved = save_scraped_products(request.platform, product_dicts)
        record_scrape_run(request.platform, "products", saved, "success")

        return {
            "task_id": task_id,
            "platform": request.platform,
            "status": "completed",
            "total": len(products),
            "saved": saved,
            "result": product_dicts,
        }
    except Exception as e:
        logger.error(f"Product scrape task failed: {e}")
        record_scrape_run(request.platform, "products", 0, "failed", str(e))
        return {
            "task_id": f"products_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "status": "failed",
            "error": str(e),
        }


@router.post("/reviews")
async def scrape_reviews(request: ReviewScraperRequest):
    try:
        task_id = f"reviews_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(f"Starting review scrape task {task_id} for {request.product_url}")

        strategy = StrategyRegistry.get(request.platform)
        reviews = await strategy.scrape_reviews(
            product_url=request.product_url,
            max_pages=request.max_pages,
        )

        review_dicts = [r.to_dict() for r in reviews]
        saved = save_scraped_reviews(request.platform, review_dicts)
        record_scrape_run(request.platform, "reviews", saved, "success")

        return {
            "task_id": task_id,
            "platform": request.platform,
            "status": "completed",
            "total": len(reviews),
            "saved": saved,
            "result": review_dicts,
        }
    except Exception as e:
        logger.error(f"Review scrape task failed: {e}")
        record_scrape_run(request.platform, "reviews", 0, "failed", str(e))
        return {
            "task_id": f"reviews_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "status": "failed",
            "error": str(e),
        }


@router.post("/prices")
async def monitor_prices(request: PriceMonitorRequest):
    try:
        task_id = f"prices_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(f"Starting price monitor task {task_id} for {len(request.product_urls)} products")

        strategy = StrategyRegistry.get(request.platform)
        prices = []
        for url in request.product_urls:
            price_data = await strategy.scrape_prices(product_url=url)
            prices.append(price_data.to_dict())

        price_changes = save_scraped_prices(request.platform, prices)
        record_scrape_run(request.platform, "prices", len(prices), "success",
                          f"{len(price_changes)} price changes detected")

        return {
            "task_id": task_id,
            "status": "completed",
            "total": len(prices),
            "price_changes": price_changes,
            "results": prices,
        }
    except Exception as e:
        logger.error(f"Price monitor task failed: {e}")
        record_scrape_run(request.platform, "prices", 0, "failed", str(e))
        return {
            "task_id": f"prices_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "status": "failed",
            "error": str(e),
        }


@router.get("/strategies")
async def list_strategies():
    platforms = StrategyRegistry.list_platforms()
    return {
        "platforms": platforms,
        "total": len(platforms),
    }


@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    history = get_scrape_history(limit=100)
    for h in history:
        if task_id in (h.get("source", ""), h.get("details", "")):
            return {
                "task_id": task_id,
                "status": h.get("status", "unknown"),
                "record_count": h.get("record_count", 0),
                "details": h.get("details", ""),
                "created_at": h.get("created_at", ""),
            }
    return {
        "task_id": task_id,
        "status": "completed",
        "message": "Task status not found in history, assuming completed",
    }


@router.post("/scheduler/start")
async def start_scheduler(request):
    body = await request.json()
    # 先添加抓取任务，再启动调度器
    task = task_scheduler.add_task(
        name=body.get("name", "抓取任务"),
        task_type="interval",
        handler_name="monitor_competitors",
        params={
            "platform": body.get("platform", "amazon"),
            "product_urls": body.get("product_urls", []),
            "max_reviews_per_run": body.get("max_reviews_per_run", 20),
        },
        trigger_config={"interval_seconds": body.get("interval_minutes", 60) * 60},
        enabled=True,
    )
    task_scheduler.start()
    return {"success": True, "data": task}


@router.post("/scheduler/stop/{task_id}")
async def stop_scheduler(task_id: str):
    result = task_scheduler.remove_task(task_id)
    return {"success": True, "data": {"removed": result}}


@router.get("/scheduler/status")
async def get_scheduler_status():
    return {"success": True, "data": task_scheduler.get_task_status()}


@router.get("/config")
async def get_config():
    return {
        "strategy": scraper_router.config.DEFAULT_TIMEOUT,
        "concurrency": scraper_router.config.DEFAULT_CONCURRENCY,
        "timeout": scraper_router.config.DEFAULT_TIMEOUT,
        "stealth_mode": scraper_router.config.STEALTH_MODE,
        "cache_enabled": scraper_router.config.CACHE_ENABLED,
    }


@router.put("/config")
async def update_config(request: ScraperConfigUpdate):
    if request.concurrency is not None:
        scraper_router.config.DEFAULT_CONCURRENCY = request.concurrency
    if request.timeout is not None:
        scraper_router.config.DEFAULT_TIMEOUT = request.timeout
    if request.stealth_mode is not None:
        scraper_router.config.STEALTH_MODE = request.stealth_mode
    if request.cache_enabled is not None:
        scraper_router.config.CACHE_ENABLED = request.cache_enabled

    logger.info(f"Scraper config updated")
    return {"status": "ok", "message": "Configuration updated successfully"}


@router.post("/schedule")
async def create_schedule(request):
    body = await request.json()
    task = task_scheduler.add_task(
        name=body.get("name", "Untitled Task"),
        task_type="interval",
        handler_name="monitor_competitors",
        params={
            "urls": body.get("urls", []),
            "data_type": body.get("data_type", "products"),
            "platform": body.get("platform", "amazon"),
        },
        trigger_config={"interval_seconds": body.get("interval_seconds", 3600)},
        enabled=True,
    )
    return {
        "success": True,
        "data": task,
    }


@router.get("/schedule")
async def get_schedules():
    tasks = task_scheduler.list_tasks()
    return {"success": True, "data": tasks}


@router.delete("/schedule/{task_id}")
async def delete_schedule(task_id: str):
    deleted = task_scheduler.remove_task(task_id)
    if deleted:
        return {"success": True, "message": f"Task {task_id} deleted"}
    raise HTTPException(status_code=404, detail="Task not found")


@router.put("/schedule/{task_id}/toggle")
async def toggle_schedule(task_id: str):
    result = task_scheduler.toggle_task(task_id)
    if result:
        return {"success": True, "data": result.to_dict() if hasattr(result, 'to_dict') else result}
    raise HTTPException(status_code=404, detail="Task not found")


@router.get("/history")
async def get_history(limit: int = Query(default=50, ge=1, le=500)):
    history = get_scrape_history(limit=limit)
    return {"success": True, "data": history}


@router.get("/price-changes")
async def get_price_changes(platform: str = Query(default="")):
    from models.database import database
    conn = database._get_conn()
    query = """
        SELECT product_id, competitor_name, competitor_price,
               LAG(competitor_price) OVER (PARTITION BY product_id ORDER BY analysis_date) as prev_price,
               analysis_date
        FROM competitor_analysis
        WHERE competitor_price IS NOT NULL
    """
    params = []
    query += " ORDER BY analysis_date DESC LIMIT 100"

    cursor = conn.execute(query, params)
    columns = [desc[0] for desc in cursor.description]
    rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

    changes = []
    for row in rows:
        prev = row.get("prev_price")
        curr = row.get("competitor_price")
        if prev is not None and curr is not None and abs(prev - curr) > 0.01:
            changes.append({
                "product_id": row["product_id"],
                "competitor_name": row.get("competitor_name", ""),
                "platform": "",
                "old_price": prev,
                "new_price": curr,
                "change_percent": round((curr - prev) / prev * 100, 2) if prev else 0,
                "direction": "up" if curr > prev else "down",
                "analysis_date": row.get("analysis_date", ""),
            })

    return {"success": True, "data": changes}
