"""Evidence-based replenishment proposals and verified local purchase drafts."""
import asyncio
import math
from datetime import datetime, timezone

from services.agent_runtime import current_session


def collect_proposal(context):
    from models.database import DatabaseManager
    from services.supply_chain import supply_chain_db  # ensures lifecycle columns
    if context.get("store_id"):
        raise ValueError("当前库存数据没有店铺隔离字段，暂不支持按店铺执行补货；请指定商品与仓库")
    horizon = context.get("horizon_days", 14)
    lead = context.get("lead_time_days", 0)
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 90:
        raise ValueError("覆盖天数必须为 1 到 90 的整数")
    if isinstance(lead, bool) or not isinstance(lead, int) or not 0 <= lead <= 180:
        raise ValueError("交期必须为 0 到 180 的整数")
    conn = DatabaseManager()._get_conn()
    query = """SELECT i.*,p.cost,p.platform FROM inventory i LEFT JOIN products p ON p.product_id=i.product_id WHERE 1=1"""
    args = []
    for key, field in (("product_id", "i.product_id"), ("warehouse", "COALESCE(i.warehouse,'')"), ("platform", "p.platform")):
        if key in context and context[key] is not None and (context[key] != "" or key == "warehouse"):
            query += f" AND {field}=?"
            args.append(context[key])
    rows = conn.execute(query + " ORDER BY i.id LIMIT 201", args).fetchall()
    if len(rows) > 200:
        raise ValueError("候选库存超过 200 条，请缩小商品或仓库范围")
    columns = [d[0] for d in conn.execute(query + " LIMIT 0", args).description]
    recommendations = []
    for row in rows:
        item = dict(zip(columns, row))
        pid, warehouse = item["product_id"], item.get("warehouse") or ""
        # SKU sales cannot safely be assigned to a warehouse if multiple records exist.
        warehouses = conn.execute("SELECT COUNT(*) FROM inventory WHERE product_id=?", (pid,)).fetchone()[0]
        count, units = conn.execute("""SELECT COUNT(*),COALESCE(SUM(quantity),0) FROM orders
            WHERE product_id=? AND date(COALESCE(order_date,created_at))>=date('now','-30 days')
            AND date(COALESCE(order_date,created_at))<=date('now')
            AND status NOT IN ('cancelled','refunded','returned')""", (pid,)).fetchone()
        in_transit = conn.execute("""SELECT COALESCE(SUM(quantity-COALESCE(received_quantity,0)),0) FROM purchase_orders
            WHERE product_id=? AND COALESCE(warehouse,'')=? AND status IN ('confirmed','in_transit','partially_received')""",
            (pid, warehouse)).fetchone()[0]
        quantity, point = int(item["quantity"] or 0), int(item["reorder_point"] or 0)
        daily = units / 30 if count and warehouses == 1 else None
        target = max(point * 2, math.ceil(daily * (horizon + lead)) + point) if daily is not None else point * 2
        reorder = max(0, target - quantity - max(0, in_transit))
        if not reorder:
            continue
        cost = item.get("cost")
        if cost is not None and (not math.isfinite(cost) or cost < 0):
            cost = None
        recommendations.append({
            "inventory_id": item["id"], "product_id": pid, "product_name": item["product_name"],
            "warehouse": warehouse, "quantity": reorder, "expected_quantity": quantity,
            "reorder_point": point, "in_transit": in_transit,
            "daily_sales": round(daily, 3) if daily is not None else None,
            "unit_cost": cost, "estimated_cost": round(cost * reorder, 2) if cost is not None else None,
            "basis": "近30天销量、覆盖期和安全库存" if daily is not None else "安全库存规则；销量缺失或无法分配到仓库",
            "evidence": {"observed_at": datetime.now(timezone.utc).isoformat(), "window_days": 30,
                         "order_count": count, "units_sold": units, "target_quantity": target,
                         "source": "inventory/orders/purchase_orders/products"},
        })
    return {"items": recommendations, "horizon_days": horizon, "lead_time_days": lead,
            "summary": f"已核对 {len(rows)} 条库存，生成 {len(recommendations)} 条补货建议。采购草稿需审批后保存。",
            "scope": "local", "cost_currency": None,
            "limitations": ["采购成本表未记录币种，不能跨商品合计金额", "缺少销量时采用安全库存规则，不生成虚构预测"]}


def validate_proposal(items):
    from models.database import DatabaseManager
    conn = DatabaseManager()._get_conn()
    for item in items:
        row = conn.execute("SELECT quantity,reorder_point FROM inventory WHERE id=? AND product_id=? AND COALESCE(warehouse,'')=?",
                           (item["inventory_id"], item["product_id"], item["warehouse"])).fetchone()
        transit = conn.execute("""SELECT COALESCE(SUM(quantity-COALESCE(received_quantity,0)),0) FROM purchase_orders
            WHERE product_id=? AND COALESCE(warehouse,'')=? AND status IN ('confirmed','in_transit','partially_received')""",
            (item["product_id"], item["warehouse"])).fetchone()[0]
        cost_row = conn.execute("SELECT cost FROM products WHERE product_id=?", (item["product_id"],)).fetchone()
        cost = cost_row[0] if cost_row else None
        if cost is not None and (not math.isfinite(cost) or cost < 0):
            cost = None
        observed = datetime.fromisoformat(item["evidence"]["observed_at"])
        if (datetime.now(timezone.utc) - observed).total_seconds() > 86400:
            raise ValueError("补货提案已超过24小时，请重新分析并审批")
        if row != (item["expected_quantity"], item["reorder_point"]) or transit != item["in_transit"] or cost != item["unit_cost"]:
            raise ValueError("库存、在途采购或采购成本已变化，请重新分析并审批新的补货任务")


async def save_purchase_draft(item, request_key, owner):
    from services.action_executor import execute_action
    from services.supply_chain import supply_chain_db
    params = {"product_id": item["product_id"], "product_name": item["product_name"],
              "quantity": item["quantity"], "warehouse": item["warehouse"],
              "unit_cost": item["unit_cost"] if item["unit_cost"] is not None else 0}
    result = await execute_action({"type": "create_purchase_order", "params": params}, agent="replenishment",
                                 user_id=owner, force_execute=True, request_key=request_key)
    if not result.get("ok") or not result.get("executed"):
        return {"status": "verification_required", "message": "采购草稿保存结果需要核验", "receipt": result}
    order_id = result["result"]["order_id"]
    actual = supply_chain_db.get_purchase_order(order_id)
    if (actual.get("product_id"), actual.get("quantity"), actual.get("warehouse"), actual.get("status")) != (
            item["product_id"], item["quantity"], item["warehouse"], "draft"):
        return {"status": "verification_required", "message": "采购草稿回读核验未通过", "order_id": order_id}
    return {"order_id": order_id, "verified": True, "cost_unknown": item["unit_cost"] is None}


async def execute_replenishment(run, store):

    run_id, lease = run["id"], run["lease_owner"]
    checkpoint = run["checkpoint"]
    session = current_session.get()
    if not checkpoint.get("proposal"):
        proposal = await asyncio.to_thread(collect_proposal, run["context"])
        checkpoint = {"proposal": proposal, "approved": False, "orders": []}
        artifact_id = store.artifact(run_id, "replenishment_proposal", proposal, lease)
        checkpoint["proposal_artifact_id"] = artifact_id
        store.checkpoint(run_id, lease, checkpoint)
        store.emit(run_id, "data_card", {"data": proposal}, lease)
        if not proposal["items"]:
            return "completed", {**proposal, "artifacts": [artifact_id], "orders": []}
        return "waiting_approval", {**proposal, "artifacts": [artifact_id]}
    if not checkpoint.get("approved"):
        return "waiting_approval", checkpoint["proposal"]
    items = checkpoint["proposal"]["items"]
    # Revalidate the entire approved batch before the first write.
    await asyncio.to_thread(validate_proposal, items[len(checkpoint.get("orders", [])):])
    for item in items[len(checkpoint.get("orders", [])):]:
        if session:
            session.check()
        checkpoint["write_started"] = True
        store.checkpoint(run_id, lease, checkpoint)
        result = await save_purchase_draft(item, f"run:{run_id}:inventory:{item['inventory_id']}", run["owner"])
        if result.get("status") == "verification_required":
            return "verification_required", {**result, "orders": checkpoint.get("orders", [])}
        order_id = result["order_id"]
        checkpoint.setdefault("orders", []).append(result)
        checkpoint["write_started"] = False
        store.checkpoint(run_id, lease, checkpoint)
        store.emit(run_id, "progress", {"content": f"采购草稿 {order_id} 已保存并核验", "order_id": order_id}, lease)
    result = {"summary": f"已保存并核验 {len(checkpoint['orders'])} 张本地采购草稿，尚未向供应商下单。",
              "orders": checkpoint["orders"], "scope": "local", "proposal": checkpoint["proposal"]}
    store.artifact(run_id, "purchase_draft_receipts", result, lease)
    return "completed", result
