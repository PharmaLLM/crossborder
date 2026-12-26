from fastapi import APIRouter
from pydantic import BaseModel
from loguru import logger

from services.multi_agent.collaboration import supervisor
from services.multi_agent import SharedBlackboard
from services.orchestrator import agent_router

router = APIRouter(prefix="/api/collaboration", tags=["collaboration"])


class CollaborationRequest(BaseModel):
    user_input: str
    session_id: str = ""


@router.post("/execute")
async def execute_collaboration(req: CollaborationRequest):
    agents = agent_router._agent_instances

    blackboard = SharedBlackboard()

    try:
        result = await supervisor.handle_request(
            user_input=req.user_input,
            agent_registry=agents,
            blackboard=blackboard,
        )
    except Exception as e:
        logger.error(f"Collaboration execution failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "summary": "协作执行失败，请稍后重试。",
        }

    return {
        "success": True,
        "data": {
            "session_id": result.session_id,
            "summary": result.summary,
            "subtask_results": result.subtask_results,
            "duration_ms": result.duration_ms,
        },
    }


@router.get("/blackboards")
async def list_blackboards():
    return {"success": True, "data": [], "message": "Blackboards are ephemeral per-request"}