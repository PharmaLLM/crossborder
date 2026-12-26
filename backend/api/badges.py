from fastapi import APIRouter
from services.agent_service import CommentService
from services.supply_chain import supply_chain_db
from services.customer_service import customer_service_db
from utils.cache import dashboard_cache

router = APIRouter()

@router.get("/api/badges/count")
@dashboard_cache.cached(ttl=15, key_prefix="badge_count")
async def get_badge_counts():
    comments = CommentService.get_comments()
    total_comments = len(comments)
    replied = sum(1 for c in comments if c.get("replied", False))
    pending_comments = total_comments - replied
    negative = sum(1 for c in comments if c.get("sentiment") == "negative")
    low_stock = supply_chain_db.get_low_stock_alerts()
    open_tickets = customer_service_db.get_tickets()
    open_ticket_count = len([t for t in open_tickets if t.get("status") in ["open", "pending"]]) if open_tickets else 0
    notifications = negative + open_ticket_count
    return {
        "notifications": notifications,
        "cs_tickets": open_ticket_count,
        "pendingComments": pending_comments,
        "negativeComments": negative,
        "lowStock": len(low_stock),
    }
