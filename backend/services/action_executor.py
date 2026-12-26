"""Execute only registered business operations and retain an honest, durable receipt."""
from __future__ import annotations

import asyncio
import json
import math
import uuid

from loguru import logger
from services.approval import RiskLevel, approval_engine
from services.action_store import ActionStore


_READONLY_ACTION_TOOLS = {
    name: name for name in (
        "check_inventory", "get_shipping_info", "check_ad_performance",
        "check_inventory_status", "analyze_comments", "get_dashboard_summary", "get_order_details",
    )
}


def _apply_create_purchase_order(params: dict) -> dict:
    from services.supply_chain import supply_chain_db
    order_id = supply_chain_db.create_purchase_order(
        product_id=params["product_id"],
        product_name=params.get("product_name") or params["product_id"],
        quantity=params["quantity"], supplier=params.get("supplier", ""),
        unit_cost=params.get("unit_cost", 0), warehouse=params.get("warehouse", ""),
    )
    return {"order_id": order_id, "message": f"采购草稿 {order_id} 已保存，尚未向供应商下单"}


def _apply_update_inventory(params: dict) -> dict:
    from services.supply_chain import supply_chain_db
    supply_chain_db.update_inventory(**params)
    return {"message": f"本地库存已更新：{params['product_id']} → {params['quantity']}；未同步平台库存"}


def _apply_log_optimization(params: dict) -> dict:
    from services.ad_optimization import ad_optimization_db
    ad_optimization_db.log_optimization(
        campaign_id=params["campaign_id"], action=params.get("action", "manual_note"),
        old_value=str(params.get("old_value", "")), new_value=str(params.get("new_value", "")),
        reason=params.get("reason", ""),
    )
    return {"message": "优化备注已保存；未修改平台广告"}


# Keep the tuple interface used by stream.py for action labels.
_WRITE_ACTION_TYPES = {
    "create_purchase_order": (_apply_create_purchase_order, False, RiskLevel.LOW, "保存采购草稿"),
    "reorder_product": (_apply_create_purchase_order, False, RiskLevel.LOW, "保存补货草稿"),
    "update_inventory": (_apply_update_inventory, True, RiskLevel.MEDIUM, "更新本地库存"),
    "adjust_inventory": (_apply_update_inventory, True, RiskLevel.MEDIUM, "调整本地库存"),
    "log_optimization": (_apply_log_optimization, False, RiskLevel.LOW, "保存优化备注"),
    "pause_campaign": (None, True, RiskLevel.HIGH, "暂停广告活动"),
    "adjust_budget": (None, True, RiskLevel.MEDIUM, "调整广告预算"),
    "update_bid": (None, True, RiskLevel.MEDIUM, "调整出价"),
    "optimize_campaign": (None, True, RiskLevel.MEDIUM, "优化广告活动"),
    "batch_update": (None, True, RiskLevel.HIGH, "批量更新"),
    "process_return": (None, True, RiskLevel.MEDIUM, "处理退货"),
    "reply_comment": (None, True, RiskLevel.MEDIUM, "发送评论回复"),
    "publish_post": (None, True, RiskLevel.MEDIUM, "发布内容"),
    "create_task": (None, False, RiskLevel.LOW, "创建任务"),
}


def _classify(action_type: str):
    if action_type in _READONLY_ACTION_TOOLS or action_type.startswith(
        ("get_", "check_", "query_", "analyze_", "list_", "search_")
    ):
        return "read", _READONLY_ACTION_TOOLS.get(action_type, action_type)
    return "write", _WRITE_ACTION_TYPES.get(action_type, (None, True, RiskLevel.HIGH, action_type))


def validate_action(action_type: str, params: dict) -> dict:
    """Validate before approval and again immediately before a write."""
    values = dict(params)
    if action_type in ("create_purchase_order", "reorder_product", "update_inventory", "adjust_inventory"):
        if not isinstance(values.get("product_id"), str) or not values["product_id"].strip():
            raise ValueError("请指定商品 ID")
        values["product_id"] = values["product_id"].strip()
        quantity = values.get("quantity")
        minimum = 1 if action_type in ("create_purchase_order", "reorder_product") else 0
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < minimum:
            raise ValueError(f"数量必须为不小于 {minimum} 的整数")
        if "unit_cost" in values:
            cost = values["unit_cost"]
            if isinstance(cost, bool) or not isinstance(cost, (float, int)) or not math.isfinite(cost) or cost < 0:
                raise ValueError("采购单价必须为有效的非负数")
        if "reorder_point" in values:
            point = values["reorder_point"]
            if isinstance(point, bool) or not isinstance(point, int) or point < 0:
                raise ValueError("安全库存必须为非负整数")
    if action_type == "log_optimization" and not values.get("campaign_id"):
        raise ValueError("请指定广告活动 ID")
    return values


async def execute_action(action: dict, agent: str = "chat", user_id: str = None,
                         force_execute: bool = False, request_key: str | None = None) -> dict:
    action_type = action.get("type", "")
    params = action.get("params") or {}
    if not isinstance(params, dict):
        return {"ok": False, "error": "动作参数必须为对象"}
    kind, target = _classify(action_type)
    if kind == "read":
        from services.tools import TOOL_FUNCTIONS
        tool_fn = TOOL_FUNCTIONS.get(target)
        if tool_fn is None:
            return {"ok": False, "error": f"未找到工具: {target}"}
        try:
            result = await asyncio.to_thread(tool_fn, **_safe_kwargs(tool_fn, params))
            if isinstance(result, str):
                try:
                    parsed = json.loads(result)
                    if isinstance(parsed, dict) and parsed.get("error"):
                        return {"ok": False, "kind": "read", "error": str(parsed["error"])}
                except json.JSONDecodeError:
                    pass
            return {"ok": True, "kind": "read", "type": action_type, "result": str(result)[:4000]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    fn, needs_approval, risk, label = target
    if fn is None:
        return {"ok": False, "kind": "unsupported", "status": "unsupported", "executed": False,
                "error": f"{label or action_type}尚未接入真实执行能力，请在对应业务页面或平台人工处理"}
    try:
        params = validate_action(action_type, params)
        if action_type in ("update_inventory", "adjust_inventory") and not force_execute:
            from models.database import DatabaseManager
            conn = DatabaseManager()._get_conn()
            query = "SELECT quantity, COALESCE(warehouse, '') FROM inventory WHERE product_id = ?"
            args = [params["product_id"]]
            if params.get("warehouse") is not None:
                query += " AND COALESCE(warehouse, '') = ?"
                args.append(params["warehouse"])
            rows = conn.execute(query, args).fetchall()
            if len(rows) != 1:
                raise ValueError("请指定唯一的商品和仓库库存记录")
            params = {**params, "expected_quantity": rows[0][0], "warehouse": rows[0][1]}
        key = request_key or str(uuid.uuid4())
        store = ActionStore()
        claimed, previous = store.claim(key, {"type": action_type, "params": action.get("params") or {}, "agent": agent,
                                               "user_id": user_id, "force_execute": force_execute,
                                               "requires_confirmation": bool(action.get("requires_confirmation", False))})
        if not claimed:
            return {**previous, "request_key": key, "replayed": True}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}

    try:
        if (needs_approval or action.get("requires_confirmation", False)) and not force_execute:
            approval = await approval_engine.request_approval(
                agent=agent, action_type=action_type, description=action.get("description") or label,
                params=params, risk_level=RiskLevel.MEDIUM if risk == RiskLevel.LOW else risk,
            )
            result = {"ok": True, "kind": "approval", "type": action_type, "approval_id": approval.id,
                      "status": approval.status.value, "executed": False, "message": "已提交审批，尚未执行"}
        else:
            applied = await asyncio.to_thread(fn, params)
            result = {"ok": True, "kind": "write", "type": action_type, "status": "saved_locally",
                      "executed": True, "scope": "local", "message": applied["message"], "result": applied}
    except Exception as exc:
        logger.exception(f"Action {action_type} failed")
        result = {"ok": False, "kind": "write", "status": "failed", "executed": False, "error": str(exc)}
    result["request_key"] = key
    # A failed receipt leaves a pending claim. Never silently repeat the business write.
    store.finish(key, result)
    return result


def _safe_kwargs(tool_fn, params: dict) -> dict:
    import inspect
    allowed = inspect.signature(tool_fn).parameters
    return {key: value for key, value in params.items() if key in allowed}
