from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from services.action_executor import execute_action, validate_action, _WRITE_ACTION_TYPES
from services.action_store import ActionStore
from services.approval import approval_engine, RiskLevel

router = APIRouter(prefix="/api/approval", tags=["approval"])


class ExecuteActionRequest(BaseModel):
    type: str
    params: dict = Field(default_factory=dict)
    description: str = ""
    requires_confirmation: bool = True
    agent: str = "chat"
    user_id: str | None = None
    idempotency_key: str = Field(min_length=8, max_length=160)


class ApprovalActionRequest(BaseModel):
    request_id: str
    reviewer: str = "admin"
    note: str = ""


class SubmitApprovalRequest(BaseModel):
    agent: str = "general"
    action_type: str
    description: str
    params: dict = Field(default_factory=dict)
    risk_level: RiskLevel = RiskLevel.MEDIUM
    idempotency_key: str = Field(min_length=8, max_length=160)


def _with_execution(item: dict) -> dict:
    item["execution"] = ActionStore().get(f"approval:{item['id']}")
    return item


@router.get("/pending")
async def get_pending():
    return {"success": True, "data": approval_engine.get_pending()}


@router.get("/requests")
async def list_requests(status: str = "all", limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    try:
        items = approval_engine.list_requests(status, limit, offset)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"success": True, "data": [_with_execution(item) for item in items],
            "total": approval_engine.count_requests(status), "pending_count": approval_engine.count_requests("pending")}


@router.get("/requests/{request_id}")
async def get_request(request_id: str):
    try:
        return {"success": True, "data": _with_execution(asdict(approval_engine.get_request(request_id)))}
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/actions/status/{request_key}")
async def get_action_status(request_key: str):
    result = ActionStore().get(f"client:{request_key}")
    if result is None:
        raise HTTPException(404, "未找到此请求")
    if result.get("approval_id"):
        result = {**result, "approval": _with_execution(asdict(approval_engine.get_request(result["approval_id"])))}
    return {"success": True, "data": result}


@router.post("/submit")
async def submit_approval(req: SubmitApprovalRequest):
    # Only supported actions enter the automatic execution queue. Server owns risk classification.
    result = await execute_action(
        {"type": req.action_type, "params": req.params, "description": req.description,
         "requires_confirmation": True}, agent=req.agent, request_key=f"client:{req.idempotency_key}",
    )
    return {"success": result.get("ok", False), "data": result, "error": result.get("error")}


@router.post("/approve")
async def approve_request(req: ApprovalActionRequest):
    try:
        current = approval_engine.get_request(req.request_id)
        if current.action_type not in _WRITE_ACTION_TYPES or _WRITE_ACTION_TYPES[current.action_type][0] is None:
            raise ValueError("该历史审批的操作尚未接入执行能力，请拒绝该审批并转人工处理")
        validate_action(current.action_type, current.params)
        result = await approval_engine.approve(req.request_id, req.reviewer, req.note)
        execution = await execute_action(
            {"type": result.action_type, "params": result.params, "description": result.description},
            agent=result.agent, force_execute=True, request_key=f"approval:{result.id}",
        )
        # Approval succeeded; execution has its own status and error.
        return {"success": True, "data": {**asdict(result), "execution": execution}}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/reject")
async def reject_request(req: ApprovalActionRequest):
    try:
        result = await approval_engine.reject(req.request_id, req.reviewer, req.note)
        return {"success": True, "data": asdict(result)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/actions/execute")
async def execute_action_endpoint(req: ExecuteActionRequest):
    result = await execute_action(
        {"type": req.type, "params": req.params, "description": req.description,
         "requires_confirmation": req.requires_confirmation},
        agent=req.agent, user_id=req.user_id, request_key=f"client:{req.idempotency_key}",
    )
    return {"success": result.get("ok", False), "data": result, "error": result.get("error")}
