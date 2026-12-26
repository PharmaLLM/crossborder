"""
归因分析 API
支持多渠道归因分析、触点路径追踪、转化事件管理
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from services.attribution import attribution_service

router = APIRouter()


class TouchpointInput(BaseModel):
    """触点记录输入"""
    user_id: str = Field(..., description="用户ID")
    touchpoint_type: str = Field(..., description="触点类型：ad_click, comment_view, content_view, search, direct")
    channel: str = Field(..., description="渠道：amazon_ads, tiktok, facebook, organic, email")
    campaign_id: Optional[str] = Field(default=None, description="活动ID")
    cost: float = Field(default=0, description="成本")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="扩展字段")


class ConversionInput(BaseModel):
    """转化事件输入"""
    user_id: str = Field(..., description="用户ID")
    conversion_type: str = Field(..., description="转化类型：purchase, add_to_cart, signup")
    value: float = Field(default=0, description="转化价值")
    product_id: Optional[str] = Field(default=None, description="产品ID")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="扩展字段")


class AttributionCalculateInput(BaseModel):
    """归因计算输入"""
    user_id: str = Field(..., description="用户ID")
    conversion_id: str = Field(..., description="转化事件ID")
    model: str = Field(..., description="归因模型：first_touch, last_touch, linear, time_decay, position_based")


@router.post("/api/attribution/touchpoints", tags=["attribution"], summary="记录用户触点")
async def record_touchpoint(data: TouchpointInput):
    """记录用户触点事件，用于后续归因分析"""
    try:
        touchpoint_id = attribution_service.record_touchpoint(
            user_id=data.user_id,
            touchpoint_type=data.touchpoint_type,
            channel=data.channel,
            campaign_id=data.campaign_id,
            cost=data.cost,
            metadata=data.metadata
        )
        return {"touchpoint_id": touchpoint_id, "status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"记录触点失败: {str(e)}")


@router.post("/api/attribution/conversions", tags=["attribution"], summary="记录转化事件")
async def record_conversion(data: ConversionInput):
    """记录转化事件，用于归因分析"""
    try:
        conversion_id = attribution_service.record_conversion(
            user_id=data.user_id,
            conversion_type=data.conversion_type,
            value=data.value,
            product_id=data.product_id,
            metadata=data.metadata
        )
        return {"conversion_id": conversion_id, "status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"记录转化事件失败: {str(e)}")


@router.get("/api/attribution/users/{user_id}/touchpoints", tags=["attribution"], summary="获取用户触点路径")
async def get_user_touchpoints(
    user_id: str,
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """获取用户的触点路径，用于归因分析"""
    try:
        touchpoints = attribution_service.get_user_touchpoints(user_id, start_date, end_date)
        return {
            "user_id": user_id,
            "touchpoint_count": len(touchpoints),
            "touchpoints": touchpoints
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取触点路径失败: {str(e)}")


@router.get("/api/attribution/users/{user_id}/conversions", tags=["attribution"], summary="获取用户转化事件")
async def get_user_conversions(
    user_id: str,
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """获取用户的转化事件"""
    try:
        conversions = attribution_service.get_user_conversions(user_id, start_date, end_date)
        return {
            "user_id": user_id,
            "conversion_count": len(conversions),
            "conversions": conversions
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取转化事件失败: {str(e)}")


@router.post("/api/attribution/calculate", tags=["attribution"], summary="计算单个转化归因")
async def calculate_attribution(data: AttributionCalculateInput):
    """计算单个转化的归因结果，支持多种归因模型"""
    valid_models = ["first_touch", "last_touch", "linear", "time_decay", "position_based", "shapley", "markov"]
    if data.model not in valid_models:
        raise HTTPException(
            status_code=400,
            detail=f"无效的归因模型: {data.model}。支持的模型: {', '.join(valid_models)}"
        )

    try:
        result = attribution_service.calculate_attribution(
            user_id=data.user_id,
            conversion_id=data.conversion_id,
            model=data.model
        )
        if "error" in result:
            raise HTTPException(status_code=404, detail=result["error"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"计算归因失败: {str(e)}")


@router.get("/api/attribution/overall", tags=["attribution"], summary="获取整体归因分析")
async def get_overall_attribution(
    model: str = Query(default="position_based", description="归因模型"),
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """获取整体归因分析结果"""
    valid_models = ["first_touch", "last_touch", "linear", "time_decay", "position_based", "shapley", "markov"]
    if model not in valid_models:
        raise HTTPException(
            status_code=400,
            detail=f"无效的归因模型: {model}。支持的模型: {', '.join(valid_models)}"
        )

    try:
        result = attribution_service.get_overall_attribution(model, start_date, end_date)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取归因分析失败: {str(e)}")


@router.get("/api/attribution/compare", tags=["attribution"], summary="对比不同归因模型")
async def compare_attribution_models(
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """对比不同归因模型的结果"""
    try:
        result = attribution_service.compare_models(start_date, end_date)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"对比归因模型失败: {str(e)}")


@router.get("/api/attribution/paths", tags=["attribution"], summary="获取触点路径")
async def get_touchpoint_paths(
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)"),
    limit: int = Query(default=100, description="返回路径数量限制")
):
    """获取用户触点路径，用于可视化分析"""
    try:
        paths = attribution_service.get_touchpoint_paths(start_date, end_date, limit)
        return {
            "path_count": len(paths),
            "paths": paths
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取触点路径失败: {str(e)}")


@router.get("/api/attribution/channels/performance", tags=["attribution"], summary="获取渠道表现")
async def get_channel_performance(
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """获取各渠道的表现分析，包括ROI等指标"""
    try:
        performance = attribution_service.get_channel_performance(start_date, end_date)
        return {
            "channel_count": len(performance),
            "performance": performance
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取渠道表现失败: {str(e)}")


@router.post("/api/attribution/save", tags=["attribution"], summary="保存归因结果")
async def save_attribution_results(
    model: str = Query(..., description="归因模型"),
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO格式)")
):
    """保存归因分析结果到数据库"""
    valid_models = ["first_touch", "last_touch", "linear", "time_decay", "position_based"]
    if model not in valid_models:
        raise HTTPException(
            status_code=400,
            detail=f"无效的归因模型: {model}。支持的模型: {', '.join(valid_models)}"
        )

    try:
        attribution_data = attribution_service.get_overall_attribution(model, start_date, end_date)
        result_id = attribution_service.save_attribution_results(model, attribution_data)
        return {
            "result_id": result_id,
            "status": "ok",
            "model": model
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存归因结果失败: {str(e)}")


@router.get("/api/attribution/history", tags=["attribution"], summary="获取归因历史")
async def get_attribution_history(
    model: Optional[str] = Query(default=None, description="归因模型筛选"),
    limit: int = Query(default=50, description="返回记录数量限制")
):
    """获取历史归因分析结果"""
    try:
        history = attribution_service.get_attribution_history(model, limit)
        return {
            "record_count": len(history),
            "history": history
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取归因历史失败: {str(e)}")
