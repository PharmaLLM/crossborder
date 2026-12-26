"""
定时任务调度器

24/7 自动化执行能力，支持：
- Cron 表达式定时任务
- 固定间隔任务
- 一次性延迟任务
- 与现有工作流引擎集成
- 任务持久化和状态恢复

基于 APScheduler 实现。
"""
import asyncio
import json
import os
import time
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Callable, Optional
from loguru import logger

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    from apscheduler.triggers.date import DateTrigger
    HAS_APSCHEDULER = True
except ImportError:
    HAS_APSCHEDULER = False
    logger.warning("APScheduler not installed. Scheduler will run in simple mode. Install with: pip install APScheduler")


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    CRON = "cron"
    INTERVAL = "interval"
    ONCE = "once"


class ScheduledTask:
    """定时任务定义"""

    def __init__(
        self,
        task_id: str,
        name: str,
        task_type: TaskType,
        handler_name: str,
        params: dict = None,
        trigger_config: dict = None,
        enabled: bool = True,
    ):
        self.task_id = task_id
        self.name = name
        self.task_type = task_type
        self.handler_name = handler_name
        self.params = params or {}
        self.trigger_config = trigger_config or {}
        self.enabled = enabled
        self.status = TaskStatus.PENDING
        self.last_run: Optional[str] = None
        self.last_result: Optional[dict] = None
        self.next_run: Optional[str] = None
        self.run_count = 0
        self.error_count = 0
        self.created_at = datetime.utcnow().isoformat()

    def to_dict(self) -> dict:
        task_type_val = self.task_type.value if hasattr(self.task_type, "value") else str(self.task_type)
        status_val = self.status.value if hasattr(self.status, "value") else str(self.status)
        return {
            "task_id": self.task_id,
            "name": self.name,
            "task_type": task_type_val,
            "handler_name": self.handler_name,
            "params": self.params,
            "trigger_config": self.trigger_config,
            "enabled": self.enabled,
            "status": self.status.value,
            "last_run": self.last_run,
            "last_result": self.last_result,
            "next_run": self.next_run,
            "run_count": self.run_count,
            "error_count": self.error_count,
            "created_at": self.created_at,
        }


class TaskScheduler:
    """
    定时任务调度器

    支持 Cron / 固定间隔 / 一次性 三种调度模式。
    与现有工作流引擎集成，可定时触发预定义工作流。
    """

    def __init__(self):
        self._tasks: dict[str, ScheduledTask] = {}
        self._handlers: dict[str, Callable] = {}
        self._scheduler = None
        self._running = False
        self._db = None

        if HAS_APSCHEDULER:
            self._scheduler = AsyncIOScheduler(timezone="UTC")
            logger.info("[Scheduler] APScheduler initialized")
        else:
            logger.info("[Scheduler] Running in simple mode (no APScheduler)")

        # 注册内置处理器
        self._register_builtin_handlers()

    def _get_db(self):
        if self._db is None:
            from models.database import DatabaseManager
            self._db = DatabaseManager()
        return self._db

    def _register_builtin_handlers(self):
        """注册内置任务处理器"""
        self.register_handler("run_workflow", self._handle_run_workflow)
        self.register_handler("check_inventory", self._handle_check_inventory)
        self.register_handler("monitor_competitors", self._handle_monitor_competitors)
        self.register_handler("generate_daily_report", self._handle_generate_daily_report)
        self.register_handler("optimize_ads", self._handle_optimize_ads)

    def register_handler(self, name: str, handler: Callable):
        """注册任务处理器"""
        self._handlers[name] = handler
        logger.debug(f"[Scheduler] Registered handler: {name}")

    async def _handle_run_workflow(self, params: dict) -> dict:
        """执行工作流"""
        from services.workflow_engine import workflow_engine
        workflow_id = params.get("workflow_id")
        if not workflow_id:
            return {"error": "workflow_id is required"}
        try:
            execution = await workflow_engine.execute_workflow(
                workflow_id, trigger="scheduled", context=params.get("context", {})
            )
            return {"execution_id": execution.id, "status": execution.status.value}
        except Exception as e:
            return {"error": str(e)}

    async def _handle_check_inventory(self, params: dict) -> dict:
        """检查库存状态"""
        try:
            from services.platform.registry import platform_registry
            platform = params.get("platform", "amazon")
            adapter = platform_registry.get(platform)
            if not adapter:
                return {"error": f"Platform {platform} not found"}
            inventory = await adapter.get_inventory()
            low_stock = [item for item in inventory if item.get("status") == "low_stock"]
            return {
                "platform": platform,
                "total_items": len(inventory),
                "low_stock_count": len(low_stock),
                "low_stock_items": low_stock[:5],
            }
        except Exception as e:
            return {"error": str(e)}

    async def _handle_monitor_competitors(self, params: dict) -> dict:
        """竞品监控"""
        try:
            from services.platform.registry import platform_registry
            platform = params.get("platform", "amazon")
            adapter = platform_registry.get(platform)
            if not adapter:
                return {"error": f"Platform {platform} not found"}
            products = await adapter.get_products(limit=10)
            return {"platform": platform, "products_checked": len(products)}
        except Exception as e:
            return {"error": str(e)}

    async def _handle_generate_daily_report(self, params: dict) -> dict:
        """生成日报"""
        try:
            from services.platform.registry import platform_registry
            report = {"date": datetime.utcnow().strftime("%Y-%m-%d"), "platforms": {}}
            for platform_name in platform_registry.list_platforms():
                adapter = platform_registry.get(platform_name)
                if not adapter:
                    continue
                try:
                    products = await adapter.get_products(limit=5)
                    orders = await adapter.get_orders(limit=10)
                    report["platforms"][platform_name] = {
                        "products_count": len(products),
                        "orders_count": len(orders),
                        "total_revenue": sum(o.get("total", 0) for o in orders),
                    }
                except Exception as e:
                    report["platforms"][platform_name] = {"error": str(e)}
            return report
        except Exception as e:
            return {"error": str(e)}

    async def _handle_optimize_ads(self, params: dict) -> dict:
        """广告优化"""
        try:
            from services.platform.registry import platform_registry
            platform = params.get("platform", "amazon")
            adapter = platform_registry.get(platform)
            if not adapter:
                return {"error": f"Platform {platform} not found"}
            campaigns = await adapter.get_ad_campaigns()
            metrics = await adapter.get_ad_metrics()
            return {
                "platform": platform,
                "campaigns_count": len(campaigns),
                "metrics_count": len(metrics),
            }
        except Exception as e:
            return {"error": str(e)}

    # ── 任务管理 ───────────────────────────────────────────

    def add_task(
        self,
        name: str,
        task_type: TaskType,
        handler_name: str,
        params: dict = None,
        trigger_config: dict = None,
        enabled: bool = True,
    ) -> ScheduledTask:
        """添加定时任务"""
        # 兼容调用方传入字符串(如 "interval")而非 TaskType 枚举
        if isinstance(task_type, str):
            try:
                task_type = TaskType(task_type.lower())
            except ValueError:
                task_type = TaskType.INTERVAL
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        task = ScheduledTask(
            task_id=task_id,
            name=name,
            task_type=task_type,
            handler_name=handler_name,
            params=params,
            trigger_config=trigger_config or {},
            enabled=enabled,
        )
        self._tasks[task_id] = task

        if enabled and self._scheduler and self._running:
            self._schedule_task(task)

        logger.info(f"[Scheduler] Added task: {name} ({task_type.value}) id={task_id}")
        return task

    def _schedule_task(self, task: ScheduledTask):
        """将任务注册到 APScheduler"""
        if not self._scheduler:
            return

        handler = self._handlers.get(task.handler_name)
        if not handler:
            logger.warning(f"[Scheduler] Handler not found: {task.handler_name}")
            return

        try:
            if task.task_type == TaskType.CRON:
                cron_expr = task.trigger_config.get("cron", "0 2 * * *")
                parts = cron_expr.split()
                trigger = CronTrigger(
                    minute=parts[0] if len(parts) > 0 else "0",
                    hour=parts[1] if len(parts) > 1 else "2",
                    day=parts[2] if len(parts) > 2 else "*",
                    month=parts[3] if len(parts) > 3 else "*",
                    day_of_week=parts[4] if len(parts) > 4 else "*",
                    timezone="UTC",
                )
            elif task.task_type == TaskType.INTERVAL:
                trigger = IntervalTrigger(
                    hours=task.trigger_config.get("hours", 0),
                    minutes=task.trigger_config.get("minutes", 0),
                    seconds=task.trigger_config.get("seconds", task.trigger_config.get("interval_seconds", 0)),
                )
            elif task.task_type == TaskType.ONCE:
                run_date = task.trigger_config.get("run_date")
                if run_date:
                    trigger = DateTrigger(run_date=run_date)
                else:
                    delay_seconds = task.trigger_config.get("delay_seconds", 60)
                    trigger = DateTrigger(run_date=datetime.utcnow() + timedelta(seconds=delay_seconds))
            else:
                logger.warning(f"[Scheduler] Unknown task type: {task.task_type}")
                return

            self._scheduler.add_job(
                self._execute_task,
                trigger=trigger,
                id=task.task_id,
                args=[task],
                replace_existing=True,
            )
            nxt = trigger.get_next_fire_time(None, datetime.utcnow()) if hasattr(trigger, 'get_next_fire_time') else None
            task.next_run = str(nxt) if nxt else None
            logger.info(f"[Scheduler] Scheduled task: {task.name} (id={task.task_id})")
        except Exception as e:
            logger.error(f"[Scheduler] Failed to schedule task {task.name}: {e}")

    async def _execute_task(self, task: ScheduledTask):
        """执行单个任务"""
        handler = self._handlers.get(task.handler_name)
        if not handler:
            logger.error(f"[Scheduler] Handler not found: {task.handler_name}")
            task.status = TaskStatus.FAILED
            task.error_count += 1
            return

        task.status = TaskStatus.RUNNING
        task.last_run = datetime.utcnow().isoformat()
        logger.info(f"[Scheduler] Executing task: {task.name} (id={task.task_id})")

        try:
            if asyncio.iscoroutinefunction(handler):
                result = await handler(task.params)
            else:
                result = handler(task.params)

            task.status = TaskStatus.COMPLETED
            task.last_result = result
            task.run_count += 1
            logger.info(f"[Scheduler] Task completed: {task.name} (id={task.task_id})")
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.last_result = {"error": str(e)}
            task.error_count += 1
            logger.error(f"[Scheduler] Task failed: {task.name} - {e}")

    def remove_task(self, task_id: str) -> bool:
        """移除任务"""
        task = self._tasks.pop(task_id, None)
        if not task:
            return False
        if self._scheduler:
            try:
                self._scheduler.remove_job(task_id)
            except Exception:
                pass
        logger.info(f"[Scheduler] Removed task: {task_id}")
        return True

    def toggle_task(self, task_id: str) -> Optional[ScheduledTask]:
        """启用/禁用任务"""
        task = self._tasks.get(task_id)
        if not task:
            return None
        task.enabled = not task.enabled
        if task.enabled and self._scheduler and self._running:
            self._schedule_task(task)
        elif not task.enabled and self._scheduler:
            try:
                self._scheduler.remove_job(task_id)
            except Exception:
                pass
        logger.info(f"[Scheduler] Task {task_id} {'enabled' if task.enabled else 'disabled'}")
        return task

    # ── 调度器生命周期 ─────────────────────────────────────

    def start(self):
        """启动调度器"""
        if self._running:
            return

        if self._scheduler:
            # 注册所有已启用的任务
            for task in self._tasks.values():
                if task.enabled:
                    self._schedule_task(task)
            self._scheduler.start()
        else:
            # 简单模式：启动后台循环
            asyncio.ensure_future(self._simple_loop())

        self._running = True
        logger.info(f"[Scheduler] Started with {len(self._tasks)} tasks")

    def stop(self):
        """停止调度器"""
        if not self._running:
            return

        if self._scheduler:
            self._scheduler.shutdown(wait=False)

        self._running = False
        logger.info("[Scheduler] Stopped")

    async def _simple_loop(self):
        """简单模式的调度循环（无 APScheduler 时使用）"""
        while self._running:
            now = datetime.utcnow()
            for task in self._tasks.values():
                if not task.enabled or task.status == TaskStatus.RUNNING:
                    continue
                # 简单模式只支持 interval 类型
                if task.task_type == TaskType.INTERVAL:
                    interval_seconds = (
                        task.trigger_config.get("hours", 0) * 3600
                        + task.trigger_config.get("minutes", 0) * 60
                        + task.trigger_config.get("seconds", task.trigger_config.get("interval_seconds", 0))
                    )
                    if interval_seconds <= 0:
                        continue
                    if task.last_run:
                        last = datetime.fromisoformat(task.last_run)
                        if (now - last).total_seconds() < interval_seconds:
                            continue
                    await self._execute_task(task)

            await asyncio.sleep(60)  # 每分钟检查一次

    # ── 查询 ───────────────────────────────────────────────

    def list_tasks(self) -> list[dict]:
        """列出所有任务"""
        return [task.to_dict() for task in self._tasks.values()]

    def get_task(self, task_id: str) -> Optional[dict]:
        """获取任务详情"""
        task = self._tasks.get(task_id)
        return task.to_dict() if task else None

    def get_status(self) -> dict:
        """获取调度器状态"""
        return {
            "running": self._running,
            "total_tasks": len(self._tasks),
            "enabled_tasks": sum(1 for t in self._tasks.values() if t.enabled),
            "has_apscheduler": HAS_APSCHEDULER,
        }


# 全局实例
task_scheduler = TaskScheduler()


# ── 预定义任务模板 ────────────────────────────────────────

SCHEDULED_TASK_TEMPLATES = {
    "daily_inventory_check": {
        "name": "每日库存检查",
        "task_type": TaskType.CRON,
        "handler_name": "check_inventory",
        "trigger_config": {"cron": "0 2 * * *"},  # UTC 02:00 每天
        "params": {"platform": "amazon"},
    },
    "daily_competitor_monitor": {
        "name": "每日竞品监控",
        "task_type": TaskType.CRON,
        "handler_name": "monitor_competitors",
        "trigger_config": {"cron": "0 3 * * *"},  # UTC 03:00 每天
        "params": {"platform": "amazon"},
    },
    "daily_report": {
        "name": "每日运营报告",
        "task_type": TaskType.CRON,
        "handler_name": "generate_daily_report",
        "trigger_config": {"cron": "30 6 * * *"},  # UTC 06:30 每天
        "params": {},
    },
    "hourly_ad_optimize": {
        "name": "每小时广告优化检查",
        "task_type": TaskType.INTERVAL,
        "handler_name": "optimize_ads",
        "trigger_config": {"hours": 1},
        "params": {"platform": "amazon"},
    },
    "low_stock_workflow": {
        "name": "低库存自动补货工作流",
        "task_type": TaskType.CRON,
        "handler_name": "run_workflow",
        "trigger_config": {"cron": "0 */4 * * *"},  # 每4小时
        "params": {"workflow_id": "low_stock_reorder"},
    },
}
