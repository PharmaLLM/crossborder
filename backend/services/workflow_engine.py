import time
import asyncio
import inspect
import uuid
import json
from enum import Enum
from typing import Any, Callable
from dataclasses import asdict, dataclass, field
from services.condition_evaluator import condition_evaluator
from loguru import logger


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    WAITING_APPROVAL = "waiting_approval"
    VERIFICATION_REQUIRED = "verification_required"
    PAUSED = "paused"  # 新增：暂停状态，支持 Checkpoint/Restart


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    VERIFICATION_REQUIRED = "verification_required"
    WAITING_APPROVAL = "waiting_approval"  # 新增：等待人工确认


@dataclass
class WorkflowStep:
    id: str
    name: str
    agent: str
    action: str
    params: dict = field(default_factory=dict)
    condition: dict = field(default_factory=dict)
    timeout: int = 300
    on_success: list[str] = field(default_factory=list)
    on_failure: list[str] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    result: dict = field(default_factory=dict)
    started_at: float = 0
    completed_at: float = 0
    error: str = ""
    requires_approval: bool = False  # 新增：是否需要人工确认（关键操作二次确认）
    approved: bool = False
    approval_comment: str = ""
    checkpoint_data: dict = field(default_factory=dict)  # 新增：检查点数据


@dataclass
class WorkflowExecution:
    id: str
    name: str
    description: str
    trigger: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    steps: list[WorkflowStep] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    started_at: float = 0
    completed_at: float = 0
    error: str = ""
    _visited_steps: set = field(default_factory=set)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "trigger": self.trigger,
            "status": self.status.value,
            "steps": [
                {
                    "id": s.id,
                    "name": s.name,
                    "agent": s.agent,
                    "action": s.action,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                    "requires_approval": s.requires_approval,
                }
                for s in self.steps
            ],
            "context": self.context,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "error": self.error,
        }


WORKFLOW_DEFINITIONS = {
    "negative_comment_handling": {
        "name": "差评处理自动化",
        "description": "负面评论自动处理流程：分析→回复建议→库存检查→趋势监控",
        "trigger": "event:comment_negative",
        "steps": [
            {
                "id": "analyze_comment",
                "name": "评论情感分析",
                "agent": "customer_service",
                "action": "analyze_sentiment",
                "on_success": ["generate_reply"],
            },
            {
                "id": "generate_reply",
                "name": "生成回复建议",
                "agent": "customer_service",
                "action": "generate_reply",
                "requires_approval": True,
                "on_success": ["check_product_trend"],
            },
            {
                "id": "check_product_trend",
                "name": "检查产品趋势",
                "agent": "product_analysis",
                "action": "analyze_trend",
                "condition": {"field": "context.negative_count", "op": "gt", "value": 3},
                "on_success": ["check_inventory"],
            },
            {
                "id": "check_inventory",
                "name": "检查库存状态",
                "agent": "supply_chain",
                "action": "check_inventory",
                "condition": {"field": "context.trend", "op": "eq", "value": "declining"},
            },
        ],
    },
    "ad_optimization_cycle": {
        "name": "广告优化循环",
        "description": "监控广告表现，生成优化建议；平台修改需人工处理",
        "trigger": "event:ad_performance_drop",
        "steps": [
            {
                "id": "scan_ads",
                "name": "扫描广告表现",
                "agent": "marketing",
                "action": "scan_performance",
                "on_success": ["identify_low_roas"],
            },
            {   "id": "identify_low_roas",
                "name": "识别低ROAS广告",
                "agent": "marketing",
                "action": "identify_low_performers",
                "condition": {"field": "context.acos", "op": "gt", "value": 30},
                "on_success": ["optimize_keywords"],
            },
            {
                "id": "optimize_keywords",
                "name": "优化关键词",
                "agent": "marketing",
                "action": "optimize_keywords",
                "requires_approval": True,
                "on_success": ["adjust_budget"],
            },
            {
                "id": "adjust_budget",
                "name": "调整预算",
                "agent": "marketing",
                "action": "adjust_budget",
                "condition": {"field": "context.roas", "op": "lt", "value": 1.5},
                "requires_approval": True,  # 预算调整需要人工确认
            },
        ],
    },
    "low_stock_reorder": {
        "name": "低库存补货审批",
        "description": "基于库存、销量和在途数据提出补货，审批后保存并核验采购草稿",
        "trigger": "event:stock_low",
        "steps": [
            {
                "id": "check_stock",
                "name": "检查库存",
                "agent": "supply_chain",
                "action": "check_inventory",
                "on_success": ["predict_demand"],
            },
            {
                "id": "predict_demand",
                "name": "预测需求",
                "agent": "supply_chain",
                "action": "forecast_demand",
                "on_success": ["create_reorder"],
            },
            {
                "id": "create_reorder",
                "name": "创建补货单",
                "agent": "supply_chain",
                "action": "create_purchase_order",
                "condition": {"field": "context.replenishment_count", "op": "gt", "value": 0},
                "requires_approval": True,  # 创建采购单需要人工确认
            },
        ],
    },
}


class WorkflowEngine:
    """Persist full definitions; approval resumes the approved action itself."""
    MUTATING_ACTIONS = {"create_purchase_order", "optimize_keywords", "generate_reply"}

    def __init__(self):
        self._executions = {}
        self._action_handlers = {}
        self._max_history = 200
        self._db = None
        self._loaded = False
        self._locks = {}

    def _get_db(self):
        if self._db is None:
            from models.database import DatabaseManager
            self._db = DatabaseManager()
        return self._db

    def _persist_execution(self, execution):
        with self._get_db().get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO workflow_executions
                (id,name,description,trigger,status,steps_json,context_json,error,created_at,started_at,completed_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (execution.id, execution.name, execution.description, execution.trigger, execution.status.value,
                 json.dumps([asdict(step) for step in execution.steps], ensure_ascii=False),
                 json.dumps(execution.context, ensure_ascii=False), execution.error,
                 execution.created_at, execution.started_at, execution.completed_at),
            )
            conn.commit()

    def _load_executions_from_db(self, execution_id=None):
        where = "WHERE id=?" if execution_id else (
            "WHERE status NOT IN ('completed','cancelled','failed') OR id IN "
            "(SELECT id FROM workflow_executions ORDER BY created_at DESC LIMIT ?)"
        )
        rows = self._get_db()._get_conn().execute(
            "SELECT id,name,description,trigger,status,steps_json,context_json,error,created_at,started_at,completed_at "
            f"FROM workflow_executions {where} ORDER BY created_at DESC",
            (execution_id,) if execution_id else (self._max_history,),
        ).fetchall()
        for eid, name, desc, trigger, status, raw_steps, ctx, error, created, started, completed in rows:
            if eid in self._executions:
                continue
            steps = []
            legacy = False
            for raw in json.loads(raw_steps or "[]"):
                if not isinstance(raw, dict):
                    legacy = True
                    continue
                # Demo/legacy rows often store only {name, status}; fill required fields.
                if "id" not in raw or "agent" not in raw or "action" not in raw or "on_success" not in raw or "checkpoint_data" not in raw:
                    legacy = True
                name = raw.get("name") or raw.get("id") or raw.get("action") or "unknown"
                raw.setdefault("id", name)
                raw.setdefault("name", name)
                raw.setdefault("agent", "unknown")
                raw.setdefault("action", name)
                try:
                    raw["status"] = StepStatus(raw.get("status", "pending"))
                except ValueError:
                    raw["status"] = StepStatus.PENDING
                    legacy = True
                steps.append(WorkflowStep(**{k: v for k, v in raw.items() if k in WorkflowStep.__dataclass_fields__}))
            item = WorkflowExecution(eid, name, desc, trigger, WorkflowStatus(status), steps,
                                     json.loads(ctx), created, started, completed, error or "")
            if item.status == WorkflowStatus.RUNNING:
                for step in steps:
                    if step.status == StepStatus.RUNNING:
                        step.status = (StepStatus.VERIFICATION_REQUIRED if self._is_mutating(step)
                                       else StepStatus.PENDING)
                item.status = (WorkflowStatus.VERIFICATION_REQUIRED if any(
                    step.status == StepStatus.VERIFICATION_REQUIRED for step in steps) else WorkflowStatus.PAUSED)
                item.error = "执行进程已中断，请恢复查询步骤或核验未确认的写操作"
            if legacy and item.status not in (WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED):
                item.status = WorkflowStatus.VERIFICATION_REQUIRED
                item.error = "历史记录缺少完整步骤定义，请人工核验；不能自动重跑"
            self._executions[eid] = item
        self._loaded = True

    def _ensure_loaded(self):
        if not self._loaded:
            self._load_executions_from_db()

    def _lock(self, eid):
        return self._locks.setdefault(eid, asyncio.Lock())

    def _is_mutating(self, step):
        return step.requires_approval or step.action in self.MUTATING_ACTIONS

    def register_action(self, action_name, handler):
        self._action_handlers[action_name] = handler

    async def execute_workflow(self, workflow_id, trigger="manual", context=None):
        self._ensure_loaded()
        definition = WORKFLOW_DEFINITIONS.get(workflow_id)
        if not definition:
            raise ValueError(f"工作流 {workflow_id} 不存在")
        steps = [WorkflowStep(**{k: v for k, v in raw.items() if k in WorkflowStep.__dataclass_fields__})
                 for raw in definition["steps"]]
        ids = {step.id for step in steps}
        if len(ids) != len(steps) or any(n not in ids for step in steps for n in step.on_success + step.on_failure):
            raise ValueError("工作流步骤定义无效")
        execution = WorkflowExecution(
            id=f"wf_{uuid.uuid4().hex}", name=definition["name"], description=definition["description"],
            trigger=trigger, status=WorkflowStatus.RUNNING, steps=steps, context=dict(context or {}),
            started_at=time.time(),
        )
        self._executions[execution.id] = execution
        self._persist_execution(execution)
        async with self._lock(execution.id):
            try:
                if steps:
                    await self._execute_steps(execution, steps, steps[0].id)
            except Exception as exc:
                execution.status = WorkflowStatus.FAILED
                execution.error = str(exc)
            self._finalize(execution)
        return execution

    def _finalize(self, execution):
        states = {step.status for step in execution.steps}
        if StepStatus.VERIFICATION_REQUIRED in states:
            execution.status = WorkflowStatus.VERIFICATION_REQUIRED
        elif StepStatus.WAITING_APPROVAL in states:
            execution.status = WorkflowStatus.WAITING_APPROVAL
        elif StepStatus.FAILED in states or execution.error:
            execution.status = WorkflowStatus.FAILED
        else:
            for step in execution.steps:
                if step.status == StepStatus.PENDING:
                    step.status = StepStatus.SKIPPED
                    step.result = {"note": "未进入该条件分支"}
            execution.status = WorkflowStatus.COMPLETED
        if execution.status in (WorkflowStatus.COMPLETED, WorkflowStatus.FAILED):
            execution.completed_at = time.time()
        self._persist_execution(execution)

    async def _execute_steps(self, execution, steps, current_step_id, depth=0, visited=None):
        visited = set() if visited is None else visited
        if depth > 100 or current_step_id in visited:
            raise ValueError("工作流存在循环")
        visited = visited | {current_step_id}
        step = next((s for s in steps if s.id == current_step_id), None)
        if not step:
            raise ValueError("工作流后继步骤不存在")
        if step.status in (StepStatus.WAITING_APPROVAL, StepStatus.VERIFICATION_REQUIRED):
            return
        if step.status in (StepStatus.COMPLETED, StepStatus.SKIPPED):
            for next_id in step.on_success:
                await self._execute_steps(execution, steps, next_id, depth + 1, visited)
            return
        condition_context = {**execution.context, "context": execution.context}
        evaluate = condition_evaluator.evaluate_composite if "logic" in step.condition else condition_evaluator.evaluate
        if step.condition and not evaluate(step.condition, condition_context):
            step.status = StepStatus.SKIPPED
            step.completed_at = time.time()
            self._persist_execution(execution)
            return
        if step.requires_approval and not step.approved:
            step.checkpoint_data = {"context_snapshot": dict(execution.context), "timestamp": time.time()}
            step.status = StepStatus.WAITING_APPROVAL
            execution.status = WorkflowStatus.WAITING_APPROVAL
            self._persist_execution(execution)
            return
        handler = self._action_handlers.get(step.action)
        if not handler:
            step.status = StepStatus.FAILED
            step.error = f"No handler registered: {step.action}"
            self._persist_execution(execution)
            return
        from services.action_store import ActionStore
        store = ActionStore(self._get_db())
        key = f"workflow:{execution.id}:{step.id}"
        mutating = self._is_mutating(step)
        if mutating:
            claimed, receipt = store.claim(key, {"action": step.action, "params": step.params,
                                                 "context": step.checkpoint_data.get("context_snapshot", execution.context)})
            if not claimed:
                if receipt.get("ok"):
                    step.result = receipt["result"]
                    execution.context.update(step.result)
                    step.status = StepStatus.COMPLETED
                    for next_id in step.on_success:
                        await self._execute_steps(execution, steps, next_id, depth + 1, visited)
                else:
                    step.status = StepStatus.VERIFICATION_REQUIRED
                    step.error = "写操作结果尚未确认，请人工核验，不能重复执行"
                self._persist_execution(execution)
                return
        step.status = StepStatus.RUNNING
        step.started_at = time.time()
        step.checkpoint_data.setdefault("context_snapshot", dict(execution.context))
        self._persist_execution(execution)
        try:
            call_context = dict(execution.context)
            call_context["_workflow_step_key"] = key
            if inspect.iscoroutinefunction(handler):
                result = await asyncio.wait_for(handler(step.params, call_context), step.timeout)
            else:
                result = await asyncio.wait_for(asyncio.to_thread(handler, step.params, call_context), step.timeout)
            result = result or {}
            if not isinstance(result, dict):
                raise ValueError("工作流处理器必须返回对象")
            if result.get("status") in {"manual_required", "verification_required", "unsupported"}:
                step.status = StepStatus.VERIFICATION_REQUIRED
                step.result = result
                step.error = result.get("message", "操作需要人工处理或核验")
                self._persist_execution(execution)
                return
            if result.get("error") or result.get("success") is False or result.get("ok") is False:
                raise ValueError(str(result.get("error") or "业务操作失败"))
            if mutating:
                store.finish(key, {"ok": True, "result": result})
            execution.context.update({k: v for k, v in call_context.items() if not k.startswith("_workflow_")})
            execution.context.update(result)
            step.result = result
            step.status = StepStatus.COMPLETED
            step.error = ""
        except Exception as exc:
            step.status = StepStatus.VERIFICATION_REQUIRED if mutating else StepStatus.FAILED
            step.error = str(exc)
            # A timed-out thread may still be writing. Its claim remains uncertain.
            self._persist_execution(execution)
            if not mutating:
                for next_id in step.on_failure:
                    await self._execute_steps(execution, steps, next_id, depth + 1, visited)
            return
        step.completed_at = time.time()
        self._persist_execution(execution)
        for next_id in step.on_success:
            await self._execute_steps(execution, steps, next_id, depth + 1, visited)

    def get_execution(self, execution_id):
        self._ensure_loaded()
        if execution_id not in self._executions:
            self._load_executions_from_db(execution_id)
        return self._executions.get(execution_id)

    def get_executions(self, status=None, limit=50):
        self._ensure_loaded()
        values = sorted(self._executions.values(), key=lambda e: e.created_at, reverse=True)
        return [e.to_dict() for e in values if not status or e.status.value == status][:limit]

    def get_workflow_definitions(self):
        return [{"id": key, **value} for key, value in WORKFLOW_DEFINITIONS.items()]

    async def approve_step(self, execution_id, step_id, approved=True, comment=""):
        self._ensure_loaded()
        async with self._lock(execution_id):
            execution = self._executions.get(execution_id)
            step = next((s for s in execution.steps if s.id == step_id), None) if execution else None
            if not step:
                return {"error": "Execution or step not found"}
            if execution.status != WorkflowStatus.WAITING_APPROVAL or step.status != StepStatus.WAITING_APPROVAL:
                return {"error": "Step is not waiting approval"}
            if not approved:
                execution.status = WorkflowStatus.CANCELLED
                execution.completed_at = time.time()
                step.status = StepStatus.SKIPPED
                step.approval_comment = comment
                self._persist_execution(execution)
                return {"status": "rejected", "execution_status": execution.status.value}
            step.approved = True
            step.approval_comment = comment
            step.status = StepStatus.PENDING
            execution.status = WorkflowStatus.RUNNING
            execution.error = ""
            self._persist_execution(execution)
            await self._execute_steps(execution, execution.steps, step.id)
            self._finalize(execution)
            return {"status": "approved", "execution_status": execution.status.value}

    async def resume_workflow(self, execution_id):
        self._ensure_loaded()
        async with self._lock(execution_id):
            execution = self._executions.get(execution_id)
            if not execution:
                return {"error": "Execution not found"}
            if execution.status not in (WorkflowStatus.PAUSED, WorkflowStatus.FAILED):
                return {"error": f"Cannot resume execution in status: {execution.status.value}"}
            step = next((s for s in execution.steps if s.status in (StepStatus.FAILED, StepStatus.PENDING)
                         and s.checkpoint_data), None)
            if not step:
                return {"error": "No checkpoint found to resume from"}
            execution.context = dict(step.checkpoint_data.get("context_snapshot", execution.context))
            execution.status = WorkflowStatus.RUNNING
            execution.error = ""
            execution.completed_at = 0
            step.status = StepStatus.PENDING
            step.error = ""
            self._persist_execution(execution)
            await self._execute_steps(execution, execution.steps, step.id)
            self._finalize(execution)
            return {"status": execution.status.value, "resumed_from": step.id}


workflow_engine = WorkflowEngine()
