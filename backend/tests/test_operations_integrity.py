"""Business-level regression tests using temporary SQLite and real isolated API routers."""
import asyncio
import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def route_module(name):
    # api/__init__.py eagerly imports every AI/scraper integration. Exercise the actual
    # requested router without booting those unrelated integrations or making network calls.
    spec = importlib.util.spec_from_file_location(f"integrity_{name}", Path(__file__).parents[1] / "api" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def business(monkeypatch):
    from models.database import DatabaseManager
    from services.approval import ApprovalEngine
    from services.action_store import ActionStore
    from services import action_executor
    db = DatabaseManager()
    ActionStore(db)
    conn = db._get_conn()
    for table in ("approval_requests", "action_executions", "inventory", "purchase_orders", "orders", "optimization_logs"):
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    engine = ApprovalEngine(db)
    monkeypatch.setattr(action_executor, "approval_engine", engine)
    return db, engine


def approval_client(business, monkeypatch):
    module = route_module("approval_api")
    monkeypatch.setattr(module, "approval_engine", business[1])
    app = FastAPI()
    app.include_router(module.router)
    return TestClient(app)


def seed_inventory(db, warehouse="A", quantity=10):
    db._get_conn().execute(
        "INSERT INTO inventory(product_id, product_name, quantity, warehouse) VALUES ('SKU1','测试商品',?,?)",
        (quantity, warehouse),
    )
    db._get_conn().commit()


def test_approval_executes_once_and_returns_persistent_receipt(business, monkeypatch):
    db, _ = business
    seed_inventory(db)
    with approval_client(business, monkeypatch) as client:
        action = {"type": "update_inventory", "params": {"product_id": "SKU1", "quantity": 20}, "idempotency_key": "inventory-request-1"}
        submitted = client.post("/api/approval/actions/execute", json=action).json()
        request_id = submitted["data"]["approval_id"]
        assert request_id and submitted["data"]["status"] == "pending"
        assert db._get_conn().execute("SELECT quantity FROM inventory").fetchone()[0] == 10
        assert client.post("/api/approval/actions/execute", json=action).json()["data"]["approval_id"] == request_id
        approved = client.post("/api/approval/approve", json={"request_id": request_id}).json()
        assert approved["data"]["status"] == "approved"
        assert approved["data"]["execution"]["status"] == "saved_locally"
        assert db._get_conn().execute("SELECT quantity FROM inventory").fetchone()[0] == 20
        repeated = client.post("/api/approval/approve", json={"request_id": request_id}).json()
        assert repeated["data"]["execution"]["replayed"] is True
        history = client.get("/api/approval/requests?status=approved").json()
        assert history["total"] == 1
        assert history["data"][0]["execution"]["ok"] is True


def test_rejection_survives_restart_and_cannot_be_approved(business, monkeypatch):
    from services.approval import ApprovalEngine
    db, engine = business
    request = asyncio.run(engine.request_approval("test", "create_purchase_order", "采购", {}, __import__('services.approval', fromlist=['RiskLevel']).RiskLevel.MEDIUM))
    asyncio.run(engine.reject(request.id, "reviewer", "数量有误"))
    restarted = ApprovalEngine(db)
    assert restarted.get_pending() == []
    history = restarted.list_requests("rejected")
    assert history[0]["resolution_note"] == "数量有误"
    with pytest.raises(ValueError):
        asyncio.run(restarted.approve(request.id))


@pytest.mark.parametrize("action", ["pause_campaign", "adjust_budget", "reply_comment", "process_return", "publish_post", "unknown_action"])
def test_unsupported_actions_do_not_create_approvals_or_fake_logs(business, action):
    from services.action_executor import execute_action
    db, engine = business
    result = asyncio.run(execute_action({"type": action, "params": {"campaign_id": "campaign-1"}}))
    assert result["ok"] is False and result["kind"] == "unsupported"
    assert engine.get_pending() == []
    assert db._get_conn().execute("SELECT COUNT(*) FROM optimization_logs").fetchone()[0] == 0


def test_purchase_draft_retry_does_not_duplicate_and_key_cannot_change_payload(business):
    from services.action_executor import execute_action
    db, _ = business
    action = {"type": "create_purchase_order", "params": {"product_id": "SKU1", "quantity": 3}}
    first = asyncio.run(execute_action(action, request_key="purchase-1"))
    again = asyncio.run(execute_action(action, request_key="purchase-1"))
    assert first["result"]["order_id"] == again["result"]["order_id"]
    assert again["replayed"] is True
    assert db._get_conn().execute("SELECT COUNT(*),status FROM purchase_orders").fetchone() == (1, "draft")
    changed = asyncio.run(execute_action({**action, "params": {"product_id": "SKU1", "quantity": 9}}, request_key="purchase-1"))
    assert changed["ok"] is False


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_invalid_purchase_quantity_never_writes(business, quantity):
    from services.action_executor import execute_action
    result = asyncio.run(execute_action({"type": "create_purchase_order", "params": {"product_id": "SKU1", "quantity": quantity}}))
    assert result["ok"] is False
    assert business[0]._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0


def test_inventory_change_after_approval_submission_is_not_overwritten(business, monkeypatch):
    db, _ = business
    seed_inventory(db)
    with approval_client(business, monkeypatch) as client:
        result = client.post("/api/approval/actions/execute", json={"type": "update_inventory", "params": {"product_id": "SKU1", "quantity": 30}, "idempotency_key": "stale-inventory"}).json()
        db._get_conn().execute("UPDATE inventory SET quantity=7")
        db._get_conn().commit()
        response = client.post("/api/approval/approve", json={"request_id": result["data"]["approval_id"]}).json()
        assert response["data"]["status"] == "approved"
        assert response["data"]["execution"]["ok"] is False
        assert db._get_conn().execute("SELECT quantity FROM inventory").fetchone()[0] == 7


def test_multiwarehouse_update_requires_unambiguous_target(business):
    from services.supply_chain import supply_chain_db
    seed_inventory(business[0], "A")
    seed_inventory(business[0], "B", 40)
    with pytest.raises(ValueError):
        supply_chain_db.update_inventory("SKU1", 99)
    supply_chain_db.update_inventory("SKU1", 20, warehouse="A")
    assert business[0]._get_conn().execute("SELECT quantity FROM inventory WHERE warehouse='B'").fetchone()[0] == 40


def test_unfinished_receipt_never_reexecutes(business):
    from services.action_store import ActionStore
    store = ActionStore(business[0])
    assert store.claim("uncertain", {"type": "write"})[0]
    claimed, result = ActionStore(business[0]).claim("uncertain", {"type": "write"})
    assert not claimed and result["kind"] == "verification_required"


def test_missing_connector_credentials_never_produce_demo_records():
    from services.platform.base import PlatformConfig, PlatformUnavailableError
    from services.platform.tiktok import TikTokAdapter
    from services.platform.lazada import LazadaAdapter
    for cls in (TikTokAdapter, LazadaAdapter):
        adapter = cls(PlatformConfig(platform="test", access_token="not-a-real-token", shop_id="test"))
        assert asyncio.run(adapter.health_check())["connected"] is False
        with pytest.raises(PlatformUnavailableError):
            asyncio.run(adapter.get_orders())
        with pytest.raises(PlatformUnavailableError):
            asyncio.run(adapter.update_price("sku", 10))


def test_social_publish_has_no_fake_receipt_or_metrics(business):
    from services.social_publisher import SocialPublisher
    publisher = SocialPublisher()
    account = publisher.add_account("tiktok", "test")
    post = publisher.create_post(account, "post", "title", "body")
    result = publisher.publish_post(post)
    assert result["success"] is False
    row = business[0]._get_conn().execute("SELECT status,platform_post_id FROM published_content WHERE id=?", (post,)).fetchone()
    assert row == ("failed", None)
    assert publisher.fetch_metrics(post).get("error")


def test_order_stats_keep_currencies_separate_and_all_filter_works(business):
    db, _ = business
    db._get_conn().executemany("INSERT INTO orders(order_id,customer_id,currency,total_amount) VALUES (?,?,?,?)", [("US1","a","USD",20),("CN1","a","CNY",100)])
    db._get_conn().commit()
    app = FastAPI(); app.include_router(route_module("orders").router)
    with TestClient(app) as client:
        stats = client.get("/api/orders/stats/summary").json()["data"]
        assert stats["total_revenue"] is None
        assert stats["revenue_by_currency"] == {"CNY": 100, "USD": 20}
        assert client.get("/api/orders?status=all").json()["total"] == 2


def test_return_label_is_only_a_draft_and_validates_order(business):
    from services.tools import generate_return_label
    conn = business[0]._get_conn()
    conn.execute("INSERT INTO orders(order_id,customer_id,platform) VALUES ('order-1','customer','shopee')")
    conn.commit()
    missing = json.loads(generate_return_label("missing", "broken", "shopee"))
    assert missing.get("error")
    assert json.loads(generate_return_label("order-1", "broken", "amazon")).get("error")
    draft = json.loads(generate_return_label("order-1", "broken", "shopee"))
    assert draft["issued"] is False and draft["tracking_number"] is None and draft["return_address"] is None
