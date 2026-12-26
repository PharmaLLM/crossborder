from fastapi import APIRouter, HTTPException
from services.supply_chain import supply_chain_db

router = APIRouter()

@router.get("/api/supply-chain/inventory")
async def get_inventory(limit: int = 50):
    return supply_chain_db.get_inventory(limit)

@router.get("/api/supply-chain/inventory/alerts")
async def get_low_stock_alerts():
    return supply_chain_db.get_low_stock_alerts()

@router.post("/api/supply-chain/inventory")
async def add_inventory(product_id: str, product_name: str, quantity: int, warehouse: str = "", reorder_point: int = 10):
    supply_chain_db.add_inventory(product_id, product_name, quantity, warehouse, reorder_point)
    return {"status": "ok"}

@router.get("/api/supply-chain/forecasts")
async def get_sales_forecasts(product_id: str = "", limit: int = 30):
    return supply_chain_db.get_forecasts(product_id, limit)

@router.post("/api/supply-chain/purchase-orders")
async def create_purchase_order(product_id: str, product_name: str, quantity: int, supplier: str = "", unit_cost: float = 0, warehouse: str = ""):
    try:
        order_id = supply_chain_db.create_purchase_order(product_id, product_name, quantity, supplier, unit_cost, warehouse)
        return {"order_id": order_id, "status": "draft", "message": "采购草稿已保存，尚未向供应商提交"}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@router.get("/api/supply-chain/purchase-orders")
async def get_purchase_orders(status: str = "all", limit: int = 50):
    return supply_chain_db.get_purchase_orders(status, limit)

@router.get("/api/supply-chain/purchase-orders/{order_id}")
async def get_purchase_order(order_id: str):
    item = supply_chain_db.get_purchase_order(order_id)
    if not item:
        raise HTTPException(404, "采购记录不存在")
    return {"data": item}

@router.post("/api/supply-chain/purchase-orders/{order_id}/transition")
async def transition_purchase_order(order_id: str, status: str, cancel_reason: str = ""):
    try:
        return {"data": supply_chain_db.transition_purchase_order(order_id, status, cancel_reason)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@router.post("/api/supply-chain/purchase-orders/{order_id}/receive")
async def receive_purchase_order(order_id: str, received_quantity: int, warehouse: str | None = None):
    try:
        return {"data": supply_chain_db.receive_purchase_order(order_id, received_quantity, warehouse)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@router.get("/api/supply-chain/stats")
async def get_supply_chain_stats():
    return supply_chain_db.get_stats()
