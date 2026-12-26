from typing import Optional
from datetime import datetime
from loguru import logger
from models.database import DatabaseManager


class SupplyChainDB:

    def __init__(self):
        self._mgr = DatabaseManager()
        self._ensure_purchase_order_columns()

    def _ensure_purchase_order_columns(self):
        """Add lifecycle fields without requiring a destructive database migration."""
        with self._mgr.get_connection() as conn:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(purchase_orders)").fetchall()}
            for name, definition in {
                "warehouse": "TEXT DEFAULT ''",
                "received_quantity": "INTEGER NOT NULL DEFAULT 0",
                "updated_at": "TEXT",
                "submitted_at": "TEXT",
                "confirmed_at": "TEXT",
                "shipped_at": "TEXT",
                "received_at": "TEXT",
                "cancel_reason": "TEXT",
            }.items():
                if name not in columns:
                    conn.execute(f"ALTER TABLE purchase_orders ADD COLUMN {name} {definition}")
            conn.commit()

    def add_inventory(self, product_id: str, product_name: str, quantity: int, warehouse: str = "", reorder_point: int = 10):
        with self._mgr.get_connection() as conn:
            conn.execute(
                "INSERT INTO inventory (product_id, product_name, quantity, warehouse, reorder_point) VALUES (?, ?, ?, ?, ?)",
                (product_id, product_name, quantity, warehouse, reorder_point),
            )
            conn.commit()

    def update_inventory(self, product_id: str, quantity: int, **kwargs):
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            raise ValueError("库存数量必须为非负整数")
        with self._mgr.get_connection() as conn:
            query = "SELECT id, quantity, reorder_point FROM inventory WHERE product_id = ?"
            args = [product_id]
            if kwargs.get("warehouse") is not None:
                query += " AND COALESCE(warehouse, '') = ?"
                args.append(kwargs["warehouse"])
            rows = conn.execute(query, args).fetchall()
            if len(rows) != 1:
                raise ValueError("未找到唯一库存记录，请指定正确商品和仓库")
            row_id, old_quantity, old_point = rows[0]
            reorder_point = kwargs.get("reorder_point", old_point)
            if isinstance(reorder_point, bool) or not isinstance(reorder_point, int) or reorder_point < 0:
                raise ValueError("安全库存必须为非负整数")
            expected = kwargs.get("expected_quantity", old_quantity)
            status = "out_of_stock" if quantity == 0 else "low_stock" if quantity <= reorder_point else "ok"
            cursor = conn.execute(
                "UPDATE inventory SET quantity = ?, reorder_point = ?, status = ?, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = ? AND quantity = ?",
                (quantity, reorder_point, status, row_id, expected),
            )
            if cursor.rowcount != 1:
                raise ValueError("库存已发生变化，请重新核对并提交新的调整")
            conn.commit()

    def get_low_stock_alerts(self) -> list[dict]:
        with self._mgr.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM inventory WHERE quantity <= reorder_point ORDER BY quantity ASC"
            )
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_inventory(self, limit: int = 50) -> list[dict]:
        with self._mgr.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM inventory ORDER BY updated_at DESC LIMIT ?", (limit,))
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def add_forecast(self, product_id: str, forecast_date: str, predicted_sales: int, confidence: float = 0.8):
        with self._mgr.get_connection() as conn:
            conn.execute(
                "INSERT INTO sales_forecast (product_id, forecast_date, predicted_sales, confidence) VALUES (?, ?, ?, ?)",
                (product_id, forecast_date, predicted_sales, confidence),
            )
            conn.commit()

    def get_forecasts(self, product_id: str = "", limit: int = 30) -> list[dict]:
        with self._mgr.get_connection() as conn:
            query = "SELECT * FROM sales_forecast WHERE 1=1"
            params = []
            if product_id:
                query += " AND product_id = ?"
                params.append(product_id)
            query += " ORDER BY forecast_date ASC LIMIT ?"
            params.append(limit)
            cursor = conn.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def create_purchase_order(self, product_id: str, product_name: str, quantity: int, supplier: str = "", unit_cost: float = 0, warehouse: str = "") -> str:
        import uuid
        order_id = f"PO-{uuid.uuid4().hex[:6].upper()}"
        import math
        if not product_id.strip() or isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("采购商品和数量无效")
        if not math.isfinite(unit_cost) or unit_cost < 0:
            raise ValueError("采购单价无效")
        total_cost = quantity * unit_cost
        with self._mgr.get_connection() as conn:
            conn.execute(
                "INSERT INTO purchase_orders (order_id, product_id, product_name, quantity, supplier, unit_cost, total_cost, warehouse, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', CURRENT_TIMESTAMP)",
                (order_id, product_id, product_name, quantity, supplier, unit_cost, total_cost, warehouse),
            )
            conn.commit()
        return order_id

    def transition_purchase_order(self, order_id: str, target_status: str, cancel_reason: str = "") -> dict:
        transitions = {
            "draft": {"submitted", "cancelled"},
            "submitted": {"confirmed", "cancelled"},
            "confirmed": {"in_transit", "cancelled"},
            "in_transit": {"partially_received", "received", "cancelled"},
            "partially_received": {"partially_received", "received", "cancelled"},
        }
        with self._mgr.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM purchase_orders WHERE order_id=?", (order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("采购单不存在")
            columns = [desc[0] for desc in cursor.description]
            po = dict(zip(columns, row))
            current = po.get("status")
            if target_status not in transitions.get(current, set()):
                raise ValueError(f"采购单当前为 {current}，不能变更为 {target_status}")
            field = {"submitted": "submitted_at", "confirmed": "confirmed_at", "in_transit": "shipped_at"}.get(target_status)
            sets, values = ["status=?", "updated_at=CURRENT_TIMESTAMP"], [target_status]
            if field:
                sets.append(f"{field}=CURRENT_TIMESTAMP")
            if target_status == "cancelled":
                if not cancel_reason.strip():
                    raise ValueError("取消采购单必须填写原因")
                sets.append("cancel_reason=?"); values.append(cancel_reason.strip())
            conn.execute(f"UPDATE purchase_orders SET {', '.join(sets)} WHERE order_id=?", [*values, order_id])
            conn.commit()
        return self.get_purchase_order(order_id)

    def receive_purchase_order(self, order_id: str, received_quantity: int, warehouse: str | None = None) -> dict:
        if isinstance(received_quantity, bool) or not isinstance(received_quantity, int) or received_quantity <= 0:
            raise ValueError("实收数量必须为正整数")
        with self._mgr.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM purchase_orders WHERE order_id=?", (order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("采购单不存在")
            columns = [desc[0] for desc in cursor.description]
            po = dict(zip(columns, row))
            if po["status"] not in {"in_transit", "partially_received"}:
                raise ValueError("只有在途或部分到货采购单可登记收货")
            previous = int(po.get("received_quantity") or 0)
            if previous + received_quantity > int(po["quantity"]):
                raise ValueError("实收数量超过采购数量")
            target_warehouse = warehouse if warehouse is not None else (po.get("warehouse") or "")
            inv = conn.execute("SELECT id, quantity, reorder_point FROM inventory WHERE product_id=? AND COALESCE(warehouse, '')=?", (po["product_id"], target_warehouse)).fetchone()
            if not inv:
                raise ValueError("未找到目标仓库库存，请先建立该商品的仓库库存记录")
            new_qty = int(inv[1] or 0) + received_quantity
            new_status = "low_stock" if new_qty <= int(inv[2] or 0) else "ok"
            new_received = previous + received_quantity
            next_status = "received" if new_received == int(po["quantity"]) else "partially_received"
            conn.execute("UPDATE inventory SET quantity=?, status=?, last_restocked=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_qty, new_status, inv[0]))
            conn.execute("UPDATE purchase_orders SET received_quantity=?, warehouse=?, status=?, received_at=CASE WHEN ?='received' THEN CURRENT_TIMESTAMP ELSE received_at END, updated_at=CURRENT_TIMESTAMP WHERE order_id=?", (new_received, target_warehouse, next_status, next_status, order_id))
            conn.commit()
        return self.get_purchase_order(order_id)

    def get_purchase_order(self, order_id: str) -> dict:
        with self._mgr.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM purchase_orders WHERE order_id=?", (order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("采购单不存在")
            return dict(zip([desc[0] for desc in cursor.description], row))

    def get_purchase_orders(self, status: str = "all", limit: int = 50) -> list[dict]:
        with self._mgr.get_connection() as conn:
            query = "SELECT * FROM purchase_orders WHERE 1=1"
            params = []
            if status != "all":
                query += " AND status = ?"
                params.append(status)
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            cursor = conn.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_stats(self) -> dict:
        from utils.cache import stats_cache
        cached = stats_cache.get("supply_stats")
        if cached:
            return cached
        with self._mgr.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM inventory WHERE quantity <= reorder_point")
            low_stock = cursor.fetchone()[0]
            cursor = conn.execute("SELECT COUNT(*) FROM inventory")
            total_items = cursor.fetchone()[0]
            cursor = conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('draft', 'submitted', 'confirmed', 'in_transit', 'partially_received')")
            pending_orders = cursor.fetchone()[0]
            cursor = conn.execute("SELECT COUNT(*) FROM suppliers")
            total_suppliers = cursor.fetchone()[0]
            cursor = conn.execute("SELECT COALESCE(SUM(predicted_sales), 0) FROM sales_forecast")
            total_forecast_value = cursor.fetchone()[0] or 0
        result = {
            "total_inventory_items": total_items,
            "low_stock_count": low_stock,
            "pending_orders": pending_orders,
            "total_forecast_value": total_forecast_value,
            "total_suppliers": total_suppliers,
            # Legacy camelCase aliases for older clients
            "lowStockItems": low_stock,
            "totalInventoryItems": total_items,
            "pendingOrders": pending_orders,
            "totalSuppliers": total_suppliers,
        }
        stats_cache.set("supply_stats", result, ttl=30)
        return result


supply_chain_db = SupplyChainDB()
