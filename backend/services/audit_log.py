import hmac
import json
import time
import csv
import io
from functools import wraps
from loguru import logger
from models.database import database
from services.notify import notification_manager

AUDIT_SECRET = "crossborder_audit_2026"

VALID_ACTIONS = {
    'create', 'update', 'delete', 'approve', 'reject', 'export',
    'login', 'config_change', 'refund_approve', 'price_change',
    'ad_budget_change', 'knowledge_update', 'listing_update', 'order_status_change'
}

VALID_SEVERITIES = {'info', 'warning', 'critical'}
VALID_CATEGORIES = {'financial', 'data', 'access', 'config', 'compliance', 'general'}

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT DEFAULT 'default',
    user_id TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    old_value TEXT,
    new_value TEXT,
    metadata TEXT DEFAULT '{}',
    ip_address TEXT,
    user_agent TEXT,
    severity TEXT DEFAULT 'info',
    category TEXT DEFAULT 'general',
    timestamp REAL NOT NULL,
    signature TEXT
)
"""

CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_audit_logs_query ON audit_logs(tenant_id, resource_type, action, timestamp)
"""


def _generate_signature(action: str, resource_type: str, resource_id: str, timestamp: float) -> str:
    message = f"{action}{resource_type}{resource_id or ''}{timestamp}"
    return hmac.new(
        AUDIT_SECRET.encode("utf-8"),
        message.encode("utf-8"),
        "sha256"
    ).hexdigest()


class AuditLogger:

    def __init__(self):
        self._init_table()

    def _init_table(self):
        conn = database._get_conn()
        conn.execute(CREATE_TABLE_SQL)
        conn.execute(CREATE_INDEX_SQL)
        conn.commit()
        logger.info("AuditLogger initialized with audit_logs table and index")

    def log(
        self,
        action: str,
        resource_type: str,
        resource_id: str = None,
        old_value: str = None,
        new_value: str = None,
        user_id: str = None,
        tenant_id: str = 'default',
        metadata: dict = None,
        severity: str = 'info',
        category: str = 'general',
        ip_address: str = None,
        user_agent: str = None,
    ) -> int:
        if action not in VALID_ACTIONS:
            raise ValueError(f"Invalid action: {action}. Must be one of {VALID_ACTIONS}")
        if severity not in VALID_SEVERITIES:
            raise ValueError(f"Invalid severity: {severity}. Must be one of {VALID_SEVERITIES}")
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}. Must be one of {VALID_CATEGORIES}")

        timestamp = time.time()
        signature = _generate_signature(action, resource_type, resource_id, timestamp)
        metadata_json = json.dumps(metadata) if metadata else '{}'

        conn = database._get_conn()
        cursor = conn.execute(
            """INSERT INTO audit_logs
               (tenant_id, user_id, action, resource_type, resource_id, old_value, new_value,
                metadata, ip_address, user_agent, severity, category, timestamp, signature)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tenant_id, user_id, action, resource_type, resource_id,
                old_value, new_value, metadata_json, ip_address, user_agent,
                severity, category, timestamp, signature
            )
        )
        conn.commit()
        log_id = cursor.lastrowid

        logger.info(f"Audit log: {action} on {resource_type}/{resource_id} by {user_id} [{severity}]")

        if severity == 'critical':
            try:
                notification_manager.send_notification(
                    title=f"Critical Audit Event: {action}",
                    message=f"Action: {action}\nResource: {resource_type}/{resource_id}\nUser: {user_id}\nCategory: {category}",
                    priority='critical'
                )
            except Exception as e:
                logger.error(f"Failed to send critical audit notification: {e}")

        return log_id

    def query(self, filters: dict = None, limit: int = 50, offset: int = 0) -> list[dict]:
        conn = database._get_conn()
        conditions = []
        params = []

        if filters:
            if 'tenant_id' in filters:
                conditions.append("tenant_id = ?")
                params.append(filters['tenant_id'])
            if 'user_id' in filters:
                conditions.append("user_id = ?")
                params.append(filters['user_id'])
            if 'action' in filters:
                conditions.append("action = ?")
                params.append(filters['action'])
            if 'resource_type' in filters:
                conditions.append("resource_type = ?")
                params.append(filters['resource_type'])
            if 'resource_id' in filters:
                conditions.append("resource_id = ?")
                params.append(filters['resource_id'])
            if 'severity' in filters:
                conditions.append("severity = ?")
                params.append(filters['severity'])
            if 'category' in filters:
                conditions.append("category = ?")
                params.append(filters['category'])
            if 'start_time' in filters:
                conditions.append("timestamp >= ?")
                params.append(filters['start_time'])
            if 'end_time' in filters:
                conditions.append("timestamp <= ?")
                params.append(filters['end_time'])

        where_clause = " AND ".join(conditions) if conditions else "1=1"
        sql = f"SELECT * FROM audit_logs WHERE {where_clause} ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor = conn.execute(sql, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_resource_history(self, resource_type: str, resource_id: str) -> list[dict]:
        return self.query(
            filters={"resource_type": resource_type, "resource_id": resource_id},
            limit=1000,
            offset=0
        )

    def get_user_activity(self, user_id: str, days: int = 30) -> list[dict]:
        cutoff = time.time() - (days * 86400)
        return self.query(
            filters={"user_id": user_id, "start_time": cutoff},
            limit=1000,
            offset=0
        )

    def get_critical_events(self, days: int = 7) -> list[dict]:
        cutoff = time.time() - (days * 86400)
        return self.query(
            filters={"severity": "critical", "start_time": cutoff},
            limit=1000,
            offset=0
        )

    def verify_integrity(self, log_id: int) -> bool:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT action, resource_type, resource_id, timestamp, signature FROM audit_logs WHERE id = ?",
            (log_id,)
        )
        row = cursor.fetchone()
        if not row:
            return False
        action, resource_type, resource_id, timestamp, stored_signature = row
        expected_signature = _generate_signature(action, resource_type, resource_id, timestamp)
        return hmac.compare_digest(stored_signature, expected_signature)

    def export_audit_logs(self, format: str = 'json', filters: dict = None) -> str:
        logs = self.query(filters=filters, limit=100000, offset=0)
        if format == 'csv':
            output = io.StringIO()
            if logs:
                writer = csv.DictWriter(output, fieldnames=logs[0].keys())
                writer.writeheader()
                writer.writerows(logs)
            return output.getvalue()
        return json.dumps(logs, ensure_ascii=False, default=str)

    def generate_compliance_report(self, days: int = 30) -> dict:
        cutoff = time.time() - (days * 86400)
        base_filters = {"start_time": cutoff}

        all_logs = self.query(filters=base_filters, limit=100000, offset=0)

        by_category = {}
        by_severity = {}
        financial_approvals = []
        data_access_events = []
        config_changes = []

        user_delete_counts = {}

        for log in all_logs:
            cat = log.get("category", "general")
            by_category[cat] = by_category.get(cat, 0) + 1

            sev = log.get("severity", "info")
            by_severity[sev] = by_severity.get(sev, 0) + 1

            if cat == "financial" and log.get("action") in ("approve", "refund_approve"):
                financial_approvals.append(log)

            if cat == "data" and log.get("action") in ("export", "login"):
                data_access_events.append(log)

            if cat == "config" and log.get("action") == "config_change":
                config_changes.append(log)

            if log.get("action") == "delete":
                uid = log.get("user_id", "unknown")
                user_delete_counts[uid] = user_delete_counts.get(uid, 0) + 1

        suspicious_patterns = []
        for uid, count in user_delete_counts.items():
            if count >= 3:
                suspicious_patterns.append({
                    "user_id": uid,
                    "delete_count": count,
                    "pattern": "multiple_deletes"
                })

        return {
            "period_days": days,
            "total_events": len(all_logs),
            "events_by_category": by_category,
            "events_by_severity": by_severity,
            "financial_approvals": financial_approvals,
            "data_access_events": data_access_events,
            "config_changes": config_changes,
            "suspicious_patterns": suspicious_patterns,
            "generated_at": time.time()
        }

    def cleanup(self, days: int = 365):
        cutoff = time.time() - (days * 86400)
        conn = database._get_conn()
        cursor = conn.execute(
            "DELETE FROM audit_logs WHERE timestamp < ? AND severity != 'critical'",
            (cutoff,)
        )
        conn.commit()
        deleted_count = cursor.rowcount
        logger.info(f"Audit cleanup: removed {deleted_count} logs older than {days} days (kept critical)")
        return deleted_count


audit_logger = AuditLogger()


def audit_action(action: str, resource_type: str, severity: str = 'info', category: str = 'general'):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)
            try:
                resource_id = None
                if isinstance(result, dict):
                    resource_id = result.get("id") or result.get("resource_id")
                elif hasattr(result, "id"):
                    resource_id = str(result.id)

                audit_logger.log(
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    severity=severity,
                    category=category,
                )
            except Exception as e:
                logger.error(f"Audit decorator logging failed: {e}")
            return result
        return wrapper
    return decorator
