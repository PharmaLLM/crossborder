from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.scheduler import task_scheduler, SCHEDULED_TASK_TEMPLATES, TaskType

router = APIRouter()


# ── Pydantic models ──────────────────────────────────────────


class TaskCreateRequest(BaseModel):
    name: str
    task_type: TaskType
    handler_name: str
    params: Optional[dict] = None
    trigger_config: Optional[dict] = None
    enabled: bool = True


class TaskResponse(BaseModel):
    task_id: str
    name: str
    task_type: str
    handler_name: str
    params: dict
    trigger_config: dict
    enabled: bool
    status: str
    last_run: Optional[str] = None
    last_result: Optional[dict] = None
    next_run: Optional[str] = None
    run_count: int
    error_count: int
    created_at: str


class SchedulerStatusResponse(BaseModel):
    running: bool
    total_tasks: int
    enabled_tasks: int
    has_apscheduler: bool


# ── Endpoints ────────────────────────────────────────────────


@router.get(
    "/api/scheduler/tasks",
    tags=["Scheduler"],
    summary="List all scheduled tasks",
)
async def list_tasks():
    return {"success": True, "data": task_scheduler.list_tasks()}


@router.post(
    "/api/scheduler/tasks",
    tags=["Scheduler"],
    summary="Create a new scheduled task",
)
async def create_task(req: TaskCreateRequest):
    task = task_scheduler.add_task(
        name=req.name,
        task_type=req.task_type,
        handler_name=req.handler_name,
        params=req.params,
        trigger_config=req.trigger_config,
        enabled=req.enabled,
    )
    return {"success": True, "data": task.to_dict()}


@router.delete(
    "/api/scheduler/tasks/{task_id}",
    tags=["Scheduler"],
    summary="Delete a scheduled task",
)
async def delete_task(task_id: str):
    removed = task_scheduler.remove_task(task_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return {"success": True, "data": {"task_id": task_id}}


@router.patch(
    "/api/scheduler/tasks/{task_id}/toggle",
    tags=["Scheduler"],
    summary="Toggle task enabled/disabled",
)
async def toggle_task(task_id: str):
    task = task_scheduler.toggle_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return {"success": True, "data": task.to_dict()}


@router.get(
    "/api/scheduler/tasks/{task_id}",
    tags=["Scheduler"],
    summary="Get task details",
)
async def get_task(task_id: str):
    data = task_scheduler.get_task(task_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return {"success": True, "data": data}


@router.get(
    "/api/scheduler/status",
    tags=["Scheduler"],
    summary="Get scheduler status",
)
async def get_scheduler_status():
    return {"success": True, "data": task_scheduler.get_status()}


@router.post(
    "/api/scheduler/start",
    tags=["Scheduler"],
    summary="Start the scheduler",
)
async def start_scheduler():
    task_scheduler.start()
    return {"success": True, "data": task_scheduler.get_status()}


@router.post(
    "/api/scheduler/stop",
    tags=["Scheduler"],
    summary="Stop the scheduler",
)
async def stop_scheduler():
    task_scheduler.stop()
    return {"success": True, "data": task_scheduler.get_status()}


@router.get(
    "/api/scheduler/templates",
    tags=["Scheduler"],
    summary="Get predefined task templates",
)
async def get_templates():
    templates = []
    for key, tpl in SCHEDULED_TASK_TEMPLATES.items():
        templates.append({
            "id": key,
            "name": tpl["name"],
            "task_type": tpl["task_type"].value if isinstance(tpl["task_type"], TaskType) else tpl["task_type"],
            "handler_name": tpl["handler_name"],
            "trigger_config": tpl["trigger_config"],
            "params": tpl.get("params", {}),
        })
    return {"success": True, "data": templates}


class QuickStartRequest(BaseModel):
    platform: str = "amazon"
    product_urls: list[str] = []
    interval_minutes: int = 60
    max_reviews_per_run: int = 20
    name: str = ""


@router.post(
    "/api/scheduler/quick-start",
    tags=["Scheduler"],
    summary="一键创建抓取任务并启动调度器",
    description="兼容旧版 DataAcquisitionPage 的快捷接口：创建一个 interval 类型的抓取任务并自动启动调度器。",
)
async def quick_start(req: QuickStartRequest):
    task = task_scheduler.add_task(
        name=req.name or f"{req.platform} 抓取任务",
        task_type=TaskType.INTERVAL,
        handler_name="monitor_competitors",
        params={
            "platform": req.platform,
            "product_urls": req.product_urls,
            "max_reviews_per_run": req.max_reviews_per_run,
        },
        trigger_config={"interval_seconds": req.interval_minutes * 60},
        enabled=True,
    )
    task_scheduler.start()
    return {"success": True, "data": task.to_dict()}
