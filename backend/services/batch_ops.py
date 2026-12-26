import json
import time
from loguru import logger
from models.database import database


VALID_OPERATION_TYPES = {"update", "delete", "export", "approve", "reply", "pause", "resume", "adjust_price"}
VALID_TARGET_TYPES = {"comments", "ads", "products", "orders", "inventory"}
VALID_STATUSES = {"pending", "processing", "completed", "failed", "partial"}


class BatchOperations:

    def __init__(self):
        self._ensure_table()

    def _ensure_table(self):
        conn = database._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS batch_operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                operation_type TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_ids TEXT NOT NULL,
                params TEXT DEFAULT '{}',
                status TEXT DEFAULT 'pending',
                total_items INTEGER DEFAULT 0,
                processed_items INTEGER DEFAULT 0,
                failed_items INTEGER DEFAULT 0,
                results TEXT DEFAULT '[]',
                created_at REAL NOT NULL,
                completed_at REAL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_batch_ops_user ON batch_operations(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_batch_ops_status ON batch_operations(status)")
        conn.commit()
        logger.info("BatchOperations table ensured")

    def create_batch(self, user_id: str, operation_type: str, target_type: str,
                     target_ids: list, params: dict = None) -> int:
        if operation_type not in VALID_OPERATION_TYPES:
            raise ValueError(f"Invalid operation_type: {operation_type}. Must be one of {VALID_OPERATION_TYPES}")
        if target_type not in VALID_TARGET_TYPES:
            raise ValueError(f"Invalid target_type: {target_type}. Must be one of {VALID_TARGET_TYPES}")

        conn = database._get_conn()
        now = time.time()
        ids_json = json.dumps(target_ids)
        params_json = json.dumps(params or {})

        cursor = conn.execute(
            """INSERT INTO batch_operations
               (user_id, operation_type, target_type, target_ids, params, status, total_items, processed_items, failed_items, results, created_at, completed_at)
               VALUES (?, ?, ?, ?, ?, 'pending', ?, 0, 0, '[]', ?, NULL)""",
            (user_id, operation_type, target_type, ids_json, params_json, len(target_ids), now)
        )
        conn.commit()
        logger.info(f"Created batch operation {cursor.lastrowid}: {operation_type} on {target_type} for user {user_id}")
        return cursor.lastrowid

    def execute_batch(self, batch_id: int) -> dict:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, operation_type, target_type, target_ids, params, status, total_items FROM batch_operations WHERE id = ?",
            (batch_id,)
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"Batch operation {batch_id} not found")

        current_status = row[5]
        if current_status not in ("pending",):
            raise ValueError(f"Batch operation {batch_id} is not pending (status: {current_status})")

        operation_type = row[1]
        target_type = row[2]
        target_ids = json.loads(row[3])
        params = json.loads(row[4])

        conn.execute(
            "UPDATE batch_operations SET status = 'processing' WHERE id = ?",
            (batch_id,)
        )
        conn.commit()

        results = []
        processed = 0
        failed = 0

        for target_id in target_ids:
            try:
                success = self._apply_operation(operation_type, target_type, target_id, params)
                results.append({"target_id": target_id, "success": success, "error": None})
                if success:
                    processed += 1
                else:
                    failed += 1
            except Exception as e:
                results.append({"target_id": target_id, "success": False, "error": str(e)})
                failed += 1
                logger.warning(f"Batch {batch_id}: operation failed for target {target_id}: {e}")

            conn.execute(
                "UPDATE batch_operations SET processed_items = ?, failed_items = ? WHERE id = ?",
                (processed, failed, batch_id)
            )
            conn.commit()

        total = len(target_ids)
        if failed == 0:
            final_status = "completed"
        elif processed == 0:
            final_status = "failed"
        else:
            final_status = "partial"

        now = time.time()
        conn.execute(
            "UPDATE batch_operations SET status = ?, results = ?, completed_at = ? WHERE id = ?",
            (final_status, json.dumps(results), now, batch_id)
        )
        conn.commit()

        logger.info(f"Batch {batch_id} completed: status={final_status}, processed={processed}, failed={failed}")
        return {
            "batch_id": batch_id,
            "status": final_status,
            "processed": processed,
            "failed": failed,
        }

    def _apply_operation(self, operation_type: str, target_type: str, target_id: str, params: dict) -> bool:
        conn = database._get_conn()

        if operation_type == "reply" and target_type == "comments":
            cursor = conn.execute("SELECT id FROM comments WHERE id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            reply_text = params.get("reply_text", "Thank you for your feedback!")
            conn.execute(
                "UPDATE comments SET reply_draft = ?, replied = 1 WHERE id = ?",
                (reply_text, target_id)
            )
            conn.commit()
            return True

        elif operation_type == "pause" and target_type == "ads":
            cursor = conn.execute("SELECT campaign_id FROM ad_campaigns WHERE campaign_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            conn.execute(
                "UPDATE ad_campaigns SET status = 'paused' WHERE campaign_id = ?",
                (target_id,)
            )
            conn.commit()
            return True

        elif operation_type == "resume" and target_type == "ads":
            cursor = conn.execute("SELECT campaign_id FROM ad_campaigns WHERE campaign_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            conn.execute(
                "UPDATE ad_campaigns SET status = 'active' WHERE campaign_id = ?",
                (target_id,)
            )
            conn.commit()
            return True

        elif operation_type == "adjust_price" and target_type == "ads":
            cursor = conn.execute("SELECT campaign_id FROM ad_campaigns WHERE campaign_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            new_budget = params.get("budget")
            if new_budget is not None:
                conn.execute(
                    "UPDATE ad_campaigns SET budget = ? WHERE campaign_id = ?",
                    (new_budget, target_id)
                )
                conn.commit()
            return True

        elif operation_type == "update" and target_type == "products":
            cursor = conn.execute("SELECT product_id FROM products WHERE product_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            updates = []
            values = []
            for field in ("name", "price", "cost", "category"):
                if field in params:
                    updates.append(f"{field} = ?")
                    values.append(params[field])
            if updates:
                values.append(target_id)
                conn.execute(
                    f"UPDATE products SET {', '.join(updates)} WHERE product_id = ?",
                    values
                )
                conn.commit()
            return True

        elif operation_type == "delete" and target_type == "products":
            cursor = conn.execute("SELECT product_id FROM products WHERE product_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            conn.execute("DELETE FROM products WHERE product_id = ?", (target_id,))
            conn.commit()
            return True

        elif operation_type == "approve" and target_type == "orders":
            cursor = conn.execute("SELECT order_id FROM purchase_orders WHERE order_id = ?", (target_id,))
            if not cursor.fetchone():
                return False
            conn.execute(
                "UPDATE purchase_orders SET status = 'approved' WHERE order_id = ?",
                (target_id,)
            )
            conn.commit()
            return True

        elif operation_type == "export":
            return True

        else:
            logger.warning(f"Unsupported operation: {operation_type} on {target_type}")
            return False

    def get_batch_status(self, batch_id: int) -> dict:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, user_id, operation_type, target_type, target_ids, params, status, total_items, processed_items, failed_items, results, created_at, completed_at "
            "FROM batch_operations WHERE id = ?",
            (batch_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "user_id": row[1],
            "operation_type": row[2],
            "target_type": row[3],
            "target_ids": json.loads(row[4]),
            "params": json.loads(row[5]),
            "status": row[6],
            "total_items": row[7],
            "processed_items": row[8],
            "failed_items": row[9],
            "results": json.loads(row[10]),
            "created_at": row[11],
            "completed_at": row[12],
        }

    def list_batches(self, user_id: str = None, status: str = None, limit: int = 20) -> list[dict]:
        conn = database._get_conn()
        query = "SELECT id, user_id, operation_type, target_type, status, total_items, processed_items, failed_items, created_at, completed_at FROM batch_operations WHERE 1=1"
        params = []

        if user_id:
            query += " AND user_id = ?"
            params.append(user_id)
        if status:
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row[0],
                "user_id": row[1],
                "operation_type": row[2],
                "target_type": row[3],
                "status": row[4],
                "total_items": row[5],
                "processed_items": row[6],
                "failed_items": row[7],
                "created_at": row[8],
                "completed_at": row[9],
            })
        return results

    def cancel_batch(self, batch_id: int) -> bool:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT status FROM batch_operations WHERE id = ?",
            (batch_id,)
        )
        row = cursor.fetchone()
        if not row:
            return False
        if row[0] != "pending":
            return False
        conn.execute(
            "UPDATE batch_operations SET status = 'failed', completed_at = ? WHERE id = ?",
            (time.time(), batch_id)
        )
        conn.commit()
        logger.info(f"Batch {batch_id} cancelled")
        return True


batch_operations = BatchOperations()
