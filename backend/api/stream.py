"""Compatibility transport for durable Agent runs; closing SSE does not cancel work."""
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from api.runs import CreateRun, create_run, event_stream, run_owner

router = APIRouter(prefix="/api/stream", tags=["streaming"])


class StreamChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=12_000)
    session_id: str = Field(default="default", min_length=1, max_length=160)
    user_id: str = "default_user"  # compatibility only; identity is server-owned
    context: dict = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=160)


@router.post("/chat")
async def stream_chat_endpoint(req: StreamChatRequest, request: Request, owner=Depends(run_owner)):
    result = await create_run(CreateRun(
        prompt=req.content, session_id=req.session_id, context=req.context,
        idempotency_key=req.idempotency_key or uuid.uuid4().hex,
    ), owner)
    run_id = result["data"]["id"]
    return StreamingResponse(
        event_stream(request, run_id, owner), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Agent-Run-Id": run_id},
    )
