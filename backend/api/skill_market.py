"""v2.1.0 Skill Market API:动态技能商店的发布、搜索、克隆、评分。

端点:
  GET  /api/skill-market/list                 列表查询(支持过滤)
  GET  /api/skill-market/search?q=...         全文搜索
  GET  /api/skill-market/{skill_id}           获取详情
  POST /api/skill-market/publish              发布新 Skill
  POST /api/skill-market/{skill_id}/clone     克隆 Skill
  POST /api/skill-market/{skill_id}/rate      评分(1-5 星)
  POST /api/skill-market/{skill_id}/usage     记录使用
  GET  /api/skill-market/stats                统计
"""
import json
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field
from loguru import logger

from services.skill_market import skill_market_service

router = APIRouter()


class PublishSkillRequest(BaseModel):
    """发布 Skill 请求体"""
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=1024)
    skill_yaml: str = Field(..., min_length=1)
    skill_body: str = Field(..., min_length=1)
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    references: dict = Field(default_factory=dict)
    source: str = "market"
    creator: str = "anonymous"


@router.get("/api/skill-market/list")
async def list_skills(
    category: str = Query("", description="按分类过滤"),
    tag: str = Query("", description="按标签过滤"),
    creator: str = Query("", description="按创建者过滤"),
    source: str = Query("", description="按来源过滤(builtin/market/cloned)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """列表查询(支持过滤)"""
    try:
        items = skill_market_service.list_skills(
            category=category, tag=tag, creator=creator, source=source,
            limit=limit, offset=offset,
        )
        return {"success": True, "data": items, "count": len(items)}
    except Exception as e:
        logger.error(f"[SkillMarket API] /list failed: {e}")
        return {"success": False, "error": str(e), "data": []}


@router.get("/api/skill-market/search")
async def search_skills(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    limit: int = Query(20, ge=1, le=100),
):
    """全文搜索(name + description + tags)"""
    try:
        items = skill_market_service.search_skills(q, limit=limit)
        return {"success": True, "data": items, "count": len(items)}
    except Exception as e:
        logger.error(f"[SkillMarket API] /search failed: {e}")
        return {"success": False, "error": str(e), "data": []}


@router.get("/api/skill-market/stats")
async def get_stats():
    """统计:总数、按 category 分布、按 source 分布、Top 10 高使用 Skill"""
    try:
        stats = skill_market_service.get_stats()
        return {"success": True, "data": stats}
    except Exception as e:
        logger.error(f"[SkillMarket API] /stats failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/skill-market/{skill_id}")
async def get_skill(skill_id: str):
    """获取详情"""
    try:
        item = skill_market_service.get_skill(skill_id)
        if not item:
            raise HTTPException(status_code=404, detail=f"Skill not found: {skill_id}")
        return {"success": True, "data": item}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[SkillMarket API] /{skill_id} failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/skill-market/publish")
async def publish_skill(req: PublishSkillRequest):
    """发布新 Skill"""
    try:
        result = skill_market_service.publish_skill(
            name=req.name,
            description=req.description,
            skill_yaml=req.skill_yaml,
            skill_body=req.skill_body,
            creator=req.creator,
            category=req.category,
            tags=req.tags,
            references=req.references,
            source=req.source,
        )
        if result.get("skill_id"):
            return {"success": True, "data": result}
        return {"success": False, "error": result.get("error", "publish failed")}
    except (ValueError, json.JSONDecodeError) as e:
        logger.warning(f"[SkillMarket API] /publish invalid input: {e}")
        return {"success": False, "error": f"invalid input: {e}"}
    except Exception as e:
        logger.error(f"[SkillMarket API] /publish failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/skill-market/{skill_id}/clone")
async def clone_skill(
    skill_id: str,
    new_name: str = Query(..., min_length=1, max_length=100),
    creator: str = Query("anonymous"),
):
    """克隆 Skill(fork)"""
    try:
        result = skill_market_service.clone_skill(skill_id, new_name, creator)
        if result.get("skill_id"):
            return {"success": True, "data": result}
        return {"success": False, "error": result.get("error", "clone failed")}
    except Exception as e:
        logger.error(f"[SkillMarket API] /{skill_id}/clone failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/skill-market/{skill_id}/rate")
async def rate_skill(
    skill_id: str,
    rating: float = Query(..., ge=1.0, le=5.0, description="评分 1-5 星"),
    user_id: str = Query("anonymous"),
):
    """评分(1-5 星)"""
    try:
        ok = skill_market_service.rate_skill(skill_id, rating, user_id)
        return {"success": ok}
    except Exception as e:
        logger.error(f"[SkillMarket API] /{skill_id}/rate failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/skill-market/{skill_id}/usage")
async def record_usage(
    skill_id: str,
    success: bool = Query(...),
    feedback_type: str = Query("", description="thumbs_up/thumbs_down/adopted/rejected"),
    duration_ms: int = Query(0, ge=0),
    error_msg: str = Query(""),
    session_id: str = Query(""),
    user_id: str = Query("anonymous"),
):
    """记录使用(供 orchestrator 内部调用)"""
    try:
        ok = skill_market_service.record_usage(
            skill_id=skill_id,
            session_id=session_id,
            user_id=user_id,
            success=success,
            feedback_type=feedback_type,
            duration_ms=duration_ms,
            error_msg=error_msg,
        )
        return {"success": ok}
    except Exception as e:
        logger.error(f"[SkillMarket API] /{skill_id}/usage failed: {e}")
        return {"success": False, "error": str(e)}
