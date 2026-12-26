from fastapi import APIRouter

router = APIRouter()

@router.get("/api/health")
async def health_check():
    from models.config import get_settings
    from websocket import manager
    settings = get_settings()
    return {"status": "ok", "service": settings.app_name, "version": settings.app_version, "ws_clients": manager.connection_count}
