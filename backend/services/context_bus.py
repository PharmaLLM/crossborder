"""
Context Bus - Agent 间事件通信总线

- Agent 发布事件到总线
- 其他 Agent 订阅感兴趣的事件
- 触发联动工作流
"""

import asyncio
import json
import os
import time
from typing import Callable, Any
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class EventBusMessage:
    """事件消息"""
    event_type: str
    source: str           # 发布事件的Agent
    data: dict            # 事件携带的数据
    timestamp: float = field(default_factory=time.time)
    event_id: str = ""    # 唯一事件ID

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "source": self.source,
            "data": self.data,
            "timestamp": self.timestamp,
            "event_id": self.event_id or f"evt_{int(self.timestamp)}_{hash(self.event_type)}",
        }


class ContextBus:
    """Agent 间事件通信总线"""

    def __init__(self):
        self._handlers: dict[str, list[tuple[Callable, Callable | None]]] = {}
        self._event_history: list[dict] = []
        self._max_history = 1000
        self._counter = 0
        self._db = None

    def _get_db(self):
        # P1 修复:复用全局 database 单例,不再新建 DatabaseManager()
        if self._db is None:
            from models.database import database
            self._db = database
        return self._db

    def _persist_event(self, message_dict: dict):
        # P1 修复:使用 get_connection() 上下文管理器,确保异常时自动回滚
        try:
            with self._get_db().get_connection() as conn:
                conn.execute(
                    "INSERT INTO event_history (event_type, source, data_json, event_id, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        message_dict.get("event_type", ""),
                        message_dict.get("source", ""),
                        json.dumps(message_dict.get("data", {})),
                        message_dict.get("event_id", ""),
                        message_dict.get("timestamp", time.time()),
                    )
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to persist event: {e}")

    def subscribe(self, event_type: str, handler: Callable, filter_fn: Callable | None = None):
        """订阅事件

        Args:
            event_type: 事件类型（如 "comment_negative"）
            handler: 事件处理函数（async def handler(message: EventBusMessage)）
            filter_fn: 可选过滤函数，返回 True 才执行 handler
        """
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append((handler, filter_fn))
        logger.debug(f"Subscribed handler for event: {event_type}")

    def unsubscribe(self, event_type: str, handler: Callable):
        """取消订阅"""
        if event_type in self._handlers:
            self._handlers[event_type] = [
                (h, f) for h, f in self._handlers[event_type] if h != handler
            ]

    async def publish(self, event_type: str, source: str, data: dict):
        """发布事件到总线"""
        self._counter += 1
        message = EventBusMessage(
            event_type=event_type,
            source=source,
            data=data,
            event_id=f"evt_{self._counter}_{event_type}_{int(time.time())}",
        )

        # 记录历史
        msg_dict = message.to_dict()
        self._event_history.append(msg_dict)
        if len(self._event_history) > self._max_history:
            self._event_history = self._event_history[-self._max_history:]

        self._persist_event(msg_dict)

        logger.info(f"[EventBus] Published: {event_type} from {source} (id={message.event_id})")

        # 触发已注册的 handlers
        handlers = self._handlers.get(event_type, [])
        tasks = []
        for handler, filter_fn in handlers:
            if filter_fn and not filter_fn(message):
                continue
            try:
                if asyncio.iscoroutinefunction(handler):
                    # 包装为带超时的任务
                    tasks.append(self._run_handler_with_timeout(handler, message))
                else:
                    # 同步handler放在线程池中执行
                    tasks.append(self._run_sync_handler(handler, message))
            except Exception as e:
                logger.error(f"[EventBus] Handler error for {event_type}: {e}")

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _run_handler_with_timeout(self, handler, message, timeout=30):
        """异步handler带超时保护"""
        try:
            return await asyncio.wait_for(handler(message), timeout=timeout)
        except asyncio.TimeoutError:
            logger.error(f"[EventBus] Handler timed out after {timeout}s")
        except Exception as e:
            logger.error(f"[EventBus] Handler error: {e}")

    async def _run_sync_handler(self, handler, message):
        """同步handler放在线程池中"""
        def wrapper():
            try:
                return handler(message)
            except Exception as e:
                logger.error(f"[EventBus] Sync handler error: {e}")
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop.run_in_executor(None, wrapper)

    def get_history(self, event_type: str | None = None, limit: int = 50) -> list[dict]:
        history = self._event_history
        if event_type:
            history = [e for e in history if e["event_type"] == event_type]
        if len(history) < limit:
            try:
                conn = self._get_db()._get_conn()
                query = "SELECT event_type, source, data_json, event_id, created_at FROM event_history WHERE 1=1"
                params = []
                if event_type:
                    query += " AND event_type = ?"
                    params.append(event_type)
                query += " ORDER BY created_at DESC LIMIT ?"
                params.append(limit - len(history))
                cursor = conn.execute(query, params)
                db_events = [
                    {"event_type": row[0], "source": row[1], "data": json.loads(row[2]), "event_id": row[3], "timestamp": row[4]}
                    for row in cursor.fetchall()
                ]
                db_events.reverse()
                seen_ids = {e.get("event_id") for e in history}
                for de in db_events:
                    if de.get("event_id") not in seen_ids:
                        history.append(de)
            except Exception as e:
                logger.warning(f"Failed to load event history from database: {e}")
        return history[-limit:]

    def clear_history(self):
        """清空事件历史"""
        self._event_history.clear()
        self._counter = 0


# ─── 预定义事件类型 ─────────────────────────────────────────

class Events:
    """系统事件类型定义"""

    # 评论相关
    COMMENT_NEGATIVE = "comment_negative"        # 负面评论
    COMMENT_SPIKE = "comment_spike"              # 评论激增
    COMMENT_SENTIMENT_CHANGE = "comment_sentiment_change"  # 情感趋势变化

    # 广告相关
    AD_PERFORMANCE_DROP = "ad_performance_drop"  # 广告表现下降
    AD_BUDGET_EXCEEDED = "ad_budget_exceeded"    # 预算超支
    AD_CAMPAIGN_PAUSED = "ad_campaign_paused"    # 广告暂停

    # 供应链相关
    STOCK_LOW = "stock_low"                      # 库存低于安全线
    STOCK_OUT = "stock_out"                      # 断货
    ORDER_DELAYED = "order_delayed"              # 订单延迟

    # 产品相关
    PRODUCT_TRENDING = "product_trending"        # 产品趋势上升
    PRODUCT_DECLINING = "product_declining"      # 产品趋势下降
    COMPETITOR_PRICE_CHANGE = "competitor_price_change"  # 竞品价格变化

    # 内容相关
    CONTENT_PUBLISHED = "content_published"      # 内容发布
    CONTENT_PERFORMANCE = "content_performance"  # 内容表现

    # 工作流相关
    WORKFLOW_STARTED = "workflow_started"        # 工作流开始
    WORKFLOW_COMPLETED = "workflow_completed"    # 工作流完成
    WORKFLOW_FAILED = "workflow_failed"          # 工作流失败
    WORKFLOW_ACTION_PENDING = "workflow_action_pending"  # 等待用户审批

    # Agent 协作相关
    AGENT_TOOL_CALL = "agent.tool_call"          # Agent 工具调用


class CollaborationRuleEngine:
    """协作规则引擎 - 从YAML配置加载规则，支持运行时增删改"""

    def __init__(self):
        self._rules: list[dict] = []
        self._registered: bool = False
        self._config_path = os.path.join(os.path.dirname(__file__), "..", "config", "collaboration_rules.yaml")

    def load_rules(self, config_path: str = None) -> int:
        import yaml
        path = config_path or self._config_path
        if not os.path.exists(path):
            logger.warning(f"Collaboration rules config not found: {path}, using defaults")
            self._rules = self._default_rules()
        else:
            with open(path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            self._rules = config.get("rules", [])
        logger.info(f"Loaded {len(self._rules)} collaboration rules")
        return len(self._rules)

    def get_rules(self) -> list[dict]:
        if not self._rules:
            self.load_rules()
        return [r for r in self._rules if r.get("enabled", True)]

    def add_rule(self, rule: dict):
        self._rules.append(rule)
        logger.info(f"Added collaboration rule: {rule.get('name', 'unnamed')}")

    def remove_rule(self, name: str) -> bool:
        before = len(self._rules)
        self._rules = [r for r in self._rules if r.get("name") != name]
        removed = len(self._rules) < before
        if removed:
            logger.info(f"Removed collaboration rule: {name}")
        return removed

    def toggle_rule(self, name: str, enabled: bool) -> bool:
        for r in self._rules:
            if r.get("name") == name:
                r["enabled"] = enabled
                logger.info(f"Toggled collaboration rule '{name}': enabled={enabled}")
                return True
        return False

    def save_rules(self, config_path: str = None):
        import yaml
        path = config_path or self._config_path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump({"rules": self._rules}, f, allow_unicode=True, default_flow_style=False)
        logger.info(f"Saved {len(self._rules)} collaboration rules to {path}")

    def _default_rules(self) -> list[dict]:
        return [
            {"name": "差评联动分析", "trigger": Events.COMMENT_NEGATIVE, "condition": "data.get('severity') in ['high', 'urgent']", "action": "product_analysis.analyze_trend", "description": "高严重度差评触发产品趋势分析", "enabled": True},
            {"name": "差评联动库存检查", "trigger": Events.COMMENT_NEGATIVE, "condition": "'质量问题' in data.get('reason', '')", "action": "supply_chain.check_inventory", "description": "质量问题差评触发库存检查", "enabled": True},
            {"name": "广告下降通知", "trigger": Events.AD_PERFORMANCE_DROP, "condition": "data.get('acos', 0) > 40", "action": "dashboard.alert", "description": "ACOS>40 的广告触发 Dashboard 告警", "enabled": True},
            {"name": "低库存预警", "trigger": Events.STOCK_LOW, "condition": "data.get('days_remaining', 999) < 7", "action": "supply_chain.create_reorder", "description": "库存不足7天自动创建补货单", "enabled": True},
        ]


collaboration_engine = CollaborationRuleEngine()


COLLABORATION_RULES = collaboration_engine._default_rules()


context_bus = ContextBus()
