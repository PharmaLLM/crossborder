"""Background execution independent of the lifetime of an HTTP connection."""
from __future__ import annotations

import asyncio
from contextlib import suppress

from loguru import logger
from services.agent_runtime import RuntimeSession, RuntimeStopped, current_session
from services.run_store import LeaseLost, RunStore


async def execute_chat(run, store):
    from services.orchestrator import agent_router
    from services.agent_work import agent_work_store
    checkpoint = run["checkpoint"]
    if not checkpoint.get("work_id"):
        work = agent_work_store.create(run["session_id"], run["owner"], run["prompt"],
                                      {**run["context"], "run_id": run["id"]})
        checkpoint["work_id"] = work["id"]
        store.checkpoint(run["id"], run["lease_owner"], checkpoint)
        store.emit(run["id"], "work", {"work": {"id": work["id"], "status": work["status"]}},
                   run["lease_owner"], event_key="chat:work")
    if checkpoint.get("response"):
        data = checkpoint["response"]
    else:
        response = await agent_router.route(run["prompt"], session_id=run["session_id"], user_id=run["owner"])
        data = response.model_dump()
        checkpoint["response"] = data
        store.checkpoint(run["id"], run["lease_owner"], checkpoint)
    current_session.get().check()
    if not data.get("summary", "").strip():
        raise RuntimeStopped("任务没有生成可交付的分析结果")
    store.artifact(run["id"], "agent_response", data, run["lease_owner"])
    agent_work_store.finish(checkpoint["work_id"], {**data, "run_id": run["id"]}, "analysis")
    for kind, payload in (
        ("content", {"content": data["summary"]}),
        ("actions", {"actions": data.get("actions", [])}),
        ("data_card", {"data": data.get("data", {})}),
        ("suggestions", {"suggestions": data.get("suggestions", [])}),
    ):
        store.emit(run["id"], kind, payload, run["lease_owner"], event_key=f"chat:{kind}")
    return "completed", data


class RunWorker:
    def __init__(self, store, handlers=None):
        from services.replenishment import execute_replenishment
        from services.customer_assist import execute_customer_assist
        from services.selection_evidence import execute_product_selection
        self.store = store
        self.handlers = handlers or {"chat": execute_chat, "replenishment": execute_replenishment,
                                     "customer_assist": execute_customer_assist, "product_selection": execute_product_selection}
        self.task = None

    async def execute_once(self):
        run = self.store.claim()
        if not run:
            return False
        run_id, lease = run["id"], run["lease_owner"]

        def cancelled():
            row = self.store.get(run_id)
            return not row or row["cancel_requested"] or row["lease_owner"] != lease

        async def emit(kind, payload):
            self.store.emit(run_id, kind, payload, lease)

        session = RuntimeSession(
            run_id=run_id, context=run["context"],
            max_calls=run["budget"].get("max_calls", 16), max_tool_calls=run["budget"].get("max_tool_calls", 40),
            max_seconds=run["budget"].get("max_seconds", 300), max_tokens=run["budget"].get("max_tokens", 100_000),
            check_cancelled=cancelled, emit=emit,
            save_artifact=lambda kind, content: self.store.artifact(run_id, kind, content, lease),
            save_usage=lambda session: self.store.usage(run_id, lease, session),
            calls=run["checkpoint"].get("runtime_usage", {}).get("calls", 0),
            tool_calls=run["checkpoint"].get("runtime_usage", {}).get("tool_calls", 0),
            tokens=run["checkpoint"].get("runtime_usage", {}).get("tokens", 0),
            provenance=run["checkpoint"].get("provenance", []),
        )
        token = current_session.set(session)

        async def heartbeat():
            while True:
                await asyncio.sleep(20)
                self.store.heartbeat(run_id, lease)

        pulse = asyncio.create_task(heartbeat())
        try:
            status, result = await asyncio.wait_for(self.handlers[run["mode"]](run, self.store), session.max_seconds)
            session.check()
            result["usage"] = {"model_calls": session.calls, "tool_calls": session.tool_calls,
                               "reserved_tokens": session.tokens}
            result["provenance"] = session.provenance
            self.store.finish(run_id, lease, status, result)
        except LeaseLost:
            logger.warning(f"Run {run_id} lost its lease; stale worker will not publish completion")
        except Exception as exc:
            latest = self.store.get(run_id)
            uncertain = latest and latest["checkpoint"].get("write_started")
            status = "verification_required" if uncertain else "cancelled" if latest and latest["cancel_requested"] else "failed"
            try:
                partial = {"orders": latest["checkpoint"].get("orders", [])} if latest else {}
                partial["usage"] = {"model_calls": session.calls, "tool_calls": session.tool_calls,
                                    "reserved_tokens": session.tokens}
                partial["provenance"] = session.provenance
                self.store.finish(run_id, lease, status, partial, error=str(exc))
                if latest and latest["checkpoint"].get("work_id"):
                    from services.agent_work import agent_work_store
                    agent_work_store.finish(latest["checkpoint"]["work_id"],
                                            {"error": str(exc), "run_id": run_id}, status)
            except LeaseLost:
                pass
            logger.warning(f"Run {run_id} stopped: {exc}")
        finally:
            pulse.cancel()
            with suppress(asyncio.CancelledError, LeaseLost):
                await pulse
            current_session.reset(token)
        return True

    async def loop(self):
        while True:
            try:
                worked = await self.execute_once()
                if not worked:
                    await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Agent worker cycle failed")
                await asyncio.sleep(2)

    def start(self):
        if not self.task or self.task.done():
            self.task = asyncio.create_task(self.loop())

    async def stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None


_worker = None


def get_worker():
    global _worker
    if _worker is None:
        _worker = RunWorker(RunStore())
    return _worker


def default_budget():
    return {"max_calls": 16, "max_tool_calls": 40, "max_seconds": 300, "max_tokens": 100_000}
