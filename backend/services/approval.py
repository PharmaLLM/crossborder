import asyncio
import time
import uuid
import json
from enum import Enum
from dataclasses import asdict, dataclass, field
from typing import Callable
from loguru import logger


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    AUTO_APPROVED = "auto_approved"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ApprovalRequest:
    id: str
    agent: str
    action_type: str
    description: str
    params: dict = field(default_factory=dict)
    risk_level: RiskLevel = RiskLevel.LOW
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: float = field(default_factory=time.time)
    resolved_at: float = 0
    resolved_by: str = ""
    resolution_note: str = ""


class ApprovalEngine:

    def __init__(self, db=None):
        self._pending: dict[str, ApprovalRequest] = {}
        self._callbacks: dict[str, list[Callable]] = {}
        self._auto_approval_rules = {
            "max_budget_change_pct": 10,
            "max_auto_amount": 50.0,
            "auto_approve_risk": {RiskLevel.LOW},
        }
        self._lock = asyncio.Lock()
        self._db = db
        self._load_from_db()

    def _get_db(self):
        if self._db is None:
            from models.database import DatabaseManager
            self._db = DatabaseManager()
        return self._db

    def _load_from_db(self):
        """启动时从数据库加载未处理的审批"""
        try:
            conn = self._get_db()._get_conn()
            cursor = conn.execute(
                "SELECT id, agent, action_type, description, params_json, risk_level, status, created_at "
                "FROM approval_requests WHERE status = 'pending'"
            )
            for row in cursor.fetchall():
                req = ApprovalRequest(
                    id=row[0],
                    agent=row[1],
                    action_type=row[2],
                    description=row[3] or "",
                    params=json.loads(row[4] or "{}"),
                    risk_level=RiskLevel(row[5]) if row[5] in [r.value for r in RiskLevel] else RiskLevel.LOW,
                    status=ApprovalStatus(row[6]) if row[6] == "pending" else ApprovalStatus.PENDING,
                    created_at=row[7] or time.time(),
                )
                self._pending[req.id] = req
            logger.info(f"Loaded {len(self._pending)} pending approvals from database")
        except Exception as e:
            logger.warning(f"Failed to load approvals from database: {e}")

    def _save_to_db(self, request: ApprovalRequest):
        """保存审批请求到数据库"""
        try:
            conn = self._get_db()._get_conn()
            conn.execute(
                """INSERT OR REPLACE INTO approval_requests
                   (id, agent, action_type, description, params_json, risk_level, status, created_at, resolved_at, resolved_by, resolution_note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    request.id,
                    request.agent,
                    request.action_type,
                    request.description,
                    json.dumps(request.params),
                    request.risk_level.value,
                    request.status.value,
                    request.created_at,
                    request.resolved_at,
                    request.resolved_by,
                    request.resolution_note,
                )
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to save approval to database: {e}")
            raise

    async def request_approval(
        self,
        agent: str,
        action_type: str,
        description: str,
        params: dict = None,
        risk_level: RiskLevel = RiskLevel.LOW,
    ) -> ApprovalRequest:
        request = ApprovalRequest(
            id=f"apr_{uuid.uuid4().hex[:8]}",
            agent=agent,
            action_type=action_type,
            description=description,
            params=params or {},
            risk_level=risk_level,
        )

        if risk_level in self._auto_approval_rules.get("auto_approve_risk", set()):
            request.status = ApprovalStatus.AUTO_APPROVED
            request.resolved_at = time.time()
            request.resolved_by = "auto"
            self._save_to_db(request)
            logger.info(f"[Approval] Auto-approved: {request.id} ({description})")
            await self._trigger_callbacks(request.id, "approved")
            return request

        self._save_to_db(request)
        async with self._lock:
            self._pending[request.id] = request

        logger.info(f"[Approval] Pending: {request.id} ({description}) risk={risk_level.value}")

        try:
            from services.context_bus import context_bus, Events
            await context_bus.publish(
                Events.AGENT_TOOL_CALL,
                source="approval_engine",
                data={
                    "type": "approval_needed",
                    "request_id": request.id,
                    "description": description,
                    "risk_level": risk_level.value,
                },
            )
        except Exception as e:
            logger.warning(f"Failed to publish approval event: {e}")

        if risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            try:
                from services.notify import telegram_notifier
                await telegram_notifier.send_message(
                    f"🚨 <b>需要审批</b>\n\n"
                    f"Agent: {agent}\n操作: {description}\n风险: {risk_level.value}\n\n"
                    f"审批ID: {request.id}"
                )
            except Exception as e:
                logger.warning(f"Failed to send Telegram approval alert: {e}")

        return request

    @staticmethod
    def _from_row(row, columns) -> ApprovalRequest:
        data = dict(zip(columns, row))
        data["params"] = json.loads(data.pop("params_json") or "{}")
        data["risk_level"] = RiskLevel(data["risk_level"])
        data["status"] = ApprovalStatus(data["status"])
        return ApprovalRequest(**data)

    def get_request(self, request_id: str) -> ApprovalRequest:
        cursor = self._get_db()._get_conn().execute(
            "SELECT * FROM approval_requests WHERE id = ?", (request_id,)
        )
        row = cursor.fetchone()
        if row is None:
            raise ValueError(f"审批请求 {request_id} 不存在")
        return self._from_row(row, [column[0] for column in cursor.description])

    def list_requests(self, status: str = "all", limit: int = 100, offset: int = 0) -> list[dict]:
        if status != "all":
            ApprovalStatus(status)
        where = " WHERE status = ?" if status != "all" else ""
        args = [status] if status != "all" else []
        cursor = self._get_db()._get_conn().execute(
            "SELECT * FROM approval_requests" + where + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset),
        )
        columns = [column[0] for column in cursor.description]
        return [asdict(self._from_row(row, columns)) for row in cursor.fetchall()]

    def count_requests(self, status: str = "all") -> int:
        where = " WHERE status = ?" if status != "all" else ""
        return self._get_db()._get_conn().execute(
            "SELECT COUNT(*) FROM approval_requests" + where, (status,) if status != "all" else ()
        ).fetchone()[0]

    async def _resolve(self, request_id: str, status: ApprovalStatus, reviewer: str, note: str):
        # Compare-and-set in SQLite also protects against two reviewers / worker processes.
        async with self._lock:
            conn = self._get_db()._get_conn()
            try:
                cursor = conn.execute(
                    "UPDATE approval_requests SET status = ?, resolved_at = ?, resolved_by = ?, "
                    "resolution_note = ? WHERE id = ? AND status = 'pending'",
                    (status.value, time.time(), reviewer, note, request_id),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            request = self.get_request(request_id)
            if request.status != status:
                raise ValueError(f"该审批已处于 {request.status.value} 状态，不能重复变更")
            self._pending.pop(request_id, None)
        if cursor.rowcount:
            await self._trigger_callbacks(request_id, status.value)
        return request

    async def approve(self, request_id: str, reviewer: str = "admin", note: str = "") -> ApprovalRequest:
        return await self._resolve(request_id, ApprovalStatus.APPROVED, reviewer, note)

    async def reject(self, request_id: str, reviewer: str = "admin", note: str = "") -> ApprovalRequest:
        return await self._resolve(request_id, ApprovalStatus.REJECTED, reviewer, note)

    def get_pending(self) -> list[dict]:
        return self.list_requests("pending", limit=1000)

    def on_resolved(self, request_id: str, callback: Callable):
        if request_id not in self._callbacks:
            self._callbacks[request_id] = []
        self._callbacks[request_id].append(callback)

    async def _trigger_callbacks(self, request_id: str, action: str):
        callbacks = self._callbacks.pop(request_id, [])
        for cb in callbacks:
            try:
                result = cb(action)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.warning(f"Approval callback failed: {e}")


approval_engine = ApprovalEngine()