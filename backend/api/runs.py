import asyncio
import json
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from services.run_store import TERMINAL
from services.run_worker import default_budget, get_worker


router = APIRouter(prefix="/api/runs", tags=["agent runs"])


def run_owner(request: Request):
    # An authentication middleware may set this value. The request body cannot.
    # Existing deployments are local, single-workspace applications.
    return getattr(request.state, "user_id", None) or os.getenv("AGENT_LOCAL_OWNER", "local_user")


class CreateRun(BaseModel):
    prompt: str = Field(min_length=1, max_length=12_000)
    session_id: str = Field(default="default", min_length=1, max_length=160)
    mode: str = Field(default="chat", pattern="^(chat|replenishment|customer_assist|product_selection)$")
    context: dict = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=160)


class ApproveRun(BaseModel):
    approved: bool = True


def owned(run_id, owner):
    item = get_worker().store.get(run_id, owner)
    if not item:
        raise HTTPException(404, "任务不存在")
    return item


def public_run(item):
    return {k: v for k, v in item.items() if k not in {"lease_owner", "lease_until", "fingerprint", "request_key", "owner"}}


async def chat_and_wait(prompt, owner, session_id="default", context=None, idempotency_key=None):
    """Legacy JSON endpoints wait on the same durable task used by SSE."""
    created = await create_run(CreateRun(prompt=prompt, session_id=session_id, context=context or {},
                                         idempotency_key=idempotency_key or uuid.uuid4().hex), owner)
    run_id = created["data"]["id"]
    for _ in range(720):
        item = owned(run_id, owner)
        if item["status"] == "completed":
            return {**item["result"], "run_id": run_id}
        if item["status"] in TERMINAL | {"waiting_approval"}:
            raise HTTPException(409, {"run_id": run_id, "status": item["status"], "error": item.get("error")})
        await asyncio.sleep(0.5)
    raise HTTPException(202, {"run_id": run_id, "status": "running", "message": "任务继续在后台执行，请查询任务记录"})


@router.post("", status_code=202)
async def create_run(body: CreateRun, owner=Depends(run_owner)):
    if len(json.dumps(body.context, ensure_ascii=False)) > 8000:
        raise HTTPException(400, "业务上下文过大")
    if body.context.get("model_profile", "standard") not in {"fast", "standard", "deep"}:
        raise HTTPException(400, "模型配置必须为 fast、standard 或 deep")
    try:
        if body.mode in {"customer_assist", "product_selection"}:
            from services.local_workspace import require_local_owner, validate_local_context
            require_local_owner(owner)
            validate_local_context(body.context)
        worker = get_worker()
        item = worker.store.create(owner=owner, session_id=body.session_id, prompt=body.prompt,
                                   mode=body.mode, context=body.context, request_key=body.idempotency_key,
                                   budget=default_budget())
        worker.start()
        return {"success": True, "data": public_run(item)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("")
async def list_runs(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                    status: str | None = None, search: str = Query("", max_length=160),
                    session_id: str | None = Query(None, max_length=160), mode: str | None = None, owner=Depends(run_owner)):
    if status and status not in TERMINAL | {"queued", "running", "waiting_approval"}:
        raise HTTPException(400, "未知任务状态")
    if mode and mode not in {"chat", "replenishment", "customer_assist", "product_selection"}:
        raise HTTPException(400, "未知任务类型")
    store = get_worker().store
    return {"success": True, "data": [public_run(item) for item in store.list(owner, limit, offset, status, search, session_id, mode)],
            "total": store.count(owner, status, search, session_id, mode)}


@router.get("/inbox")
async def get_inbox(owner=Depends(run_owner)):
    # Legacy approvals/workflows belong to the local workspace; never assign them
    # to a user authenticated by middleware until those stores support ownership.
    from services.attention_inbox import attention_inbox
    return {"success": True, **attention_inbox(get_worker().store, owner)}


@router.get("/{run_id}")
async def get_run(run_id: str, owner=Depends(run_owner)):
    return {"success": True, "data": public_run(owned(run_id, owner))}


@router.post("/{run_id}/cancel")
async def cancel_run(run_id: str, owner=Depends(run_owner)):
    owned(run_id, owner)
    return {"success": True, "data": public_run(get_worker().store.cancel(run_id, owner))}


@router.post("/{run_id}/approve")
async def approve_run(run_id: str, body: ApproveRun, owner=Depends(run_owner)):
    owned(run_id, owner)
    try:
        worker = get_worker()
        item = worker.store.approve(run_id, owner, body.approved)
        worker.start()
        return {"success": True, "data": public_run(item)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


async def event_stream(request, run_id, owner, after=0):
    store = get_worker().store
    idle = 0
    while not await request.is_disconnected():
        events = store.events(run_id, after)
        for event in events:
            after = event["seq"]
            yield f"id: {after}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        item = store.get(run_id, owner)
        if not item:
            break
        if len(events) < 200 and item["status"] in TERMINAL | {"waiting_approval"}:
            # One last read handles a finish that happened between the event and state reads.
            if store.events(run_id, after, 1):
                continue
            break
        idle += 1
        if idle % 30 == 0:
            yield ": heartbeat\n\n"
        await asyncio.sleep(0.5)


@router.get("/{run_id}/events")
async def get_events(run_id: str, request: Request, after: int = Query(0, ge=0), owner=Depends(run_owner)):
    owned(run_id, owner)
    last = request.headers.get("Last-Event-ID")
    if last:
        try:
            cursor = int(last)
            if cursor < 0:
                raise ValueError("negative cursor")
            after = max(after, cursor)
        except ValueError as exc:
            raise HTTPException(400, "Last-Event-ID 必须是非负整数") from exc
    return StreamingResponse(event_stream(request, run_id, owner, after), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{run_id}/artifacts")
async def list_artifacts(run_id: str, owner=Depends(run_owner)):
    owned(run_id, owner)
    return {"success": True, "data": get_worker().store.artifacts(run_id)}


@router.get("/{run_id}/timeline")
async def get_timeline(run_id: str, after: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), owner=Depends(run_owner)):
    owned(run_id, owner)
    events = get_worker().store.events(run_id, after, limit + 1)
    page = events[:limit]
    return {"success": True, "data": page, "has_more": len(events) > limit,
            "next_cursor": page[-1]["seq"] if page else after}


@router.get("/{run_id}/artifacts/{artifact_id}")
async def read_artifact(run_id: str, artifact_id: str, owner=Depends(run_owner)):
    owned(run_id, owner)
    value = get_worker().store.read_artifact(run_id, artifact_id)
    if value is None:
        raise HTTPException(404, "产物不存在")
    return {"success": True, "data": value}
