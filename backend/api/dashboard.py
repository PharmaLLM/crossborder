from fastapi import APIRouter
from loguru import logger

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
async def dashboard_overview():
    from services.agent_service import CommentService
    from services.ad_optimization import ad_optimization_db
    from services.supply_chain import supply_chain_db
    from services.product_analysis import product_analysis_db
    from services.knowledge_base import _get_kb
    from services.guardrails import guardrails
    from services.approval import approval_engine
    from services.observability import trace_collector
    from agents.base import AgentRegistry
    import asyncio

    loop = asyncio.get_running_loop()

    try:
        comments, campaigns, stats, low_stock, products_stats, kb_result, agents_list, pending_approvals = await asyncio.gather(
            loop.run_in_executor(None, CommentService.get_comments),
            loop.run_in_executor(None, ad_optimization_db.get_campaigns),
            loop.run_in_executor(None, ad_optimization_db.get_stats),
            loop.run_in_executor(None, supply_chain_db.get_low_stock_alerts),
            loop.run_in_executor(None, supply_chain_db.get_stats),
            loop.run_in_executor(None, lambda: _get_kb().get_all()),
            loop.run_in_executor(None, lambda: [cls() for cls in AgentRegistry.get_all()]),
            loop.run_in_executor(None, lambda: approval_engine.get_pending()),
            return_exceptions=True,
        )

        negative = sum(1 for c in (comments or []) if c.get("sentiment") == "negative")
        pending = sum(1 for c in (comments or []) if not c.get("replied", False))

        return {
            "metrics": {
                "pendingComments": pending,
                "autoReplyRate": round((1 - pending / max(len(comments or []), 1)) * 100, 1),
                "activeSessions": 0,
                "adSpend": (stats or {}).get("totalSpend", 0),
                "acos": (stats or {}).get("avgACOS", 0),
                "roas": (stats or {}).get("avgROAS", 0),
            },
            "comments": {"total": len(comments or []), "negative": negative, "pending": pending},
            "ads": {"total_campaigns": len(campaigns or []), "stats": stats or {}},
            "inventory": {"low_stock_count": len(low_stock or []), "stats": products_stats or {}},
            "agents": [{"name": a.name, "description": a.description, "enabled": True} for a in (agents_list or []) if not isinstance(a, Exception)],
            "pending_approvals": pending_approvals if not isinstance(pending_approvals, Exception) else [],
            "guard_stats": trace_collector.get_metrics(),
            "kb_stats": {"total": kb_result.get("total", 0) if isinstance(kb_result, dict) else 0},
        }
    except Exception as e:
        logger.error(f"Dashboard overview failed: {e}")
        return {"error": str(e)}
