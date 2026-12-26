from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.operations_tasks import operations_task_store

router = APIRouter(prefix="/api/operations/tasks", tags=["operations"])


class TaskUpdate(BaseModel):
    status: str | None = None
    assignee: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=4000)
    due_at: str | None = Field(default=None, max_length=80)
    resolution: str | None = Field(default=None, max_length=4000)


@router.get("")
async def list_tasks(status: str = "active", assignee: str = "", limit: int = 100):
    try:
        tasks = operations_task_store.list(status, assignee, limit)
        return {"data": tasks, "total": len(tasks)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.patch("/{task_id}")
async def update_task(task_id: int, payload: TaskUpdate):
    try:
        return {"data": operations_task_store.update(task_id, **payload.model_dump())}
    except ValueError as exc:
        raise HTTPException(404 if "不存在" in str(exc) else 400, str(exc)) from exc
