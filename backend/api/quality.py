from fastapi import APIRouter, Query
from pydantic import BaseModel
from services.quality_eval import quality_evaluator

router = APIRouter(prefix="/api/quality", tags=["quality"])


class FeedbackRequest(BaseModel):
    evaluation_id: int
    rating: int
    feedback: str = ""


@router.post("/feedback")
async def submit_feedback(req: FeedbackRequest):
    success = quality_evaluator.record_user_feedback(
        evaluation_id=req.evaluation_id,
        rating=req.rating,
        feedback=req.feedback,
    )
    if success:
        return {"success": True, "message": "反馈已记录"}
    return {"success": False, "message": "记录失败，请检查evaluation_id是否有效且rating在1-5之间"}


@router.get("/trends")
async def get_trends(
    agent_name: str = Query(default=None),
    intent: str = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
):
    data = quality_evaluator.get_quality_trends(
        agent_name=agent_name,
        intent=intent,
        days=days,
    )
    return {"success": True, "data": data}


@router.get("/summary")
async def get_summary(days: int = Query(default=7, ge=1, le=365)):
    data = quality_evaluator.get_summary(days=days)
    return {"success": True, "data": data}


@router.get("/low-quality")
async def get_low_quality(
    threshold: float = Query(default=2.5, ge=0, le=5),
    limit: int = Query(default=20, ge=1, le=100),
):
    data = quality_evaluator.get_low_quality_responses(
        threshold=threshold,
        limit=limit,
    )
    return {"success": True, "data": data}
