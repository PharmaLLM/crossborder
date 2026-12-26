from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from services.ab_testing import ab_test_manager

router = APIRouter()


class CreateExperimentInput(BaseModel):
    name: str = Field(..., description="实验名称")
    test_type: str = Field(..., description="测试类型: listing_title, ad_copy, hook, product_image, pricing")
    description: Optional[str] = Field(default='', description="实验描述")
    traffic_split: Optional[Dict[str, int]] = Field(default=None, description="流量分配，如 {'control': 50, 'treatment': 50}")


class AddVariantInput(BaseModel):
    variant_name: str = Field(..., description="变体名称")
    content: str = Field(..., description="变体内容")
    variant_type: Optional[str] = Field(default='treatment', description="变体类型: control, treatment")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")


class RecordEventInput(BaseModel):
    variant_name: str = Field(..., description="变体名称")
    event_type: str = Field(..., description="事件类型: impression, click, conversion, revenue")
    event_data: Optional[Dict[str, Any]] = Field(default=None, description="事件数据")


@router.post("/api/ab-tests", tags=["ab-testing"], summary="创建A/B测试实验")
async def create_experiment(data: CreateExperimentInput):
    try:
        experiment_id = ab_test_manager.create_experiment(
            name=data.name,
            test_type=data.test_type,
            description=data.description,
            traffic_split=data.traffic_split
        )
        return {"experiment_id": experiment_id, "status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建实验失败: {str(e)}")


@router.post("/api/ab-tests/{exp_id}/variants", tags=["ab-testing"], summary="添加实验变体")
async def add_variant(exp_id: int, data: AddVariantInput):
    try:
        variant_id = ab_test_manager.add_variant(
            experiment_id=exp_id,
            variant_name=data.variant_name,
            content=data.content,
            variant_type=data.variant_type,
            metadata=data.metadata
        )
        return {"variant_id": variant_id, "status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"添加变体失败: {str(e)}")


@router.post("/api/ab-tests/{exp_id}/start", tags=["ab-testing"], summary="启动实验")
async def start_experiment(exp_id: int):
    try:
        result = ab_test_manager.start_experiment(exp_id)
        return {"experiment_id": exp_id, "status": "running", "success": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动实验失败: {str(e)}")


@router.post("/api/ab-tests/{exp_id}/pause", tags=["ab-testing"], summary="暂停实验")
async def pause_experiment(exp_id: int):
    try:
        result = ab_test_manager.pause_experiment(exp_id)
        return {"experiment_id": exp_id, "status": "paused", "success": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"暂停实验失败: {str(e)}")


@router.post("/api/ab-tests/{exp_id}/stop", tags=["ab-testing"], summary="停止实验")
async def stop_experiment(exp_id: int):
    try:
        result = ab_test_manager.stop_experiment(exp_id)
        return {"experiment_id": exp_id, "status": "stopped", "success": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止实验失败: {str(e)}")


@router.post("/api/ab-tests/{exp_id}/events", tags=["ab-testing"], summary="记录实验事件")
async def record_event(exp_id: int, data: RecordEventInput):
    try:
        ab_test_manager.record_event(
            experiment_id=exp_id,
            variant_name=data.variant_name,
            event_type=data.event_type,
            event_data=data.event_data
        )
        return {"experiment_id": exp_id, "event_type": data.event_type, "status": "ok"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"记录事件失败: {str(e)}")


@router.get("/api/ab-tests/{exp_id}/results", tags=["ab-testing"], summary="获取实验结果")
async def get_results(exp_id: int):
    try:
        results = ab_test_manager.get_results(exp_id)
        return results
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取结果失败: {str(e)}")


@router.get("/api/ab-tests/{exp_id}/assign", tags=["ab-testing"], summary="分配变体")
async def assign_variant(
    exp_id: int,
    user_id: str = Query(..., description="用户ID，用于确定性分配")
):
    try:
        variant_name = ab_test_manager.assign_variant(exp_id, user_id)
        return {"experiment_id": exp_id, "user_id": user_id, "variant": variant_name}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"分配变体失败: {str(e)}")


@router.get("/api/ab-tests", tags=["ab-testing"], summary="列出实验")
async def list_experiments(
    status: Optional[str] = Query(default=None, description="按状态筛选: draft, running, paused, completed, stopped"),
    test_type: Optional[str] = Query(default=None, description="按测试类型筛选: listing_title, ad_copy, hook, product_image, pricing")
):
    try:
        experiments = ab_test_manager.list_experiments(status=status, test_type=test_type)
        return {"experiments": experiments, "count": len(experiments)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"列出实验失败: {str(e)}")


@router.get("/api/ab-tests/recommendations", tags=["ab-testing"], summary="获取胜出推荐")
async def get_recommendations():
    try:
        recommendations = ab_test_manager.get_recommendations()
        return {"recommendations": recommendations, "count": len(recommendations)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取推荐失败: {str(e)}")
