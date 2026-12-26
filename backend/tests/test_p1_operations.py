import pytest

from services.operations_tasks import OperationsTaskStore
from services.supply_chain import SupplyChainDB


@pytest.fixture
def business():
    from models.database import DatabaseManager
    db = DatabaseManager()
    conn = db._get_conn()
    for table in ("operational_tasks", "inventory", "purchase_orders"):
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    return (db,)


def test_same_exception_refreshes_one_active_task(business):
    store = OperationsTaskStore(business[0])
    alert = {
        "category": "inventory", "title": "低库存预警", "detail": "SKU-1 库存 2",
        "object_id": "SKU-1:WH-A", "rule": "quantity_below_reorder_point",
        "evidence": {"quantity": 2},
    }
    first, created = store.upsert_exception(alert)
    second, created_again = store.upsert_exception({**alert, "detail": "SKU-1 库存 1", "evidence": {"quantity": 1}})
    assert created is True and created_again is False
    assert first["id"] == second["id"]
    assert store.list("active")[0]["evidence"]["quantity"] == 1


def test_task_update_and_recovery_are_persistent(business):
    store = OperationsTaskStore(business[0])
    task, _ = store.upsert_exception({"category": "ad", "title": "ROAS 低", "detail": "CAM-1", "object_id": "CAM-1", "rule": "roas"})
    updated = store.update(task["id"], status="in_progress", assignee="operator", note="正在核对归因")
    assert updated["status"] == "in_progress" and updated["assignee"] == "operator"
    # Claimed tasks are not silently closed by a later scan: a human must resolve them.
    assert store.reconcile(set()) == 0
    assert store.update(task["id"], status="resolved", resolution="已处理")["resolved_at"]


def test_purchase_order_receiving_updates_only_target_warehouse(business):
    db = SupplyChainDB()
    db.add_inventory("SKU-1", "产品", 2, "A", 5)
    db.add_inventory("SKU-1", "产品", 20, "B", 5)
    order_id = db.create_purchase_order("SKU-1", "产品", 10, warehouse="A")
    db.transition_purchase_order(order_id, "submitted")
    db.transition_purchase_order(order_id, "confirmed")
    db.transition_purchase_order(order_id, "in_transit")
    partial = db.receive_purchase_order(order_id, 4)
    assert partial["status"] == "partially_received" and partial["received_quantity"] == 4
    inventory = {(item["warehouse"], item["quantity"]) for item in db.get_inventory()}
    assert ("A", 6) in inventory and ("B", 20) in inventory
    done = db.receive_purchase_order(order_id, 6)
    assert done["status"] == "received" and done["received_quantity"] == 10


def test_purchase_order_cannot_receive_more_than_ordered(business):
    db = SupplyChainDB()
    db.add_inventory("SKU-2", "产品2", 0, "A", 5)
    order_id = db.create_purchase_order("SKU-2", "产品2", 2, warehouse="A")
    for status in ("submitted", "confirmed", "in_transit"):
        db.transition_purchase_order(order_id, status)
    try:
        db.receive_purchase_order(order_id, 3)
        assert False, "expected quantity validation"
    except ValueError as exc:
        assert "超过采购数量" in str(exc)
