"""Proactive Agent — 让系统从「被动回答」进化为「主动预警」。

跨境电商运营的核心痛点不是「问了答不上」, 而是「出问题了没人提醒」:
低库存断货、广告 ACOS 飙升、差评突增、合规风险。这些本可由系统周期性
扫描真实业务数据后主动推送。

本服务复用既有基础设施, 不重复造轮子:
- 周期触发: 注册到 services.scheduler 的 proactive_scan handler(APScheduler)。
- 真实数据: 直接调用 services.tools.TOOL_FUNCTIONS 里的 check_inventory_status /
  check_ad_performance / analyze_comments(都是真实业务查询)。
- 主动推送: 经 websocket.notify_* 广播到前端会话(已有 ConnectionManager.broadcast)。

检测出的每条预警都是结构化 dict, 前端可渲染为可点击的预警卡片,
甚至附带「一键处理」动作(走 action_executor 闭环)。
"""
from __future__ import annotations

from typing import Any

from loguru import logger

try:
    from config.constants import (
        PROACTIVE_ENABLED,
        PROACTIVE_HIGH_ACOS_THRESHOLD,
        PROACTIVE_LOW_STOCK_THRESHOLD,
        PROACTIVE_MAX_ALERTS_PER_SCAN,
        PROACTIVE_NEGATIVE_COMMENT_RATIO,
    )
except Exception:  # 容错: 常量未就绪时给保守默认
    PROACTIVE_ENABLED = True
    PROACTIVE_HIGH_ACOS_THRESHOLD = 0.35
    PROACTIVE_LOW_STOCK_THRESHOLD = 10
    PROACTIVE_MAX_ALERTS_PER_SCAN = 5
    PROACTIVE_NEGATIVE_COMMENT_RATIO = 0.3


def _parse_inventory(text: str) -> list[dict]:
    """从 check_inventory_status 的文本结果中粗略解析低库存条目。"""
    alerts = []
    if not text:
        return alerts
    for line in text.splitlines():
        # 形如: 产品A | 库存: 3 | SKU: X  (不同实现格式不一, 兜底按关键字)
        low_markers = ("库存", "stock", "Inventory", "quantity", "qty")
        if any(m in line for m in low_markers):
            try:
                num = int("".join(ch for ch in line if ch.isdigit()))
            except ValueError:
                num = None
            if num is not None and num <= PROACTIVE_LOW_STOCK_THRESHOLD:
                alerts.append({
                    "level": "warning",
                    "category": "inventory",
                    "title": "低库存预警",
                    "detail": line.strip(),
                    "metric": num,
                })
    return alerts


def _parse_ad_acos(text: str) -> list[dict]:
    """从 check_ad_performance 文本里粗略解析高 ACOS 活动。"""
    alerts = []
    if not text:
        return alerts
    for line in text.splitlines():
        if "acos" in line.lower() or "ACOS" in line:
            try:
                # 抓取百分比数字
                pct = float("".join(ch for ch in line if ch.isdigit() or ch == "."))
                if pct >= PROACTIVE_HIGH_ACOS_THRESHOLD * 100:
                    alerts.append({
                        "level": "warning",
                        "category": "ad",
                        "title": "广告 ACOS 异常",
                        "detail": line.strip(),
                        "metric": pct / 100.0,
                    })
            except ValueError:
                continue
    return alerts


def _parse_comments(text: str) -> list[dict]:
    """从 analyze_comments 文本里粗略解析负向占比。"""
    alerts = []
    if not text:
        return alerts
    try:
        import re
        neg = re.search(r"负[向性][^:\：]*[:：]\s*(\d+)", text)
        total = re.search(r"总[数计][^:\：]*[:：]\s*(\d+)", text)
        if neg and total:
            ratio = int(neg.group(1)) / max(int(total.group(1)), 1)
            if ratio >= PROACTIVE_NEGATIVE_COMMENT_RATIO:
                alerts.append({
                    "level": "critical",
                    "category": "comment",
                    "title": "评论舆情预警",
                    "detail": f"负向评论占比 {ratio:.0%}, 超过阈值 {PROACTIVE_NEGATIVE_COMMENT_RATIO:.0%}",
                    "metric": ratio,
                })
    except Exception:
        pass
    return alerts


async def scan_once() -> list[dict]:
    """执行一次主动扫描, 返回命中的预警列表(结构化, 供前端渲染)。

    直接查询业务库并保留数据时间与判定依据。文本工具不会参与正式
    待办生成，避免正则猜测出的异常被当成业务事实。

    失败仅 warn, 不影响主流程(主动预警是增强能力, 不应因单点异常阻塞)。
    """
    if not PROACTIVE_ENABLED:
        return []

    alerts: list[dict] = []

    # 广告：只使用近 30 天且至少有 3 个数据日的聚合表现，避免一条历史记录持续报警。
    try:
        from models.database import database
        conn = database._get_conn()
        rows = conn.execute(
            """SELECT campaign_id, COUNT(*), SUM(spend), SUM(revenue), MAX(date)
               FROM ad_metrics
               WHERE date >= date('now', '-30 day')
               GROUP BY campaign_id
               HAVING COUNT(*) >= 3 AND SUM(spend) > 0 AND (SUM(revenue) / SUM(spend)) < 2.0"""
        ).fetchall()
        for r in rows:
            roas = (r[3] or 0) / r[2]
            alerts.append({
                "level": "warning",
                "category": "ad",
                "title": "广告 ROAS 偏低预警",
                "detail": f"广告活动 {r[0]} 在近 30 天 {r[1]} 个数据日消耗 {r[2]:.2f}、收入 {r[3]:.2f}，ROAS {roas:.2f}",
                "metric": roas,
                "campaign_id": r[0],
                "object_id": r[0],
                "rule": "roas_below_2_last_30d_min_3_days",
                "recommended_action": "查看广告诊断并创建人工变更清单",
                "evidence": {"window": "30d", "days": r[1], "spend": r[2], "revenue": r[3], "roas": round(roas, 2), "latest_data_at": r[4]},
            })
    except Exception as e:
        logger.warning(f"Proactive low-roas scan failed: {e}")

    # 1) 低库存: 与 _handle_supply_chain 同一判定口径
    try:
        from models.database import database
        conn = database._get_conn()
        rows = conn.execute(
            "SELECT product_id, product_name, quantity, reorder_point, warehouse "
            "FROM inventory WHERE quantity < reorder_point ORDER BY quantity ASC"
        ).fetchall()
        for r in rows:
            qty = r[2] or 0
            alerts.append({
                "level": "critical" if qty <= PROACTIVE_LOW_STOCK_THRESHOLD else "warning",
                "category": "inventory",
                "title": "低库存预警" if qty > 0 else "库存耗尽预警",
                "detail": f"{r[1]}（{r[0]}）库存 {qty}，安全水位 {r[3]}，仓库 {r[4] or '默认'}",
                "metric": qty,
                "sku": r[0],
                "object_id": f"{r[0]}:{r[4] or ''}",
                "rule": "quantity_below_reorder_point",
                "recommended_action": "核对在途与销量后创建采购草稿",
                "evidence": {"product_id": r[0], "warehouse": r[4] or "", "quantity": qty, "reorder_point": r[3]},
            })
    except Exception as e:
        logger.warning(f"Proactive low-stock scan failed: {e}")

    # 负面评论：一条未回复的负向评论就是明确的待办，无需猜测归属订单。
    try:
        from models.database import database
        conn = database._get_conn()
        rows = conn.execute("SELECT id, platform, content, timestamp FROM comments WHERE sentiment='negative' AND COALESCE(replied, 0)=0 ORDER BY timestamp DESC LIMIT 50").fetchall()
        for r in rows:
            alerts.append({
                "level": "high",
                "category": "comment",
                "title": "待处理负面评论",
                "detail": f"{r[1]} 评论：{(r[2] or '')[:120]}",
                "comment_id": r[0], "object_id": r[0], "rule": "negative_unreplied_comment",
                "recommended_action": "生成回复草稿并人工审核；无法发送时回填人工处理结果",
                "evidence": {"platform": r[1], "comment_id": r[0], "data_at": r[3]},
            })
    except Exception as e:
        logger.warning(f"Proactive negative-comment scan failed: {e}")

    # 去重(按 title+detail)
    seen = set()
    deduped = []
    for a in alerts:
        key = (a.get("title"), a.get("detail"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(a)

    return deduped


async def broadcast_alerts(alerts: list[dict]) -> None:
    """把预警经 WebSocket 主动推送到前端会话。"""
    if not alerts:
        return
    try:
        from websocket import notify_notification, notify_data_update
        for a in alerts:
            await notify_notification(
                title=a.get("title", "系统预警"),
                message=a.get("detail", ""),
            )
        # 同时推一份结构化数据, 前端可渲染为预警卡片
        await notify_data_update("proactive_alerts", {"alerts": alerts})
    except Exception as e:
        logger.warning(f"Broadcast proactive alerts failed: {e}")


async def proactive_scan_handler(params: dict | None = None) -> dict:
    """注册到 scheduler 的 handler, 由 APScheduler 周期调用。"""
    alerts = await scan_once()
    from services.operations_tasks import operations_task_store
    new_alerts, created, observed_keys = [], 0, set()
    for alert in alerts:
        task, is_new = operations_task_store.upsert_exception(alert)
        if alert.get("category") == "inventory" and not task.get("run_id"):
            # Only deterministic proposal preparation; approval never happens in a scan.
            try:
                import os
                from services.run_worker import default_budget, get_worker
                worker = get_worker()
                evidence = alert.get("evidence", {})
                run = worker.store.create(owner=os.getenv("AGENT_LOCAL_OWNER", "local_user"),
                    session_id=f"operations:{task['id']}", mode="replenishment",
                    prompt=f"核对运营待办 {task['id']} 的低库存，准备补货提案",
                    context={"product_id": evidence["product_id"], "warehouse": evidence.get("warehouse", ""),
                             "horizon_days": 14, "operational_task_id": task["id"]},
                    request_key=f"operations:{task['id']}:replenishment", budget=default_budget())
                operations_task_store.link_run(task["id"], run["id"])
                worker.start()
            except Exception as exc:
                logger.warning(f"Could not prepare proposal for task {task['id']}: {exc}")
        if is_new:
            created += 1
            new_alerts.append(alert)
        observed_keys.add(task["dedupe_key"])
    recovered = operations_task_store.reconcile(observed_keys)
    # Only new work is pushed; refreshed evidence remains visible in the workbench.
    if new_alerts:
        await broadcast_alerts(new_alerts[:PROACTIVE_MAX_ALERTS_PER_SCAN])
    return {"scanned": True, "alerts": len(alerts), "new_tasks": created, "recovered_tasks": recovered}


def register_proactive_task(scheduler) -> None:
    """把主动扫描任务注册进调度器(幂等)。"""
    try:
        scheduler.register_handler("proactive_scan", proactive_scan_handler)
        from config.constants import PROACTIVE_SCAN_INTERVAL_MINUTES
        # 避免重复注册
        existing = {t.handler_name for t in scheduler._tasks.values()} if hasattr(scheduler, "_tasks") else set()
        if "proactive_scan" in existing:
            return
        scheduler.add_task(
            name="主动预警扫描",
            task_type=scheduler.TaskType.INTERVAL if hasattr(scheduler, "TaskType") else "interval",
            handler_name="proactive_scan",
            params={},
            trigger_config={"minutes": PROACTIVE_SCAN_INTERVAL_MINUTES},
            enabled=True,
        )
        logger.info("[Proactive] 已注册主动预警扫描任务")
    except Exception as e:
        logger.warning(f"[Proactive] 注册任务失败(非致命): {e}")
