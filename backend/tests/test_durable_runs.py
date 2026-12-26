import asyncio

import pytest

from services.run_store import LeaseLost, RunStore
from services.run_worker import RunWorker


@pytest.fixture
def store(tmp_path):
    return RunStore(str(tmp_path / "runs.db"))


def create(store, **kwargs):
    return store.create(owner="alice", session_id="session", prompt="test",
                        request_key="request-key", **kwargs)


def expire(store, run_id):
    with store.connection() as conn:
        conn.execute("UPDATE agent_runs SET lease_until=0 WHERE id=?", (run_id,))


def test_create_retry_is_idempotent_and_rejects_changed_payload(store):
    first = create(store)
    assert create(store)["id"] == first["id"]
    with pytest.raises(ValueError):
        create(store, context={"product_id": "other"})
    assert len(store.list("alice")) == 1


def test_owner_separation_and_artifact_lookup(store):
    item = create(store)
    assert store.get(item["id"], "bob") is None
    assert store.list("bob") == []
    with pytest.raises(KeyError):
        store.approve(item["id"], "bob")
    artifact = store.artifact(item["id"], "test", {"quantity": 10})
    assert store.read_artifact("different-run", artifact) is None
    assert store.read_artifact(item["id"], artifact) == {"quantity": 10}


def test_lease_prevents_second_worker_and_fences_stale_completion(store):
    item = create(store)
    first = store.claim()
    assert store.claim() is None
    expire(store, item["id"])
    second = RunStore(store.db_path).claim()
    assert second["id"] == first["id"]
    assert second["lease_owner"] != first["lease_owner"]
    with pytest.raises(LeaseLost):
        store.finish(item["id"], first["lease_owner"], "completed")
    with pytest.raises(LeaseLost):
        store.emit(item["id"], "content", {"content": "stale"}, first["lease_owner"])


def test_crashed_write_moves_to_verification_without_reexecution(store):
    item = create(store)
    claimed = store.claim()
    store.checkpoint(item["id"], claimed["lease_owner"], {"write_started": True})
    expire(store, item["id"])
    assert store.claim() is None
    assert store.get(item["id"])["status"] == "verification_required"


def test_waiting_approval_survives_restart(store):
    item = create(store, mode="replenishment")
    claimed = store.claim()
    store.checkpoint(item["id"], claimed["lease_owner"], {"proposal": {"quantity": 4}})
    store.finish(item["id"], claimed["lease_owner"], "waiting_approval")
    restarted = RunStore(store.db_path)
    assert restarted.claim() is None
    restarted.approve(item["id"], "alice")
    resumed = restarted.claim()
    assert resumed["checkpoint"]["approved"] is True
    assert resumed["checkpoint"]["proposal"]["quantity"] == 4
    with pytest.raises(ValueError):
        restarted.approve(item["id"], "alice")


@pytest.mark.parametrize("stage", ["queued", "running", "waiting_approval"])
def test_cancelled_tasks_do_not_become_completed(store, stage):
    item = create(store)
    claimed = store.claim() if stage != "queued" else None
    if stage == "waiting_approval":
        store.finish(item["id"], claimed["lease_owner"], stage)
    store.cancel(item["id"], "alice")
    if stage == "running":
        store.finish(item["id"], claimed["lease_owner"], "completed")
    assert store.get(item["id"])["status"] == "cancelled"
    assert store.claim() is None


def test_ordered_event_cursor_replays_only_missing_events(store):
    item = create(store)
    claimed = store.claim()
    seq = store.emit(item["id"], "content", {"content": "result"}, claimed["lease_owner"])
    store.finish(item["id"], claimed["lease_owner"], "completed", {"summary": "result"})
    events = store.events(item["id"], after=seq)
    assert [e["type"] for e in events] == ["done"]
    all_events = store.events(item["id"])
    assert [e["seq"] for e in all_events] == list(range(1, len(all_events) + 1))


def test_worker_persists_real_failure(store):
    item = create(store)
    async def fail(run, db):
        raise RuntimeError("model unavailable")
    worker = RunWorker(store, {"chat": fail})
    assert asyncio.run(worker.execute_once())
    actual = store.get(item["id"])
    assert actual["status"] == "failed"
    assert "model unavailable" in actual["error"]


def test_worker_recovers_read_only_task_after_process_restart(store):
    item = create(store)
    store.claim()
    expire(store, item["id"])
    async def complete(run, db):
        return "completed", {"summary": "verified"}
    worker = RunWorker(RunStore(store.db_path), {"chat": complete})
    assert asyncio.run(worker.execute_once())
    assert store.get(item["id"])["result"]["summary"] == "verified"


def test_result_events_are_published_once_after_recovery(store):
    item = create(store)
    claimed = store.claim()
    seq = store.emit(item["id"], "content", {"content": "result"}, claimed["lease_owner"], event_key="chat:content")
    expire(store, item["id"])
    restored = store.claim()
    assert store.emit(item["id"], "content", {"content": "result"}, restored["lease_owner"], event_key="chat:content") == seq
    assert len([event for event in store.events(item["id"]) if event["type"] == "content"]) == 1


def test_recovery_preserves_cumulative_call_budget(store):
    from services.agent_runtime import RuntimeSession, current_session
    item = create(store)
    claimed = store.claim()
    store.usage(item["id"], claimed["lease_owner"], RuntimeSession(calls=16, tokens=9000))
    store.checkpoint(item["id"], claimed["lease_owner"], {"work_id": "saved"})
    expire(store, item["id"])
    async def complete(run, db):
        session = current_session.get()
        assert session.calls == 16 and session.tokens == 9000
        return "completed", {"summary": "saved result"}
    asyncio.run(RunWorker(store, {"chat": complete}).execute_once())
    assert store.get(item["id"])["result"]["usage"]["model_calls"] == 16
