"""
Data Triggers - 数据驱动自动执行触发器

- 定时监控业务数据变化
- 条件满足时自动触发工作流
- 支持多级触发阈值
"""

import asyncio
from typing import Callable, Any
from loguru import logger
from services.context_bus import context_bus, Events
from services.supply_chain import supply_chain_db
from services.ad_optimization import ad_optimization_db
from services.agent_service import CommentService
from services.price_monitor import PriceMonitorService


class DataTrigger:
    """数据触发器"""

    def __init__(
        self,
        name: str,
        data_source: str,
        condition_fn: Callable,
        event_type: str,
        event_data_fn: Callable | None = None,
        cooldown_seconds: int = 300,  # 冷却时间（秒）
        enabled: bool = True,
    ):
        self.name = name
        self.data_source = data_source
        self.condition_fn = condition_fn
        self.event_type = event_type
        self.event_data_fn = event_data_fn or (lambda: {})
        self.cooldown_seconds = cooldown_seconds
        self.enabled = enabled
        # 从数据库恢复上次触发时间和状态
        last_ts, is_active = self._load_trigger_state()
        self._last_triggered = last_ts or 0.0
        self._is_active = is_active  # 事件是否已触发且未解决

    def _load_trigger_state(self) -> tuple[float | None, bool]:
        """从数据库加载最后触发时间和活跃状态"""
        from models.database import database
        ts = database.get_trigger_last_triggered(self.name)
        is_active = database.is_trigger_active(self.name)
        return ts, is_active

    def _save_active_state(self):
        """保存活跃状态到数据库"""
        from models.database import database
        database.reset_trigger_active(self.name)

    async def check(self) -> bool:
        """检查条件，满足则触发"""
        if not self.enabled:
            return False

        import time
        now = time.time()
        
        # 如果事件已触发且未解决，不再重复触发
        if self._is_active:
            return False
        
        if now - self._last_triggered < self.cooldown_seconds:
            return False  # 冷却中

        try:
            # 在线程池中执行同步条件检查，避免阻塞事件循环
            try:
                loop = asyncio.get_running_loop()
                met = await loop.run_in_executor(None, self.condition_fn)
            except RuntimeError:
                # 无运行事件循环时，直接同步执行条件检查
                met = self.condition_fn()
            if met:
                # 标记为活跃状态，防止重复触发
                self._is_active = True
                # 触发事件放到后台，保存任务引用防止 GC，并添加 done callback
                task = asyncio.create_task(self._trigger())
                task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
                return True
            else:
                # 条件不满足，重置活跃状态（事件已解决）
                if self._is_active:
                    self._is_active = False
                    self._save_active_state()
                return False
        except Exception as e:
            logger.error(f"[Trigger] {self.name} check failed: {e}")
            return False

    async def _trigger(self):
        """触发事件"""
        data = self.event_data_fn()
        await context_bus.publish(
            event_type=self.event_type,
            source=f"trigger:{self.name}",
            data=data,
        )
        # 持久化触发记录到数据库
        from models.database import database
        database.record_trigger(self.name, data)
        # 触发成功后再更新 _last_triggered，避免触发失败时冷却时间被错误设置
        self._last_triggered = time.time()
        logger.info(f"[Trigger] {self.name} triggered! → {self.event_type}")


# ─── 预定义触发器 ─────────────────────────────────────────

def create_triggers() -> list[DataTrigger]:
    """创建所有预定义触发器"""

    triggers = []

    # 1. 低库存触发器
    def low_stock_check():
        alerts = supply_chain_db.get_low_stock_alerts()
        return len(alerts) > 0

    def low_stock_data():
        alerts = supply_chain_db.get_low_stock_alerts()
        return {
            "low_stock_count": len(alerts),
            "items": [{"product_id": a["product_id"], "product_name": a["product_name"], "quantity": a["quantity"]} for a in alerts[:5]],
        }

    triggers.append(DataTrigger(
        name="low_stock_alert",
        data_source="inventory",
        condition_fn=low_stock_check,
        event_type=Events.STOCK_LOW,
        event_data_fn=low_stock_data,
        cooldown_seconds=600,  # 10分钟冷却
    ))

    # 2. 广告ACOS过高触发器
    def _get_campaigns_with_metrics():
        """获取 campaign 列表并合并最新 metrics（acos/roas/spend）"""
        campaigns = ad_optimization_db.get_campaigns()
        result = []
        for c in campaigns:
            cid = c.get("campaign_id", "")
            metrics = ad_optimization_db.get_metrics(cid, limit=1)
            if metrics:
                m = metrics[0]
                result.append({**c, "roas": m.get("roas", 0), "acos": m.get("acos", 0), "spend": m.get("spend", 0), "revenue": m.get("revenue", 0)})
            else:
                result.append({**c, "roas": 0, "acos": 0, "spend": 0, "revenue": 0})
        return result

    def high_acos_check():
        campaigns = _get_campaigns_with_metrics()
        high_acos = [c for c in campaigns if c.get("acos", 0) > 35]
        return len(high_acos) > 0

    def high_acos_data():
        campaigns = _get_campaigns_with_metrics()
        high_acos = [c for c in campaigns if c.get("acos", 0) > 35]
        return {
            "high_acos_count": len(high_acos),
            "campaigns": [{"name": c.get("name"), "acos": c.get("acos")} for c in high_acos[:5]],
        }

    triggers.append(DataTrigger(
        name="high_acos_alert",
        data_source="ad_metrics",
        condition_fn=high_acos_check,
        event_type=Events.AD_PERFORMANCE_DROP,
        event_data_fn=high_acos_data,
        cooldown_seconds=900,  # 15分钟冷却
    ))

    # 3. 负面评论触发器 - 使用已分析的评论数据，避免阻塞
    def negative_comment_check():
        comments = CommentService.get_comments()
        # 直接使用已存储的情感分析结果，而不是重新调用LLM
        negative = [c for c in comments if c.get("sentiment") == "negative"]
        return len(negative) >= 3  # 3条以上负面评论

    def negative_comment_data():
        comments = CommentService.get_comments()
        negative = [c for c in comments if c.get("sentiment") == "negative"]
        return {
            "negative_count": len(negative),
            "total_analyzed": len(comments),
            "items": negative[:5],
        }

    triggers.append(DataTrigger(
        name="negative_comment_alert",
        data_source="comments",
        condition_fn=negative_comment_check,
        event_type=Events.COMMENT_NEGATIVE,
        event_data_fn=negative_comment_data,
        cooldown_seconds=300,  # 5分钟冷却
    ))

    # 4. 广告ROAS过低触发器
    def low_roas_check():
        campaigns = _get_campaigns_with_metrics()
        low_roas = [c for c in campaigns if c.get("roas", 0) < 1.5 and c.get("spend", 0) > 10]
        return len(low_roas) > 0

    def low_roas_data():
        campaigns = _get_campaigns_with_metrics()
        low_roas = [c for c in campaigns if c.get("roas", 0) < 1.5 and c.get("spend", 0) > 10]
        return {
            "low_roas_count": len(low_roas),
            "campaigns": [{"name": c.get("name"), "roas": c.get("roas"), "spend": c.get("spend")} for c in low_roas[:5]],
        }

    triggers.append(DataTrigger(
        name="low_roas_alert",
        data_source="ad_metrics",
        condition_fn=low_roas_check,
        event_type=Events.AD_PERFORMANCE_DROP,
        event_data_fn=low_roas_data,
        cooldown_seconds=600,
    ))

    # 5. 竞品降价触发器
    _price_monitor = PriceMonitorService()

    def competitor_price_drop_check():
        anomalies = _price_monitor.detect_anomalies(threshold_pct=10.0)
        drops = [a for a in anomalies if a["change_pct"] < -10]
        return len(drops) > 0

    def competitor_price_drop_data():
        anomalies = _price_monitor.detect_anomalies(threshold_pct=10.0)
        drops = [a for a in anomalies if a["change_pct"] < -10]
        return {
            "drop_count": len(drops),
            "items": [{"product_id": a["product_id"], "platform": a["platform"], "change_pct": a["change_pct"], "old_price": a["old_price"], "new_price": a["new_price"]} for a in drops[:5]],
            "suggestion": "竞品大幅降价，建议评估是否跟进调价或优化差异化策略",
        }

    triggers.append(DataTrigger(
        name="competitor_price_drop",
        data_source="price_monitor",
        condition_fn=competitor_price_drop_check,
        event_type=Events.COMPETITOR_PRICE_CHANGE,
        event_data_fn=competitor_price_drop_data,
        cooldown_seconds=600,
    ))

    # 6. 竞品涨价触发器
    def competitor_price_surge_check():
        anomalies = _price_monitor.detect_anomalies(threshold_pct=10.0)
        surges = [a for a in anomalies if a["change_pct"] > 10]
        return len(surges) > 0

    def competitor_price_surge_data():
        anomalies = _price_monitor.detect_anomalies(threshold_pct=10.0)
        surges = [a for a in anomalies if a["change_pct"] > 10]
        return {
            "surge_count": len(surges),
            "items": [{"product_id": a["product_id"], "platform": a["platform"], "change_pct": a["change_pct"], "old_price": a["old_price"], "new_price": a["new_price"]} for a in surges[:5]],
            "suggestion": "竞品涨价，可考虑跟进提价以提升利润空间",
        }

    triggers.append(DataTrigger(
        name="competitor_price_surge",
        data_source="price_monitor",
        condition_fn=competitor_price_surge_check,
        event_type=Events.COMPETITOR_PRICE_CHANGE,
        event_data_fn=competitor_price_surge_data,
        cooldown_seconds=600,
    ))

    # 7. 我方价格无竞争力触发器
    def our_price_uncompetitive_check():
        comparison = _price_monitor.get_price_comparison()
        overpriced = [c for c in comparison if c.get("price_status") == "overpriced"]
        return len(overpriced) > 0

    def our_price_uncompetitive_data():
        comparison = _price_monitor.get_price_comparison()
        overpriced = [c for c in comparison if c.get("price_status") == "overpriced"]
        return {
            "overpriced_count": len(overpriced),
            "items": [{"product_id": c["product_id"], "name": c["name"], "our_price": c["our_price"], "competitor_price": c["competitor_price"], "price_diff_pct": c["price_diff_pct"]} for c in overpriced[:5]],
            "suggestion": "我方价格高于竞品20%以上，建议降价或提升产品差异化价值",
        }

    triggers.append(DataTrigger(
        name="our_price_uncompetitive",
        data_source="price_monitor",
        condition_fn=our_price_uncompetitive_check,
        event_type=Events.COMPETITOR_PRICE_CHANGE,
        event_data_fn=our_price_uncompetitive_data,
        cooldown_seconds=900,
    ))

    # ─── v2.1.0 数据飞轮 triggers(把业务数据回流到记忆系统)───

    # 8. 广告表现优秀触发器(回流到 procedural_memory 作为成功案例)
    def excellent_ad_check():
        campaigns = _get_campaigns_with_metrics()
        excellent = [c for c in campaigns if c.get("roas", 0) > 5 and c.get("spend", 0) > 50]
        return len(excellent) > 0

    def excellent_ad_data():
        campaigns = _get_campaigns_with_metrics()
        excellent = [c for c in campaigns if c.get("roas", 0) > 5 and c.get("spend", 0) > 50]
        # 回流到 procedural_memory(成功案例)
        try:
            from services.memory import ProceduralMemory
            for c in excellent[:3]:
                ProceduralMemory.record_approach(
                    agent_name="marketing_agent",
                    task_type="ad_optimization",
                    approach=f"高 ROAS 投放模式:campaign={c.get('name', '')} platform={c.get('platform', '')} bid={c.get('bid', '')}",
                    success=True,
                    result_summary=f"ROAS={c.get('roas')}, ACOS={c.get('acos')}, Spend={c.get('spend')}, Revenue={c.get('revenue')}"
                )
        except Exception as e:
            logger.warning(f"[Trigger] excellent_ad_data reflow failed: {e}")
        return {
            "excellent_count": len(excellent),
            "items": [{"name": c.get("name"), "roas": c.get("roas"), "spend": c.get("spend")} for c in excellent[:5]],
            "reflow": "procedural_memory",
        }

    triggers.append(DataTrigger(
        name="excellent_ad_pattern",
        data_source="ad_metrics",
        condition_fn=excellent_ad_check,
        event_type=Events.AD_PERFORMANCE_DROP,  # 复用事件类型,语义为"值得关注"
        event_data_fn=excellent_ad_data,
        cooldown_seconds=3600,
    ))

    # 9. 高转化评论关键词触发器(回流到 semantic_memory 的 entity_memory)
    def positive_keyword_check():
        try:
            from services.agent_service import CommentService
            comments = CommentService.get_comments()
            positive = [c for c in comments if c.get("sentiment") == "positive"]
            return len(positive) >= 5
        except Exception as e:
            logger.debug(f"[Trigger] positive_keyword_check failed: {e}")
            return False

    def positive_keyword_data():
        try:
            from services.agent_service import CommentService
            comments = CommentService.get_comments()
            positive = [c for c in comments if c.get("sentiment") == "positive"]
            # 回流到 semantic_memory 的 entity_memory(把高频正面关键词作为实体记忆)
            try:
                from services.memory import SemanticMemory
                # 提取关键词(简化:取评论前 50 字符作为标签)
                keywords = {}
                for c in positive[:20]:
                    text = (c.get("content") or "")[:50]
                    keywords[text] = keywords.get(text, 0) + 1
                # 写入 entity_memory 作为"positive_review_keyword"实体
                for kw, count in sorted(keywords.items(), key=lambda x: -x[1])[:5]:
                    if count >= 2:
                        # 注:SemanticMemory 的 entity_memory 表通过 ensure_tables + 内部方法访问
                        # 此处简化:用 _execute 直接 INSERT
                        SemanticMemory.ensure_table()
                        with SemanticMemory.db_conn() as conn:
                            conn.execute(
                                """INSERT INTO entity_memory
                                   (user_id, entity_type, entity_id, entity_name, summary, tags, last_referenced_at, reference_count)
                                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                ("default", "positive_review_keyword", f"kw_{abs(hash(kw)) % 10000}",
                                 kw[:80], f"正面评论高频关键词,出现 {count} 次",
                                 "[]", time.time(), count),
                            )
                            conn.commit()
            except Exception as e:
                logger.warning(f"[Trigger] positive_keyword semantic reflow failed: {e}")
            return {
                "positive_count": len(positive),
                "top_keywords": list(keywords.items())[:5] if 'keywords' in dir() else [],
                "reflow": "semantic_memory",
            }
        except Exception as e:
            logger.warning(f"[Trigger] positive_keyword_data failed: {e}")
            return {"error": str(e)}

    triggers.append(DataTrigger(
        name="positive_keyword_pattern",
        data_source="comments",
        condition_fn=positive_keyword_check,
        event_type=Events.COMMENT_NEGATIVE,  # 复用,语义为"评论值得关注"
        event_data_fn=positive_keyword_data,
        cooldown_seconds=3600,
    ))

    # 10. 高复购订单触发器(回流到 procedural_memory 作为客户成功模式)
    def high_repeat_purchase_check():
        try:
            from models.database import database
            # 查询有 2 次以上购买的客户
            with database.get_connection() as conn:
                cursor = conn.execute(
                    """SELECT customer_id, COUNT(*) AS order_count, SUM(total_amount) AS total
                       FROM orders
                       WHERE customer_id IS NOT NULL AND customer_id != ''
                         AND status NOT IN ('cancelled')
                       GROUP BY customer_id
                       HAVING order_count >= 2
                       LIMIT 50"""
                )
                rows = cursor.fetchall()
                return len(rows) > 0
        except Exception as e:
            logger.debug(f"[Trigger] high_repeat_purchase_check failed: {e}")
            return False

    def high_repeat_purchase_data():
        try:
            from models.database import database
            with database.get_connection() as conn:
                cursor = conn.execute(
                    """SELECT customer_id, COUNT(*) AS order_count, SUM(total_amount) AS total
                       FROM orders
                       WHERE customer_id IS NOT NULL AND customer_id != ''
                         AND status NOT IN ('cancelled')
                       GROUP BY customer_id
                       HAVING order_count >= 2
                       ORDER BY order_count DESC
                       LIMIT 10"""
                )
                rows = cursor.fetchall()
            # 回流到 procedural_memory(成功客户模式)
            try:
                from services.memory import ProceduralMemory
                for r in rows[:3]:
                    customer_id, order_count, total = r
                    ProceduralMemory.record_approach(
                        agent_name="customer_service_agent",
                        task_type="customer_retention",
                        approach=f"高复购客户模式:customer={customer_id} orders={order_count} total={total}",
                        success=True,
                        result_summary=f"该客户复购 {order_count} 次,累计消费 {total},可作为高价值客户档案"
                    )
            except Exception as e:
                logger.warning(f"[Trigger] high_repeat_purchase reflow failed: {e}")
            return {
                "high_repeat_count": len(rows),
                "items": [{"customer_id": r[0], "order_count": r[1], "total": r[2]} for r in rows[:5]],
                "reflow": "procedural_memory",
            }
        except Exception as e:
            logger.warning(f"[Trigger] high_repeat_purchase_data failed: {e}")
            return {"error": str(e)}

    triggers.append(DataTrigger(
        name="high_repeat_purchase_pattern",
        data_source="orders",
        condition_fn=high_repeat_purchase_check,
        event_type=Events.STOCK_LOW,  # 复用事件类型,语义为"业务值得关注"
        event_data_fn=high_repeat_purchase_data,
        cooldown_seconds=7200,
    ))

    return triggers


# ─── 触发器调度器 ─────────────────────────────────────────

class TriggerScheduler:
    """触发器定时调度"""

    def __init__(self):
        self.triggers: list[DataTrigger] = []

    def register(self, trigger: DataTrigger):
        """注册触发器"""
        self.triggers.append(trigger)
        logger.info(f"[TriggerScheduler] Registered: {trigger.name}")

    async def run_check_cycle(self):
        """执行一轮触发器检查（并发+超时保护）"""
        results = []
        tasks = []

        async def check_with_timeout(trigger, timeout=30):
            try:
                triggered = await asyncio.wait_for(trigger.check(), timeout=timeout)
                return {"name": trigger.name, "triggered": triggered}
            except asyncio.TimeoutError:
                logger.error(f"[TriggerScheduler] {trigger.name} timed out after {timeout}s")
                return {"name": trigger.name, "triggered": False, "error": "timeout"}
            except Exception as e:
                logger.error(f"[TriggerScheduler] {trigger.name} error: {e}")
                return {"name": trigger.name, "triggered": False, "error": str(e)}

        for trigger in self.triggers:
            tasks.append(check_with_timeout(trigger))

        results = await asyncio.gather(*tasks)
        return list(results)

    def get_status(self) -> list[dict]:
        """获取触发器状态"""
        return [
            {
                "name": t.name,
                "enabled": t.enabled,
                "data_source": t.data_source,
                "event_type": t.event_type,
                "is_active": t._is_active,
                "cooldown_remaining": int(max(0, t.cooldown_seconds - (time.time() - t._last_triggered))) if t._last_triggered else 0,
            }
            for t in self.triggers
        ]


# ─── 全局实例 ─────────────────────────────────────────

import time
trigger_scheduler = TriggerScheduler()

# 触发器延迟初始化，避免模块导入时的副作用
_triggers_initialized = False

def init_triggers():
    """初始化预定义触发器（延迟注册，避免模块导入时副作用）"""
    global _triggers_initialized
    if _triggers_initialized:
        return
    for _trigger in create_triggers():
        trigger_scheduler.register(_trigger)
    _triggers_initialized = True

# 兼容性：首次访问时自动初始化
init_triggers()
