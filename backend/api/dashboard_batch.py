from fastapi import APIRouter
from pydantic import BaseModel
from loguru import logger

from services.dashboard_custom import dashboard_customizer
from services.batch_ops import batch_operations

router = APIRouter(tags=["dashboard_batch"])


class SaveLayoutRequest(BaseModel):
    user_id: str
    layout_name: str = "default"
    widgets: list
    time_range: str = "7d"


class CreateBatchRequest(BaseModel):
    user_id: str
    operation_type: str
    target_type: str
    target_ids: list
    params: dict = {}


@router.get("/api/dashboard/custom")
async def get_custom_dashboard(user_id: str = "default", time_range: str = "7d"):
    try:
        data = dashboard_customizer.get_dashboard_data(user_id, time_range)
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"Get custom dashboard failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/dashboard/layout")
async def save_layout(req: SaveLayoutRequest):
    try:
        layout_id = dashboard_customizer.save_layout(
            user_id=req.user_id,
            layout_name=req.layout_name,
            widgets=req.widgets,
            time_range=req.time_range,
        )
        return {"success": True, "data": {"layout_id": layout_id}}
    except Exception as e:
        logger.error(f"Save layout failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/dashboard/layouts")
async def list_layouts(user_id: str = "default"):
    try:
        layouts = dashboard_customizer.list_layouts(user_id)
        return {"success": True, "data": layouts}
    except Exception as e:
        logger.error(f"List layouts failed: {e}")
        return {"success": False, "error": str(e)}


@router.delete("/api/dashboard/layouts/{layout_name}")
async def delete_layout(layout_name: str, user_id: str = "default"):
    try:
        dashboard_customizer.delete_layout(user_id, layout_name)
        return {"success": True}
    except Exception as e:
        logger.error(f"Delete layout failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/dashboard/comparison")
async def get_comparison(metric: str = "revenue", time_range: str = "7d"):
    try:
        data = dashboard_customizer.get_comparison_data(metric, time_range)
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"Get comparison data failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/batch")
async def create_batch(req: CreateBatchRequest):
    try:
        batch_id = batch_operations.create_batch(
            user_id=req.user_id,
            operation_type=req.operation_type,
            target_type=req.target_type,
            target_ids=req.target_ids,
            params=req.params,
        )
        return {"success": True, "data": {"batch_id": batch_id}}
    except ValueError as e:
        logger.warning(f"Create batch validation error: {e}")
        return {"success": False, "error": str(e)}
    except Exception as e:
        logger.error(f"Create batch failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/batch/{batch_id}/execute")
async def execute_batch(batch_id: int):
    try:
        result = batch_operations.execute_batch(batch_id)
        return {"success": True, "data": result}
    except ValueError as e:
        logger.warning(f"Execute batch validation error: {e}")
        return {"success": False, "error": str(e)}
    except Exception as e:
        logger.error(f"Execute batch failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/batch/{batch_id}")
async def get_batch_status(batch_id: int):
    try:
        status = batch_operations.get_batch_status(batch_id)
        if not status:
            return {"success": False, "error": "Batch not found"}
        return {"success": True, "data": status}
    except Exception as e:
        logger.error(f"Get batch status failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/batch")
async def list_batches(user_id: str = None, status: str = None, limit: int = 20):
    try:
        batches = batch_operations.list_batches(user_id=user_id, status=status, limit=limit)
        return {"success": True, "data": batches}
    except Exception as e:
        logger.error(f"List batches failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/batch/{batch_id}/cancel")
async def cancel_batch(batch_id: int):
    try:
        cancelled = batch_operations.cancel_batch(batch_id)
        if not cancelled:
            return {"success": False, "error": "Batch not found or not in pending status"}
        return {"success": True, "data": {"batch_id": batch_id, "status": "cancelled"}}
    except Exception as e:
        logger.error(f"Cancel batch failed: {e}")
        return {"success": False, "error": str(e)}
