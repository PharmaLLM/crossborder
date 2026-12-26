"""
因果推断 API
支持双重差分法、倾向得分匹配、增量性测试等高级因果推断方法
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from services.causal_inference import causal_inference_engine

router = APIRouter()


class DIDInput(BaseModel):
    """双重差分法输入"""
    treatment_group: str = Field(..., description="处理组标识")
    control_group: str = Field(..., description="对照组标识")
    treatment_start: str = Field(..., description="处理开始时间")
    pre_period_start: str = Field(..., description="处理前期间开始时间")
    post_period_end: str = Field(..., description="处理后期间结束时间")
    metric: Optional[str] = Field(default="conversion_value", description="评估指标")


class PSMInput(BaseModel):
    """倾向得分匹配输入"""
    treatment_campaign: str = Field(..., description="处理组活动")
    control_campaign: str = Field(..., description="对照组活动")
    matching_features: Optional[List[str]] = Field(
        default=None, 
        description="匹配特征列表"
    )
    outcome_metric: Optional[str] = Field(default="conversion_value", description="结果指标")


class IncrementalityInput(BaseModel):
    """增量性测试输入"""
    campaign_id: str = Field(..., description="活动ID")
    test_period_start: str = Field(..., description="测试期开始")
    test_period_end: str = Field(..., description="测试期结束")
    baseline_period_start: str = Field(..., description="基线期开始")
    baseline_period_end: str = Field(..., description="基线期结束")


@router.post("/api/attribution/causal/did", tags=["attribution", "causal"], summary="双重差分法分析")
async def difference_in_differences(data: DIDInput):
    """
    双重差分法 (DID) - 评估处理效应
    
    通过比较处理组和对照组在处理前后的变化，
    评估广告活动或策略变更的真实因果效应。
    """
    try:
        result = causal_inference_engine.difference_in_differences(
            treatment_group=data.treatment_group,
            control_group=data.control_group,
            treatment_start=data.treatment_start,
            pre_period_start=data.pre_period_start,
            post_period_end=data.post_period_end,
            metric=data.metric
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DID 分析失败: {str(e)}")


@router.post("/api/attribution/causal/psm", tags=["attribution", "causal"], summary="倾向得分匹配")
async def propensity_score_matching(data: PSMInput):
    """
    倾向得分匹配 (PSM) - 控制选择偏差
    
    通过匹配处理组和对照组中相似的用户，
    估计广告活动的平均处理效应 (ATE)。
    """
    try:
        result = causal_inference_engine.propensity_score_matching(
            treatment_campaign=data.treatment_campaign,
            control_campaign=data.control_campaign,
            matching_features=data.matching_features,
            outcome_metric=data.outcome_metric
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PSM 分析失败: {str(e)}")


@router.post("/api/attribution/causal/incrementality", tags=["attribution", "causal"], summary="增量性测试")
async def incrementality_test(data: IncrementalityInput):
    """
    增量性测试 - 评估广告活动的真实增量效果
    
    通过比较测试期和基线期的表现，
    评估广告活动带来的真实增量价值。
    """
    try:
        result = causal_inference_engine.incrementality_test(
            campaign_id=data.campaign_id,
            test_period_start=data.test_period_start,
            test_period_end=data.test_period_end,
            baseline_period_start=data.baseline_period_start,
            baseline_period_end=data.baseline_period_end
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"增量性测试失败: {str(e)}")


@router.get("/api/attribution/causal/methods", tags=["attribution", "causal"], summary="获取支持的因果推断方法")
async def get_causal_methods():
    """获取支持的因果推断方法列表"""
    return {
        "methods": [
            {
                "id": "did",
                "name": "双重差分法 (DID)",
                "description": "比较处理组和对照组在处理前后的变化，评估因果效应",
                "endpoint": "/api/attribution/causal/did",
                "method": "POST"
            },
            {
                "id": "psm",
                "name": "倾向得分匹配 (PSM)",
                "description": "通过匹配相似用户，控制选择偏差",
                "endpoint": "/api/attribution/causal/psm",
                "method": "POST"
            },
            {
                "id": "incrementality",
                "name": "增量性测试",
                "description": "评估广告活动的真实增量价值",
                "endpoint": "/api/attribution/causal/incrementality",
                "method": "POST"
            }
        ],
        "count": 3
    }
