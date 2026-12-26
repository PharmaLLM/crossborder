import time
from fastapi import APIRouter, Query
from services.audit_log import audit_logger

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/logs")
async def get_audit_logs(
    tenant_id: str = Query(default=None),
    user_id: str = Query(default=None),
    action: str = Query(default=None),
    resource_type: str = Query(default=None),
    resource_id: str = Query(default=None),
    severity: str = Query(default=None),
    category: str = Query(default=None),
    start_time: float = Query(default=None),
    end_time: float = Query(default=None),
    limit: int = Query(default=50, le=1000),
    offset: int = Query(default=0, ge=0),
):
    filters = {}
    if tenant_id is not None:
        filters["tenant_id"] = tenant_id
    if user_id is not None:
        filters["user_id"] = user_id
    if action is not None:
        filters["action"] = action
    if resource_type is not None:
        filters["resource_type"] = resource_type
    if resource_id is not None:
        filters["resource_id"] = resource_id
    if severity is not None:
        filters["severity"] = severity
    if category is not None:
        filters["category"] = category
    if start_time is not None:
        filters["start_time"] = start_time
    if end_time is not None:
        filters["end_time"] = end_time

    data = audit_logger.query(filters=filters or None, limit=limit, offset=offset)
    return {"success": True, "data": data}


@router.get("/logs/{log_id}/verify")
async def verify_log_integrity(log_id: int):
    valid = audit_logger.verify_integrity(log_id)
    return {"success": True, "data": {"log_id": log_id, "integrity_valid": valid}}


@router.get("/resource-history")
async def get_resource_history(
    resource_type: str = Query(...),
    resource_id: str = Query(...),
):
    data = audit_logger.get_resource_history(resource_type, resource_id)
    return {"success": True, "data": data}


@router.get("/user-activity")
async def get_user_activity(
    user_id: str = Query(...),
    days: int = Query(default=30, ge=1),
):
    data = audit_logger.get_user_activity(user_id, days)
    return {"success": True, "data": data}


@router.get("/critical-events")
async def get_critical_events(
    days: int = Query(default=7, ge=1),
):
    data = audit_logger.get_critical_events(days)
    return {"success": True, "data": data}


@router.get("/compliance-report")
async def get_compliance_report(
    days: int = Query(default=30, ge=1),
):
    data = audit_logger.generate_compliance_report(days)
    return {"success": True, "data": data}


@router.get("/export")
async def export_audit_logs(
    format: str = Query(default="json"),
    tenant_id: str = Query(default=None),
    user_id: str = Query(default=None),
    action: str = Query(default=None),
    resource_type: str = Query(default=None),
    resource_id: str = Query(default=None),
    severity: str = Query(default=None),
    category: str = Query(default=None),
    start_time: float = Query(default=None),
    end_time: float = Query(default=None),
):
    filters = {}
    if tenant_id is not None:
        filters["tenant_id"] = tenant_id
    if user_id is not None:
        filters["user_id"] = user_id
    if action is not None:
        filters["action"] = action
    if resource_type is not None:
        filters["resource_type"] = resource_type
    if resource_id is not None:
        filters["resource_id"] = resource_id
    if severity is not None:
        filters["severity"] = severity
    if category is not None:
        filters["category"] = category
    if start_time is not None:
        filters["start_time"] = start_time
    if end_time is not None:
        filters["end_time"] = end_time

    data = audit_logger.export_audit_logs(format=format, filters=filters or None)
    return {"success": True, "data": data}
