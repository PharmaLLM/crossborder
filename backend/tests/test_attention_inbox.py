from types import SimpleNamespace

from services.attention_inbox import attention_inbox
from services.run_store import RunStore


def test_local_inbox_aggregates_queues_and_hides_successful_receipts(tmp_path, monkeypatch):
    from services.approval import approval_engine
    from services import action_store, workflow_engine
    monkeypatch.setattr(approval_engine, 'count_requests', lambda status: 1)
    def records(status, limit=200, offset=0):
        if offset: return []
        if status == 'pending': return [{'id': 'pending', 'description': 'review', 'created_at': 1}]
        return [{'id': 'uncertain', 'description': 'verify', 'created_at': 2}, {'id': 'saved', 'description': 'saved', 'created_at': 3}]
    monkeypatch.setattr(approval_engine, 'list_requests', records)
    monkeypatch.setattr(action_store, 'ActionStore', lambda: SimpleNamespace(get=lambda key: {'ok': True} if key.endswith('saved') else None))
    monkeypatch.setattr(workflow_engine.workflow_engine, 'get_executions', lambda status, limit: [{'id': 'wf', 'name': 'workflow', 'created_at': 4}] if status == 'paused' else [])
    inbox = attention_inbox(RunStore(str(tmp_path / 'inbox.db')), 'local_user')
    assert inbox['total'] == 3
    assert [item['id'] for item in inbox['data']] == ['workflow:wf', 'approval:uncertain', 'approval:pending']
    assert not inbox['errors'] and not inbox['truncated']


def test_partial_failure_is_reported_instead_of_an_empty_success(tmp_path, monkeypatch):
    from services.approval import approval_engine
    from services.workflow_engine import workflow_engine
    def unavailable(*args): raise RuntimeError('database unavailable')
    monkeypatch.setattr(approval_engine, 'count_requests', unavailable)
    monkeypatch.setattr(workflow_engine, 'get_executions', unavailable)
    inbox = attention_inbox(RunStore(str(tmp_path / 'inbox.db')), 'local_user')
    assert len(inbox['errors']) == 2
