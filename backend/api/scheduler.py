from fastapi import APIRouter
from pydantic import BaseModel
from services.scheduler import task_scheduler

router = APIRouter()

class SchedulerStartInput(BaseModel):
    platform: str
    product_urls: list[str]
    interval_minutes: int = 60
    max_reviews_per_run: int = 20

@router.post("/api/scheduler/start")
async def start_scheduler(input: SchedulerStartInput):
    task = task_scheduler.add_task(
        name=f"{input.platform} 抓取任务",
        task_type="interval",
        handler_name="monitor_competitors",
        params={
            "platform": input.platform,
            "product_urls": input.product_urls,
            "max_reviews_per_run": input.max_reviews_per_run,
        },
        trigger_config={"interval_seconds": input.interval_minutes * 60},
        enabled=True,
    )
    task_scheduler.start()
    return {"success": True, "data": task}

@router.post("/api/scheduler/stop/{task_id}")
async def stop_scheduler(task_id: str):
    result = task_scheduler.remove_task(task_id)
    return {"success": True, "data": {"removed": result}}

@router.get("/api/scheduler/status")
async def get_scheduler_status():
    status = task_scheduler.get_status()
    return {"success": True, "data": status}
