"""Durable receipts for action requests. An uncertain request is never rerun silently."""
import hashlib
import json
import time

from models.database import DatabaseManager


class ActionStore:
    def __init__(self, db=None):
        self.db = db or DatabaseManager()
        self.db._get_conn().execute("""
            CREATE TABLE IF NOT EXISTS action_executions (
                request_key TEXT PRIMARY KEY,
                fingerprint TEXT NOT NULL,
                action_json TEXT NOT NULL,
                result_json TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        self.db._get_conn().commit()

    def claim(self, key: str, action: dict) -> tuple[bool, dict]:
        payload = json.dumps(action, sort_keys=True, ensure_ascii=False, allow_nan=False)
        fingerprint = hashlib.sha256(payload.encode()).hexdigest()
        now = time.time()
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO action_executions VALUES (?, ?, ?, NULL, ?, ?)",
                (key, fingerprint, payload, now, now),
            )
            conn.commit()
            if cursor.rowcount:
                return True, {}
            row = conn.execute(
                "SELECT fingerprint, result_json FROM action_executions WHERE request_key = ?", (key,)
            ).fetchone()
        if row[0] != fingerprint:
            raise ValueError("同一请求编号不能用于不同操作，请重新预览并提交")
        return False, json.loads(row[1]) if row[1] else {
            "ok": False, "kind": "verification_required", "status": "verification_required",
            "error": "该请求正在执行或结果尚未确认，请核对执行记录，不要重复提交",
        }

    def finish(self, key: str, result: dict):
        with self.db.get_connection() as conn:
            conn.execute(
                "UPDATE action_executions SET result_json = ?, updated_at = ? WHERE request_key = ?",
                (json.dumps(result, ensure_ascii=False, allow_nan=False), time.time(), key),
            )
            conn.commit()

    def get(self, key: str) -> dict | None:
        row = self.db._get_conn().execute(
            "SELECT result_json FROM action_executions WHERE request_key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        return json.loads(row[0]) if row[0] else {
            "ok": False, "kind": "verification_required", "status": "verification_required",
            "error": "执行结果尚未确认，请先核对业务记录",
        }
