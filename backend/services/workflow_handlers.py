import json
from loguru import logger
from services.workflow_engine import workflow_engine


def register_workflow_handlers():
    from services.agent_service import CommentService
    from services.supply_chain import supply_chain_db
    from services.ad_optimization import ad_optimization_db
    from services.product_analysis import product_analysis_db

    async def analyze_sentiment(params: dict, context: dict) -> dict:
        comment_id = context.get("comment_id", "")
        content = context.get("comment_content", "")
        platform = context.get("comment_platform", "tiktok")
        language = context.get("comment_language", "en")
        if not content:
            comments = CommentService.get_comments(limit=10)
            negative = [c for c in comments if c.get("sentiment") == "negative"]
            context["negative_count"] = len(negative)
            context["total_analyzed"] = len(comments)
            return {"negative_count": len(negative), "total_analyzed": len(comments)}
        result = CommentService.analyze_comment(
            comment_id=comment_id,
            content=content,
            platform=platform,
            language=language,
        )
        context.update(result)
        return result

    async def generate_reply(params: dict, context: dict) -> dict:
        comment_id = context.get("comment_id", "")
        sentiment = context.get("sentiment", "neutral")
        if sentiment == "negative":
            reply = CommentService.send_reply(comment_id)
            context["reply_sent"] = reply.get("success", False)
            return reply
        return {"note": "Non-negative comment, no auto-reply needed"}

    async def analyze_trend(params: dict, context: dict) -> dict:
        trends = product_analysis_db.get_trends()
        declining = [t for t in trends if t.get("trend_direction") == "declining"]
        context["trend"] = "declining" if declining else "stable"
        context["declining_count"] = len(declining)
        return {"trend": context["trend"], "declining_count": len(declining)}

    async def check_inventory(params: dict, context: dict) -> dict:
        alerts = supply_chain_db.get_low_stock_alerts()
        context["low_stock_items"] = alerts
        return {"low_stock_count": len(alerts), "items": alerts[:5]}

    async def scan_performance(params: dict, context: dict) -> dict:
        campaigns = ad_optimization_db.get_campaigns()
        stats = ad_optimization_db.get_stats()
        context["total_campaigns"] = len(campaigns)
        context["avg_roas"] = stats.get("avgROAS", 0)
        context["avg_acos"] = stats.get("avgACOS", 0)
        return {"total_campaigns": len(campaigns), "stats": stats}

    async def identify_low_performers(params: dict, context: dict) -> dict:
        campaigns = ad_optimization_db.get_campaigns()
        low_performers = []
        for c in campaigns:
            cid = c.get("campaign_id", "")
            metrics = ad_optimization_db.get_metrics(cid, limit=1)
            if metrics:
                m = metrics[0]
                if m.get("roas", 0) < 2.0 or m.get("acos", 0) > 35:
                    low_performers.append({
                        "name": c.get("name", ""),
                        "campaign_id": cid,
                        "roas": m.get("roas", 0),
                        "acos": m.get("acos", 0),
                    })
        context["low_performers"] = low_performers
        context["acos"] = max([lp["acos"] for lp in low_performers], default=0)
        context["roas"] = min([lp["roas"] for lp in low_performers], default=0)
        return {"low_performers_count": len(low_performers), "details": low_performers[:5]}

    async def optimize_keywords(params: dict, context: dict) -> dict:
        return {"status": "manual_required", "message": "广告关键词修改尚未接入真实平台；请在广告后台核对搜索词后处理",
                "campaigns": context.get("low_performers", []), "executed": False}

    async def adjust_budget(params: dict, context: dict) -> dict:
        return {"status": "manual_required", "message": "广告预算修改尚未接入真实平台，请人工核对并调整", "executed": False}

    async def forecast_demand(params: dict, context: dict) -> dict:
        import asyncio
        from services.replenishment import collect_proposal
        proposal = await asyncio.to_thread(collect_proposal, context)
        context["replenishment_proposal"] = proposal
        context["replenishment_count"] = len(proposal["items"])
        return {"replenishment_proposal": proposal, "replenishment_count": len(proposal["items"])}

    async def create_purchase_order(params: dict, context: dict) -> dict:
        import asyncio
        from services.replenishment import validate_proposal, save_purchase_draft
        items = context.get("replenishment_proposal", {}).get("items", [])
        if not items:
            raise ValueError("缺少已审批的补货提案，请重新分析")
        await asyncio.to_thread(validate_proposal, items)
        orders = []
        for item in items:
            receipt = await save_purchase_draft(item,
                f"{context['_workflow_step_key']}:inventory:{item['inventory_id']}", "workflow")
            if receipt.get("status") == "verification_required":
                return {**receipt, "orders": orders}
            orders.append(receipt)
        return {"orders": orders, "created_orders": [order["order_id"] for order in orders],
                "message": "本地采购草稿已保存并核验，尚未向供应商下单"}

    workflow_engine.register_action("analyze_sentiment", analyze_sentiment)
    workflow_engine.register_action("generate_reply", generate_reply)
    workflow_engine.register_action("analyze_trend", analyze_trend)
    workflow_engine.register_action("check_inventory", check_inventory)
    workflow_engine.register_action("scan_performance", scan_performance)
    workflow_engine.register_action("identify_low_performers", identify_low_performers)
    workflow_engine.register_action("optimize_keywords", optimize_keywords)
    workflow_engine.register_action("adjust_budget", adjust_budget)
    workflow_engine.register_action("forecast_demand", forecast_demand)
    workflow_engine.register_action("create_purchase_order", create_purchase_order)

    logger.info(f"Registered {10} workflow action handlers")
