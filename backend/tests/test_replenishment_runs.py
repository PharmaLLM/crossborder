import asyncio

import pytest

from services.run_store import RunStore
from services.run_worker import RunWorker


@pytest.fixture
def business(monkeypatch):
    from models.database import DatabaseManager
    from services.supply_chain import SupplyChainDB
    from services import supply_chain
    db = DatabaseManager()
    service = SupplyChainDB()
    monkeypatch.setattr(supply_chain, "supply_chain_db", service)
    conn = db._get_conn()
    for table in ("inventory", "orders", "purchase_orders", "products"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("INSERT INTO inventory(product_id,product_name,quantity,reorder_point,warehouse) VALUES ('SKU1','test',3,10,'A')")
    conn.commit()
    return db, service, RunStore(db.db_path)


def start(business, context=None):
    import uuid
    _, _, store = business
    item = store.create(owner="operator", session_id="session", mode="replenishment", prompt="补货",
                        context=context or {"product_id": "SKU1"}, request_key=uuid.uuid4().hex)
    worker = RunWorker(store)
    asyncio.run(worker.execute_once())
    return store.get(item["id"]), worker


def test_proposal_has_honest_missing_data_and_no_early_write(business):
    db, _, _ = business
    item, _ = start(business)
    assert item["status"] == "waiting_approval"
    row = item["result"]["items"][0]
    assert row["daily_sales"] is None
    assert row["estimated_cost"] is None
    assert row["quantity"] == 17
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0


def test_approved_draft_is_verified_in_correct_warehouse_and_created_once(business):
    db, service, store = business
    item, worker = start(business)
    store.approve(item["id"], "operator")
    asyncio.run(worker.execute_once())
    actual = store.get(item["id"])
    assert actual["status"] == "completed"
    order = service.get_purchase_order(actual["result"]["orders"][0]["order_id"])
    assert (order["warehouse"], order["quantity"], order["status"]) == ("A", 17, "draft")
    assert actual["result"]["orders"][0]["verified"]
    assert not asyncio.run(worker.execute_once())
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 1


def test_inventory_change_after_approval_blocks_outdated_proposal(business):
    db, _, store = business
    item, worker = start(business)
    db._get_conn().execute("UPDATE inventory SET quantity=5 WHERE product_id='SKU1'")
    db._get_conn().commit()
    store.approve(item["id"], "operator")
    asyncio.run(worker.execute_once())
    assert store.get(item["id"])["status"] == "failed"
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0


def test_rejection_creates_no_purchase(business):
    db, _, store = business
    item, worker = start(business)
    store.approve(item["id"], "operator", approved=False)
    assert store.get(item["id"])["status"] == "cancelled"
    assert not asyncio.run(worker.execute_once())
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0


def test_in_transit_units_reduce_recommendation(business):
    _, service, _ = business
    order_id = service.create_purchase_order("SKU1", "test", 5, warehouse="A")
    service.transition_purchase_order(order_id, "submitted")
    service.transition_purchase_order(order_id, "confirmed")
    item, _ = start(business)
    assert item["result"]["items"][0]["quantity"] == 12


def test_store_scoped_request_is_rejected_when_schema_cannot_isolate_store(business):
    item, _ = start(business, {"store_id": "other-store"})
    assert item["status"] == "failed"
    assert "店铺隔离" in item["error"]


def test_cost_change_after_approval_blocks_outdated_proposal(business):
    db, _, store = business
    item, worker = start(business)
    db._get_conn().execute("INSERT INTO products(product_id,name,cost) VALUES ('SKU1','test',9)")
    db._get_conn().commit()
    store.approve(item["id"], "operator")
    asyncio.run(worker.execute_once())
    assert store.get(item["id"])["status"] == "failed"
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0


def test_legacy_reorder_workflow_reuses_evidence_and_verified_drafts(business, monkeypatch):
    from services.workflow_engine import WorkflowEngine
    from services import workflow_handlers
    engine = WorkflowEngine()
    monkeypatch.setattr(workflow_handlers, "workflow_engine", engine)
    workflow_handlers.register_workflow_handlers()
    item = asyncio.run(engine.execute_workflow("low_stock_reorder", context={"product_id": "SKU1"}))
    assert item.status.value == "waiting_approval"
    assert item.context["replenishment_proposal"]["items"][0]["daily_sales"] is None
    assert business[0]._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0
    approved = asyncio.run(engine.approve_step(item.id, "create_reorder"))
    assert approved["execution_status"] == "completed"
    assert item.steps[-1].result["orders"][0]["verified"]
    order = business[1].get_purchase_order(item.steps[-1].result["created_orders"][0])
    assert order["warehouse"] == "A"


def test_repeated_inventory_scan_links_one_unapproved_run(business, monkeypatch):
    from services import proactive, run_worker
    from services.operations_tasks import OperationsTaskStore
    from services import operations_tasks
    db, _, store = business
    tasks = OperationsTaskStore(db)
    db._get_conn().execute("DELETE FROM operational_tasks")
    db._get_conn().commit()
    monkeypatch.setattr(operations_tasks, "operations_task_store", tasks)
    worker = RunWorker(store)
    monkeypatch.setattr(worker, "start", lambda: None)
    monkeypatch.setattr(run_worker, "get_worker", lambda: worker)
    monkeypatch.setattr(proactive, "broadcast_alerts", lambda alerts: asyncio.sleep(0))
    alert = {"category": "inventory", "object_id": "SKU1:A", "rule": "low-stock", "title": "库存不足",
             "evidence": {"product_id": "SKU1", "warehouse": "A"}}
    async def scan():
        return [alert]
    monkeypatch.setattr(proactive, "scan_once", scan)
    asyncio.run(proactive.proactive_scan_handler())
    asyncio.run(proactive.proactive_scan_handler())
    runs = store.list("local_user")
    assert len(runs) == 1
    assert tasks.list()[0]["run_id"] == runs[0]["id"]
    asyncio.run(worker.execute_once())
    assert store.get(runs[0]["id"])["status"] == "waiting_approval"
    assert db._get_conn().execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0] == 0
