from fastapi import APIRouter
from services.context_bus import context_bus
from services.triggers import trigger_scheduler

router = APIRouter()

@router.get("/api/events/history")
async def get_event_history(event_type: str | None = None, limit: int = 50):
    return context_bus.get_history(event_type, limit)

@router.get("/api/triggers/status")
async def get_trigger_status():
    return trigger_scheduler.get_status()
