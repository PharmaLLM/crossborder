import asyncio
import importlib.util
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from services.run_store import RunStore
from services.run_worker import RunWorker


def module():
    spec = importlib.util.spec_from_file_location("isolated_runs_api", Path(__file__).parents[1] / "api" / "runs.py")
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_api_ownership_cursor_approval_and_artifacts(tmp_path, monkeypatch):
    routes = module()
    store = RunStore(str(tmp_path / "api.db"))
    worker = RunWorker(store)
    monkeypatch.setattr(routes, "get_worker", lambda: worker)
    monkeypatch.setattr(worker, "start", lambda: None)
    app = FastAPI()
    app.include_router(routes.router)
    # Simulate trusted authentication middleware, rather than a body-provided identity.
    async def alice():
        return "alice"
    app.dependency_overrides[routes.run_owner] = alice
    with TestClient(app) as client:
        body = {"prompt": "补货", "mode": "replenishment", "idempotency_key": "request-123"}
        response = client.post("/api/runs", json=body)
        assert response.status_code == 202
        run_id = response.json()["data"]["id"]
        assert "lease_owner" not in response.json()["data"]
        assert client.post("/api/runs", json=body).json()["data"]["id"] == run_id
        assert client.post("/api/runs", json={**body, "prompt": "different"}).status_code == 409
        claimed = store.claim()
        artifact_id = store.artifact(run_id, "proposal", {"quantity": 8}, claimed["lease_owner"])
        store.finish(run_id, claimed["lease_owner"], "waiting_approval")
        assert client.get(f"/api/runs/{run_id}/artifacts/{artifact_id}").json()["data"] == {"quantity": 8}
        cursor = store.events(run_id)[-2]["seq"]
        events = client.get(f"/api/runs/{run_id}/events?after={cursor}")
        assert "waiting_approval" in events.text
        assert "id: 1\n" not in events.text
        app.dependency_overrides[routes.run_owner] = lambda: "bob"
        assert client.get(f"/api/runs/{run_id}").status_code == 404
        assert client.get(f"/api/runs/{run_id}/events").status_code == 404
        assert client.post(f"/api/runs/{run_id}/approve", json={"approved": True}).status_code == 404
        assert client.get("/api/runs").json()["data"] == []
        app.dependency_overrides[routes.run_owner] = alice
        assert client.post(f"/api/runs/{run_id}/approve", json={"approved": True}).status_code == 200
        assert client.post(f"/api/runs/{run_id}/approve", json={"approved": True}).status_code == 409


def test_body_cannot_assign_run_owner(tmp_path, monkeypatch):
    routes = module()
    worker = RunWorker(RunStore(str(tmp_path / "api.db")))
    monkeypatch.setattr(routes, "get_worker", lambda: worker)
    monkeypatch.setattr(worker, "start", lambda: None)
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        result = client.post("/api/runs", json={"prompt": "test", "user_id": "admin", "owner": "admin",
                                               "idempotency_key": "request-123"}).json()["data"]
        assert worker.store.get(result["id"])["owner"] == "local_user"


def test_history_search_pagination_and_timeline_are_owner_scoped(tmp_path, monkeypatch):
    routes = module()
    store = RunStore(str(tmp_path / 'history.db'))
    worker = RunWorker(store)
    monkeypatch.setattr(routes, 'get_worker', lambda: worker)
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.run_owner] = lambda: 'alice'
    oldest = store.create(owner='alice', session_id='session-a', prompt='SKU 100% old', request_key='old-record-1')
    for i in range(55):
        store.create(owner='alice', session_id='session-b', prompt=f'new {i}', request_key=f'record-{i}')
    store.create(owner='bob', session_id='session-a', prompt='SKU 100% private', request_key='private-record')
    with TestClient(app) as client:
        page = client.get('/api/runs?offset=50&limit=10').json()
        assert page['total'] == 56 and len(page['data']) == 6
        assert oldest['id'] in {r['id'] for r in page['data']}
        assert client.get(f"/api/runs/{oldest['id']}").json()['data']['id'] == oldest['id']
        search = client.get('/api/runs', params={'search': '100%'}).json()
        assert search['total'] == 1 and search['data'][0]['id'] == oldest['id']
        session = client.get('/api/runs', params={'session_id': 'session-a'}).json()
        assert session['total'] == 1
        assert client.get('/api/runs?status=unknown').status_code == 400
        claim = store.claim()
        store.emit(oldest['id'], 'progress', {'content': 'read data'}, claim['lease_owner'])
        timeline = client.get(f"/api/runs/{oldest['id']}/timeline?limit=1").json()
        assert timeline['has_more'] and timeline['next_cursor'] == 1
        assert timeline['data'][0]['created_at'] > 0
        second = client.get(f"/api/runs/{oldest['id']}/timeline?after=1").json()
        assert len(second['data']) == 2 and not second['has_more']
        app.dependency_overrides[routes.run_owner] = lambda: 'bob'
        assert client.get(f"/api/runs/{oldest['id']}/timeline").status_code == 404


def test_authenticated_inbox_does_not_include_unowned_legacy_queues(tmp_path, monkeypatch):
    routes = module()
    store = RunStore(str(tmp_path / 'inbox.db'))
    worker = RunWorker(store)
    monkeypatch.setattr(routes, 'get_worker', lambda: worker)
    run = store.create(owner='alice', session_id='test', prompt='review purchase', request_key='inbox-record')
    claim = store.claim()
    store.finish(run['id'], claim['lease_owner'], 'waiting_approval')
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.run_owner] = lambda: 'alice'
    with TestClient(app) as client:
        inbox = client.get('/api/runs/inbox').json()
        assert inbox['total'] == 1 and inbox['data'][0]['href'] == f"/tasks/{run['id']}"
        assert inbox['data'][0]['source'] == 'task'
        assert not inbox['errors']
