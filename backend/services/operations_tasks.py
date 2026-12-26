"""Durable operational tasks created from business exceptions.

Tasks intentionally describe the business work still required; they never imply
that a platform-side action has been performed.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from models.database import DatabaseManager


ACTIVE_STATUSES = {"open", "in_progress", "paused", "verification_required"}
ALL_STATUSES = ACTIVE_STATUSES | {"resolved", "ignored", "closed"}


class OperationsTaskStore:
    def __init__(self, db: DatabaseManager | None = None):
        self._mgr = db or DatabaseManager()
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self._mgr.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS operational_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dedupe_key TEXT NOT NULL,
                    category TEXT NOT NULL,
                    object_type TEXT NOT NULL,
                    object_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    evidence_json TEXT NOT NULL DEFAULT '{}',
                    recommended_action TEXT,
                    priority TEXT NOT NULL DEFAULT 'normal',
                    status TEXT NOT NULL DEFAULT 'open',
                    assignee TEXT,
                    due_at TEXT,
                    note TEXT,
                    resolution TEXT,
                    run_id TEXT,
                    first_detected_at TEXT NOT NULL,
                    last_detected_at TEXT NOT NULL,
                    resolved_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(operational_tasks)")}
            if "run_id" not in columns:
                conn.execute("ALTER TABLE operational_tasks ADD COLUMN run_id TEXT")
            conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_operational_tasks_active_dedupe
                ON operational_tasks(dedupe_key) WHERE status IN ('open', 'in_progress', 'paused', 'verification_required')
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_operational_tasks_status ON operational_tasks(status, priority, updated_at)")
            conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _row(row: sqlite3.Row | tuple, columns: list[str]) -> dict[str, Any]:
        item = dict(zip(columns, row))
        item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
        return item

    def upsert_exception(self, alert: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Create one active task per object/rule, or refresh its evidence."""
        category = str(alert.get("category") or "general")
        object_type = {"inventory": "inventory", "ad": "campaign", "comment": "comment"}.get(category, category)
        object_id = str(alert.get("object_id") or alert.get("sku") or alert.get("campaign_id") or alert.get("comment_id") or alert.get("detail") or "unknown")
        rule = str(alert.get("rule") or alert.get("title") or category)
        key = f"{category}:{object_type}:{object_id}:{rule}"
        now = self._now()
        evidence = json.dumps(alert.get("evidence") or {"metric": alert.get("metric"), "detail": alert.get("detail")}, ensure_ascii=False)
        with self._mgr.get_connection() as conn:
            try:
                cursor = conn.execute("""
                    INSERT INTO operational_tasks
                    (dedupe_key, category, object_type, object_id, title, reason, evidence_json, recommended_action, priority, status, first_detected_at, last_detected_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?)
                """, (key, category, object_type, object_id, alert.get("title") or "运营待办", alert.get("detail") or "检测到异常", evidence,
                      alert.get("recommended_action"), alert.get("priority") or alert.get("level") or "normal", now, now, now, now))
                created = cursor.rowcount == 1
            except sqlite3.IntegrityError:
                conn.execute("""
                    UPDATE operational_tasks SET title=?, reason=?, evidence_json=?, recommended_action=?, priority=?,
                    last_detected_at=?, updated_at=? WHERE dedupe_key=? AND status IN ('open', 'in_progress', 'paused', 'verification_required')
                """, (alert.get("title") or "运营待办", alert.get("detail") or "检测到异常", evidence,
                      alert.get("recommended_action"), alert.get("priority") or alert.get("level") or "normal", now, now, key))
                created = False
            row = conn.execute("SELECT * FROM operational_tasks WHERE dedupe_key=? AND status IN ('open', 'in_progress', 'paused', 'verification_required')", (key,)).fetchone()
            columns = [c[0] for c in conn.execute("SELECT * FROM operational_tasks LIMIT 0").description]
            conn.commit()
            return self._row(row, columns), created

    def reconcile(self, observed_keys: set[str]) -> int:
        """Close only still-open tasks that were generated by a scan and recovered."""
        now = self._now()
        with self._mgr.get_connection() as conn:
            rows = conn.execute("SELECT id, dedupe_key FROM operational_tasks WHERE status='open'").fetchall()
            recovered = [row[0] for row in rows if row[1] not in observed_keys]
            if recovered:
                conn.executemany("UPDATE operational_tasks SET status='resolved', resolution='异常已恢复（系统核验）', resolved_at=?, updated_at=? WHERE id=?", [(now, now, task_id) for task_id in recovered])
            conn.commit()
            return len(recovered)

    def link_run(self, task_id: int, run_id: str):
        with self._mgr.get_connection() as conn:
            conn.execute("UPDATE operational_tasks SET run_id=COALESCE(run_id,?) WHERE id=?", (run_id, task_id))
            conn.commit()

    def list(self, status: str = "active", assignee: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if status not in {"all", "active"} | ALL_STATUSES:
            raise ValueError("无效的任务状态")
        where, params = [], []
        if status == "active":
            where.append("status IN ('open', 'in_progress', 'paused', 'verification_required')")
        elif status != "all":
            where.append("status = ?"); params.append(status)
        if assignee:
            where.append("assignee = ?"); params.append(assignee)
        query = "SELECT * FROM operational_tasks" + (" WHERE " + " AND ".join(where) if where else "")
        query += " ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END, due_at IS NULL, due_at, updated_at DESC LIMIT ?"
        params.append(min(max(limit, 1), 200))
        with self._mgr.get_connection() as conn:
            cursor = conn.execute(query, params)
            return [self._row(row, [c[0] for c in cursor.description]) for row in cursor.fetchall()]

    def update(self, task_id: int, *, status: str | None = None, assignee: str | None = None, note: str | None = None,
               due_at: str | None = None, resolution: str | None = None) -> dict[str, Any]:
        if status is not None and status not in ALL_STATUSES:
            raise ValueError("无效的任务状态")
        fields, values = [], []
        for field, value in (("status", status), ("assignee", assignee), ("note", note), ("due_at", due_at), ("resolution", resolution)):
            if value is not None:
                fields.append(f"{field} = ?"); values.append(value)
        if not fields:
            raise ValueError("没有可更新的字段")
        now = self._now()
        if status in {"resolved", "ignored", "closed"}:
            fields.append("resolved_at = ?"); values.append(now)
        fields.append("updated_at = ?"); values.append(now); values.append(task_id)
        with self._mgr.get_connection() as conn:
            cursor = conn.execute(f"UPDATE operational_tasks SET {', '.join(fields)} WHERE id = ?", values)
            if cursor.rowcount != 1:
                raise ValueError("任务不存在")
            row_cursor = conn.execute("SELECT * FROM operational_tasks WHERE id=?", (task_id,))
            row = row_cursor.fetchone(); columns = [c[0] for c in row_cursor.description]
            conn.commit()
            return self._row(row, columns)


operations_task_store = OperationsTaskStore()
