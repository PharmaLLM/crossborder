from fastapi import APIRouter, Query
from models.database import DatabaseManager

router = APIRouter()


@router.get("/api/orders")
async def list_orders(
    platform: str = "",
    status: str = "",
    customer_id: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    mgr = DatabaseManager()
    conn = mgr._get_conn()
    conditions = []
    params = []
    if platform and platform != "all":
        conditions.append("platform = ?")
        params.append(platform)
    if status and status != "all":
        conditions.append("status = ?")
        params.append(status)
    if customer_id:
        conditions.append("customer_id = ?")
        params.append(customer_id)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])
    cursor = conn.execute(
        f"SELECT * FROM orders{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        params,
    )
    columns = [desc[0] for desc in cursor.description]
    orders = [dict(zip(columns, row)) for row in cursor.fetchall()]
    count_row = conn.execute(f"SELECT COUNT(*) FROM orders{where}", params[:-2]).fetchone()
    return {"success": True, "data": orders, "total": count_row[0]}


@router.get("/api/orders/{order_id}")
async def get_order(order_id: str):
    mgr = DatabaseManager()
    conn = mgr._get_conn()
    cursor = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,))
    columns = [desc[0] for desc in cursor.description]
    row = cursor.fetchone()
    if not row:
        return {"success": False, "error": "Order not found"}
    return {"success": True, "data": dict(zip(columns, row))}


@router.get("/api/orders/stats/summary")
async def orders_stats():
    mgr = DatabaseManager()
    conn = mgr._get_conn()
    total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    by_status = conn.execute(
        "SELECT status, COUNT(*) as cnt FROM orders GROUP BY status"
    ).fetchall()
    by_platform = conn.execute(
        "SELECT platform, COUNT(*) as cnt FROM orders GROUP BY platform"
    ).fetchall()
    amounts = conn.execute(
        "SELECT UPPER(COALESCE(NULLIF(currency, ''), 'UNKNOWN')), SUM(total_amount) FROM orders "
        "WHERE LOWER(status) NOT IN ('cancelled', 'canceled') GROUP BY UPPER(COALESCE(NULLIF(currency, ''), 'UNKNOWN'))"
    ).fetchall()
    revenue_by_currency = {row[0]: round(row[1] or 0, 2) for row in amounts}
    single_currency = next(iter(revenue_by_currency)) if len(revenue_by_currency) == 1 else None
    revenue = revenue_by_currency.get(single_currency) if single_currency != 'UNKNOWN' else None
    return {
        "success": True,
        "data": {
            "total_orders": total,
            "total_revenue": revenue,
            "currency": single_currency,
            "revenue_by_currency": revenue_by_currency,
            "aggregation_note": "原币分别汇总，未进行汇率换算；销售额不等于利润",
            "by_status": {r[0]: r[1] for r in by_status},
            "by_platform": {r[0]: r[1] for r in by_platform},
        },
    }
