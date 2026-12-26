import asyncio

import pytest

from services.workflow_engine import WORKFLOW_DEFINITIONS, StepStatus, WorkflowEngine, WorkflowStatus


@pytest.fixture
def engine(monkeypatch):
    from models.database import DatabaseManager
    db = DatabaseManager()
    db._get_conn().execute("DELETE FROM workflow_executions")
    db._get_conn().execute("DELETE FROM action_executions") if db._get_conn().execute("SELECT name FROM sqlite_master WHERE name='action_executions'").fetchone() else None
    db._get_conn().commit()
    monkeypatch.setitem(WORKFLOW_DEFINITIONS, "test", {"name": "test", "description": "test", "steps": [
        {"id": "read", "name": "read", "agent": "test", "action": "read", "params": {"value": 7}, "on_success": ["write"]},
        {"id": "write", "name": "write", "agent": "test", "action": "write", "requires_approval": True, "params": {"value": 9}},
    ]})
    engine = WorkflowEngine()
    engine.register_action("read", lambda params, context: {"observed": params["value"]})
    return engine


def test_approval_pause_survives_restart_and_executes_approved_action(engine):
    calls = []
    engine.register_action("write", lambda params, context: calls.append(params["value"]) or {"saved": True})
    item = asyncio.run(engine.execute_workflow("test"))
    assert item.status == WorkflowStatus.WAITING_APPROVAL
    assert not calls
    restored = WorkflowEngine()
    restored.register_action("write", lambda params, context: calls.append(params["value"]) or {"saved": True})
    loaded = restored.get_execution(item.id)
    assert loaded.steps[0].on_success == ["write"]
    assert loaded.steps[1].params == {"value": 9}
    assert loaded.steps[1].checkpoint_data["context_snapshot"]["observed"] == 7
    result = asyncio.run(restored.approve_step(item.id, "write"))
    assert result["execution_status"] == "completed"
    assert calls == [9]
    assert "error" in asyncio.run(restored.approve_step(item.id, "write"))
    assert calls == [9]


def test_concurrent_approval_executes_once(engine):
    calls = []
    async def write(params, context):
        await asyncio.sleep(0.01)
        calls.append(1)
        return {"saved": True}
    engine.register_action("write", write)
    async def scenario():
        item = await engine.execute_workflow("test")
        return await asyncio.gather(engine.approve_step(item.id, "write"), engine.approve_step(item.id, "write"))
    results = asyncio.run(scenario())
    assert sum("error" not in r for r in results) == 1
    assert calls == [1]


def test_failed_read_step_retries_after_restart_without_skipping(engine):
    def fail(params, context):
        raise ValueError("network unavailable")
    engine.register_action("read", fail)
    item = asyncio.run(engine.execute_workflow("test"))
    assert item.status == WorkflowStatus.FAILED
    restored = WorkflowEngine()
    restored.register_action("read", lambda p, c: {"observed": p["value"]})
    result = asyncio.run(restored.resume_workflow(item.id))
    assert result["status"] == "waiting_approval"
    assert restored.get_execution(item.id).steps[0].status == StepStatus.COMPLETED


def test_uncertain_mutation_is_never_replayed(engine):
    calls = []
    def write(params, context):
        calls.append(1)
        raise TimeoutError("acknowledgment lost")
    engine.register_action("write", write)
    item = asyncio.run(engine.execute_workflow("test"))
    result = asyncio.run(engine.approve_step(item.id, "write"))
    assert result["execution_status"] == "verification_required"
    assert "error" in asyncio.run(engine.resume_workflow(item.id))
    assert calls == [1]


def test_condition_checked_before_requesting_approval(engine):
    WORKFLOW_DEFINITIONS["test"]["steps"][1]["condition"] = {"field": "context.observed", "op": "lt", "value": 0}
    item = asyncio.run(engine.execute_workflow("test"))
    assert item.status == WorkflowStatus.COMPLETED
    assert item.steps[1].status == StepStatus.SKIPPED


def test_matching_context_condition_reaches_approval(engine):
    WORKFLOW_DEFINITIONS["test"]["steps"][1]["condition"] = {"field": "context.observed", "op": "gt", "value": 0}
    item = asyncio.run(engine.execute_workflow("test"))
    assert item.status == WorkflowStatus.WAITING_APPROVAL
    assert item.steps[1].status == StepStatus.WAITING_APPROVAL


def test_missing_handler_is_failure_not_success(engine):
    engine._action_handlers.clear()
    item = asyncio.run(engine.execute_workflow("test"))
    assert item.status == WorkflowStatus.FAILED
    assert item.steps[0].status == StepStatus.FAILED


def test_old_waiting_workflows_and_direct_history_survive_cache_limit(engine):
    from services.workflow_engine import WorkflowExecution, WorkflowStep
    old = WorkflowExecution('old-completed', 'old completed', '', 'manual', status=WorkflowStatus.COMPLETED, created_at=1)
    waiting = WorkflowExecution('old-waiting', 'old waiting', '', 'manual', status=WorkflowStatus.WAITING_APPROVAL,
                                steps=[WorkflowStep('write', 'write', 'test', 'write', status=StepStatus.WAITING_APPROVAL)], created_at=2)
    engine._persist_execution(old)
    engine._persist_execution(waiting)
    for i in range(5):
        engine._persist_execution(WorkflowExecution(f'recent-{i}', 'recent', '', 'manual', status=WorkflowStatus.COMPLETED, created_at=10+i))
    restored = WorkflowEngine()
    restored._max_history = 2
    assert [item['id'] for item in restored.get_executions('waiting_approval')] == ['old-waiting']
    assert 'old-completed' not in restored._executions
    assert restored.get_execution('old-completed').status == WorkflowStatus.COMPLETED


def test_legacy_name_status_steps_load_without_500(engine):
    import json
    from models.database import DatabaseManager
    db = DatabaseManager()
    db._get_conn().execute(
        "INSERT OR REPLACE INTO workflow_executions "
        "(id,name,description,trigger,status,steps_json,context_json,error,created_at,started_at,completed_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            "wf_legacy_seed",
            "Comment Sentiment Analysis",
            "legacy seed shape",
            "webhook",
            "running",
            json.dumps([
                {"name": "fetch_comments", "status": "completed"},
                {"name": "analyze_sentiment", "status": "running"},
                {"name": "generate_replies", "status": "pending"},
            ]),
            json.dumps({"platform": "all"}),
            "",
            1,
            2,
            0,
        ),
    )
    db._get_conn().commit()
    restored = WorkflowEngine()
    items = restored.get_executions()
    match = next(item for item in items if item["id"] == "wf_legacy_seed")
    assert match["status"] == "verification_required"
    assert len(match["steps"]) == 3
    assert match["steps"][0]["id"] == "fetch_comments"
    assert match["steps"][0]["agent"] == "unknown"
