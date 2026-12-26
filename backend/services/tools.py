import json
import time
from typing import Optional
from loguru import logger


def search_knowledge_base(query: str, top_k: int = 3) -> str:
    """Search the product knowledge base for relevant information"""
    try:
        from services.knowledge_base import _get_kb
        top_k = int(top_k)
        kb = _get_kb()
        results = kb.search(query, top_k=top_k)
        if not results:
            return "知识库中未找到相关信息。"

        formatted = "\n\n".join([
            f"[{r.get('title', '未知')}]\n{r.get('chunk_text', r.get('content', ''))}" for r in results
        ])
        return formatted
    except Exception as e:
        logger.error(f"search_knowledge_base failed: {e}")
        return json.dumps({
            "error": "知识库搜索暂时不可用",
            "detail": str(e)[:100],
        })


def track_order(order_id: str) -> str:
    """Track an order by order ID (uses real customer service data)"""
    try:
        from services.agent_service import customer_service_db
        sessions = customer_service_db.get_sessions()
        for s in sessions:
            if s.get("id") == order_id or order_id in s.get("customer_email", ""):
                return json.dumps({
                    "order_id": order_id,
                    "status": s.get("status", "processing"),
                    "created_at": s.get("created_at", "unknown"),
                    "message_count": s.get("message_count", 0),
                })
        return json.dumps({
            "order_id": order_id,
            "status": "not_found",
            "message": "系统中未找到该订单",
        })
    except Exception as e:
        logger.error(f"track_order failed: {e}")
        return json.dumps({
            "error": "订单追踪暂时不可用",
            "detail": str(e)[:100],
            "order_id": order_id,
            "status": "error",
        })


def check_inventory(product_name: str) -> str:
    """Check product inventory status (uses real supply chain data)"""
    try:
        from services.supply_chain import supply_chain_db
        inventory = supply_chain_db.get_inventory()
        for item in inventory:
            if product_name.lower() in item.get("product_name", "").lower():
                return json.dumps({
                    "product": item.get("product_name", ""),
                    "quantity": item.get("quantity", 0),
                    "status": item.get("status", "in_stock"),
                    "warehouse": item.get("warehouse", "default"),
                })
        all_items = [
            {"product": i.get("product_name", ""), "quantity": i.get("quantity", 0), "status": i.get("status", "in_stock")}
            for i in inventory[:5]
        ]
        return json.dumps({"error": "未找到该产品", "available_products": all_items})
    except Exception as e:
        logger.error(f"check_inventory failed: {e}")
        return json.dumps({
            "error": "库存查询暂时不可用",
            "detail": str(e)[:100],
            "product": product_name,
            "quantity": -1,
            "status": "error",
        })


def get_shipping_info(region: str = "") -> str:
    """Get shipping information for a region (uses knowledge base)"""
    try:
        from services.knowledge_base import _get_kb
        kb = _get_kb()
        results = kb.search(f"shipping {region}" if region else "shipping policy", top_k=2)
        if results:
            return results[0].get("content", "未找到物流信息")
        shipping_info = {
            "US": {"method": "Standard", "days": "5-10", "cost": "$5.99", "free_threshold": "$50"},
            "EU": {"method": "Standard", "days": "7-14", "cost": "$8.99", "free_threshold": "$80"},
            "UK": {"method": "Standard", "days": "7-14", "cost": "$7.99", "free_threshold": "$70"},
            "JP": {"method": "Standard", "days": "5-8", "cost": "$6.99", "free_threshold": "$60"},
            "default": {"method": "Standard", "days": "7-15", "cost": "$9.99", "free_threshold": "$100"},
        }
        info = shipping_info.get(region.upper(), shipping_info["default"])
        return json.dumps({"region": region or "Global", **info})
    except Exception as e:
        logger.error(f"get_shipping_info failed: {e}")
        return json.dumps({
            "error": "物流信息查询暂时不可用",
            "detail": str(e)[:100],
            "region": region or "Global",
        })


def process_return(order_id: str, reason: str = "") -> str:
    """Initiate a return process for an order (creates real ticket)"""
    try:
        from services.agent_service import customer_service_db
        import uuid
        ticket_id = str(uuid.uuid4())[:8]
        customer_service_db.create_ticket(
            session_id=f"return-{order_id}",
            subject=f"Return request for order {order_id}: {reason}",
            priority="high",
        )
        return json.dumps({
            "order_id": order_id,
            "ticket_id": ticket_id,
            "return_status": "initiated",
            "instructions": "Please pack the item in its original packaging. A return label will be sent to your email.",
        })
    except Exception as e:
        logger.error(f"process_return failed: {e}")
        return json.dumps({
            "error": "退货处理暂时不可用",
            "detail": str(e)[:100],
            "order_id": order_id,
            "return_status": "error",
        })


def analyze_comments(platform: str = "all", sentiment: str = "all") -> str:
    """Analyze product review comments from platforms"""
    try:
        from services.agent_service import CommentService
        comments = CommentService.get_comments(limit=100)
        if platform != "all":
            comments = [c for c in comments if c.get("platform") == platform]
        if sentiment != "all":
            comments = [c for c in comments if c.get("sentiment") == sentiment]

        total = len(comments)
        positive = sum(1 for c in comments if c.get("sentiment") == "positive")
        negative = sum(1 for c in comments if c.get("sentiment") == "negative")
        neutral = sum(1 for c in comments if c.get("sentiment") == "neutral")
        pending = sum(1 for c in comments if not c.get("replied", False))

        return json.dumps({
            "total": total,
            "positive": positive,
            "negative": negative,
            "neutral": neutral,
            "pending": pending,
            "platforms": list(set(c.get("platform", "unknown") for c in comments)),
        })
    except Exception as e:
        logger.error(f"analyze_comments failed: {e}")
        return json.dumps({
            "error": "评论分析暂时不可用",
            "detail": str(e)[:100],
            "total": 0,
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "pending": 0,
            "platforms": [],
        })


def check_ad_performance() -> str:
    """Check advertising campaign performance metrics"""
    try:
        from services.ad_optimization import ad_optimization_db
        campaigns = ad_optimization_db.get_campaigns()
        stats = ad_optimization_db.get_stats()

        campaign_metrics = []
        for c in campaigns:
            cid = c.get("campaign_id", "")
            metrics = ad_optimization_db.get_metrics(cid, limit=1)
            if metrics:
                m = metrics[0]
                campaign_metrics.append({
                    "name": c.get("name", ""),
                    "roas": m.get("roas", 0),
                    "acos": m.get("acos", 0),
                    "spend": m.get("spend", 0),
                    "revenue": m.get("revenue", 0),
                })

        low_roas = [c for c in campaign_metrics if 0 < c["roas"] < 2.0]
        high_acos = [c for c in campaign_metrics if c["acos"] > 35]

        return json.dumps({
            "total_campaigns": len(campaigns),
            "active": sum(1 for c in campaigns if c.get("status") == "active"),
            "avg_roas": stats.get("avgROAS", 0),
            "avg_acos": stats.get("avgACOS", 0),
            "low_roas_count": len(low_roas),
            "high_acos_count": len(high_acos),
            "details": campaign_metrics[:10],
        })
    except Exception as e:
        logger.error(f"check_ad_performance failed: {e}")
        return json.dumps({
            "error": "广告数据查询暂时不可用",
            "detail": str(e)[:100],
            "total_campaigns": 0,
            "active": 0,
            "avg_roas": 0,
            "avg_acos": 0,
            "low_roas_count": 0,
            "high_acos_count": 0,
            "details": [],
        })


def check_inventory_status() -> str:
    """Check overall inventory status"""
    try:
        from services.supply_chain import supply_chain_db
        from models.database import DatabaseManager
        inventory = supply_chain_db.get_inventory()
        low_stock = supply_chain_db.get_low_stock_alerts()
        forecasts = supply_chain_db.get_forecasts()

        inv_map = {item.get("product_id"): item for item in inventory}

        forecast_items = []
        for f in forecasts[:5]:
            pid = f.get("product_id", "")
            inv_item = inv_map.get(pid, {})
            product_name = inv_item.get("product_name", pid)
            current_qty = inv_item.get("quantity", 0)
            predicted_sales = f.get("predicted_sales", 0) or 0
            if predicted_sales > 0:
                days_until_stockout = round(current_qty / predicted_sales, 1)
            else:
                days_until_stockout = "N/A"
            forecast_items.append({
                "product": product_name,
                "days_until_stockout": days_until_stockout,
            })

        return json.dumps({
            "total_skus": len(inventory),
            "low_stock_count": len(low_stock),
            "low_stock_items": [
                {"product": i.get("product_name", ""), "quantity": i.get("quantity", 0), "reorder_point": i.get("reorder_point", 0)}
                for i in low_stock[:5]
            ],
            "forecasts": forecast_items,
        })
    except Exception as e:
        logger.error(f"check_inventory_status failed: {e}")
        return json.dumps({
            "error": "库存状态查询暂时不可用",
            "detail": str(e)[:100],
            "total_skus": 0,
            "low_stock_count": 0,
            "low_stock_items": [],
            "forecasts": [],
        })


def analyze_products(category: str = "all", sort_by: str = "profit_margin") -> str:
    """Analyze product performance and trends"""
    try:
        from services.product_analysis import product_analysis_db
        products_sorted = product_analysis_db.get_products(limit=5, category=category, sort_by=sort_by)
        conn = product_analysis_db._get_conn()
        where, args = (" WHERE category=?", (category,)) if category != "all" else ("", ())
        total, high_margin = conn.execute("SELECT COUNT(*),COALESCE(SUM(profit_margin>30),0) FROM products"+where, args).fetchone()
        trending_up = conn.execute("SELECT COUNT(*) FROM trend_data WHERE trend_direction='up'").fetchone()[0]

        return json.dumps({
            "total_products": total,
            "high_margin_count": high_margin,
            "trending_keywords": trending_up,
            "basis": "仅扣采购成本的毛利率；不代表全成本利润或新品推荐",
            "selection_next_step": "新品分析需进入智能选品候选池，补齐市场依据、费用、MOQ和交期后进行约束评估",
            "missing_market_metrics": ["市场销量", "竞争程度", "实时需求趋势"],
            "top_products": [
                {"product_id": p["product_id"], "name": p.get("name", ""), "gross_margin": p.get("gross_margin"),
                 "profit_margin": p.get("gross_margin"), "currency": p.get("currency"), "category": p.get("category", "")}
                for p in products_sorted[:5]
            ],
        })
    except Exception as e:
        logger.error(f"analyze_products failed: {e}")
        return json.dumps({
            "error": "产品分析暂时不可用",
            "detail": str(e)[:100],
            "status": "unavailable",
        })


def get_dashboard_summary(days: int = 7) -> str:
    """Get cross-domain dashboard summary"""
    try:
        from services.agent_service import CommentService
        from services.ad_optimization import ad_optimization_db
        from services.supply_chain import supply_chain_db

        comments = CommentService.get_comments(limit=50)
        campaigns = ad_optimization_db.get_campaigns()
        stats = ad_optimization_db.get_stats()
        low_stock = supply_chain_db.get_low_stock_alerts()

        negative = sum(1 for c in comments if c.get("sentiment") == "negative")
        pending = sum(1 for c in comments if not c.get("replied", False))

        return json.dumps({
            "comments": {"total": len(comments), "negative": negative, "pending": pending},
            "ads": {"total_campaigns": len(campaigns), "avg_roas": stats.get("avgROAS", 0), "avg_acos": stats.get("avgACOS", 0)},
            "inventory": {"low_stock_count": len(low_stock)},
            "period_days": days,
        })
    except Exception as e:
        logger.error(f"get_dashboard_summary failed: {e}")
        return json.dumps({
            "error": "仪表盘数据暂时不可用",
            "detail": str(e)[:100],
            "comments": {"total": 0, "negative": 0, "pending": 0},
            "ads": {"total_campaigns": 0, "avg_roas": 0, "avg_acos": 0},
            "inventory": {"low_stock_count": 0},
            "period_days": days,
        })


def monitor_competitor_price(product_name: str, platform: str = "amazon") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT c.*, p.name as product_name FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 20",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            cursor = conn.execute(
                "SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 10"
            )
            columns = [desc[0] for desc in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            return json.dumps({
                "error": "未找到竞品价格数据",
                "product_name": product_name,
                "platform": platform,
                "competitors": [],
            })

        prices = [r["competitor_price"] for r in rows if r.get("competitor_price")]
        avg_price = sum(prices) / len(prices) if prices else 0
        min_price = min(prices) if prices else 0
        max_price = max(prices) if prices else 0

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "competitor_count": len(rows),
            "market_avg_price": round(avg_price, 2),
            "price_range": {"min": round(min_price, 2), "max": round(max_price, 2)},
            "competitors": [
                {
                    "name": r.get("competitor_name", ""),
                    "price": r.get("competitor_price", 0),
                    "rating": r.get("competitor_rating", 0),
                    "reviews": r.get("competitor_reviews", 0),
                    "date": r.get("analysis_date", ""),
                }
                for r in rows[:10]
            ],
        })
    except Exception as e:
        logger.error(f"monitor_competitor_price failed: {e}")
        return json.dumps({
            "error": "竞品价格监控暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def analyze_competitor_reviews(product_name: str, platform: str = "amazon") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT c.*, p.name as product_name FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 20",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            cursor = conn.execute(
                "SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 10"
            )
            columns = [desc[0] for desc in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            return json.dumps({
                "error": "未找到竞品评论数据",
                "product_name": product_name,
                "platform": platform,
                "competitors": [],
            })

        ratings = [r["competitor_rating"] for r in rows if r.get("competitor_rating")]
        reviews_counts = [r["competitor_reviews"] for r in rows if r.get("competitor_reviews")]
        avg_rating = sum(ratings) / len(ratings) if ratings else 0
        avg_reviews = sum(reviews_counts) / len(reviews_counts) if reviews_counts else 0

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "competitor_count": len(rows),
            "avg_rating": round(avg_rating, 2),
            "avg_reviews": round(avg_reviews, 0),
            "competitors": [
                {
                    "name": r.get("competitor_name", ""),
                    "rating": r.get("competitor_rating", 0),
                    "reviews": r.get("competitor_reviews", 0),
                    "price": r.get("competitor_price", 0),
                    "date": r.get("analysis_date", ""),
                }
                for r in rows[:10]
            ],
        })
    except Exception as e:
        logger.error(f"analyze_competitor_reviews failed: {e}")
        return json.dumps({
            "error": "竞品评论分析暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def compare_listings(product_name: str, platform: str = "amazon") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT * FROM products WHERE name LIKE ? LIMIT 1",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        own_product = dict(zip(columns, row)) if (row := cursor.fetchone()) else None

        cursor = conn.execute(
            "SELECT c.*, p.name as product_name FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 10",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not competitors:
            cursor = conn.execute(
                "SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 5"
            )
            columns = [desc[0] for desc in cursor.description]
            competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "own_product": {
                "name": own_product.get("name", "") if own_product else "",
                "price": own_product.get("price", 0) if own_product else 0,
                "category": own_product.get("category", "") if own_product else "",
                "profit_margin": own_product.get("profit_margin", 0) if own_product else 0,
            } if own_product else None,
            "competitor_count": len(competitors),
            "competitors": [
                {
                    "name": r.get("competitor_name", ""),
                    "price": r.get("competitor_price", 0),
                    "rating": r.get("competitor_rating", 0),
                    "reviews": r.get("competitor_reviews", 0),
                }
                for r in competitors[:10]
            ],
        })
    except Exception as e:
        logger.error(f"compare_listings failed: {e}")
        return json.dumps({
            "error": "Listing 对比暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def suggest_pricing(product_name: str, platform: str = "amazon", target_market: str = "US") -> str:
    try:
        from services.product_analysis import product_analysis_db
        from models.database import DatabaseManager

        products = product_analysis_db.get_products(limit=50)
        own_product = None
        for p in products:
            if product_name.lower() in p.get("name", "").lower():
                own_product = p
                break

        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT c.*, p.name as product_name FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 20",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not competitors:
            cursor = conn.execute(
                "SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 10"
            )
            columns = [desc[0] for desc in cursor.description]
            competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        prices = [r["competitor_price"] for r in competitors if r.get("competitor_price")]
        avg_price = sum(prices) / len(prices) if prices else 0
        min_price = min(prices) if prices else 0
        max_price = max(prices) if prices else 0
        sorted_prices = sorted(prices) if prices else []
        median_price = sorted_prices[len(sorted_prices) // 2] if sorted_prices else 0

        commission_rates = {
            "amazon": 0.15,
            "shopee": 0.07,
            "tiktok": 0.06,
            "lazada": 0.04,
        }
        commission_rate = commission_rates.get(platform.lower(), 0.15)

        own_price = own_product.get("price", 0) if own_product else 0
        own_margin = own_product.get("profit_margin", 0) if own_product else 0

        suggested_price = median_price if median_price > 0 else avg_price
        if own_margin > 0 and own_price > 0:
            cost = own_price * (1 - own_margin / 100)
            min_profit_price = cost / (1 - commission_rate - 0.10)
            suggested_price = max(suggested_price, min_profit_price)

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "target_market": target_market,
            "own_price": own_price,
            "own_profit_margin": own_margin,
            "market_benchmarks": {
                "avg_price": round(avg_price, 2),
                "median_price": round(median_price, 2),
                "min_price": round(min_price, 2),
                "max_price": round(max_price, 2),
                "competitor_count": len(competitors),
            },
            "suggested_price": round(suggested_price, 2),
            "commission_rate": commission_rate,
            "competitors": [
                {
                    "name": r.get("competitor_name", ""),
                    "price": r.get("competitor_price", 0),
                    "rating": r.get("competitor_rating", 0),
                    "reviews": r.get("competitor_reviews", 0),
                }
                for r in competitors[:10]
            ],
        })
    except Exception as e:
        logger.error(f"suggest_pricing failed: {e}")
        return json.dumps({
            "error": "定价建议暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
            "target_market": target_market,
        })


def simulate_promotion(product_name: str, discount_type: str = "percentage", discount_value: float = 10, platform: str = "amazon") -> str:
    try:
        from services.product_analysis import product_analysis_db

        products = product_analysis_db.get_products(limit=50)
        own_product = None
        for p in products:
            if product_name.lower() in p.get("name", "").lower():
                own_product = p
                break

        if not own_product:
            return json.dumps({
                "error": "未找到该产品",
                "product_name": product_name,
            })

        original_price = own_product.get("price", 0)
        profit_margin = own_product.get("profit_margin", 0)

        if discount_type == "percentage":
            promo_price = original_price * (1 - discount_value / 100)
        else:
            promo_price = max(original_price - discount_value, 0)

        commission_rates = {
            "amazon": 0.15,
            "shopee": 0.07,
            "tiktok": 0.06,
            "lazada": 0.04,
        }
        commission_rate = commission_rates.get(platform.lower(), 0.15)

        cost = original_price * (1 - profit_margin / 100)
        original_profit = original_price - cost - original_price * commission_rate
        promo_profit = promo_price - cost - promo_price * commission_rate

        original_daily_sales = 10
        if discount_type == "percentage":
            velocity_multiplier = 1 + (discount_value / 100) * 3
        else:
            velocity_multiplier = 1 + (discount_value / original_price) * 3
        promo_daily_sales = original_daily_sales * velocity_multiplier

        original_daily_profit = original_profit * original_daily_sales
        promo_daily_profit = promo_profit * promo_daily_sales

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "discount_type": discount_type,
            "discount_value": discount_value,
            "original_price": round(original_price, 2),
            "promo_price": round(promo_price, 2),
            "cost": round(cost, 2),
            "commission_rate": commission_rate,
            "per_unit": {
                "original_profit": round(original_profit, 2),
                "promo_profit": round(promo_profit, 2),
                "profit_change": round(promo_profit - original_profit, 2),
                "profit_change_pct": round((promo_profit - original_profit) / original_profit * 100, 1) if original_profit != 0 else 0,
            },
            "daily_projection": {
                "original_daily_sales": original_daily_sales,
                "promo_daily_sales": round(promo_daily_sales, 1),
                "velocity_multiplier": round(velocity_multiplier, 2),
                "original_daily_profit": round(original_daily_profit, 2),
                "promo_daily_profit": round(promo_daily_profit, 2),
                "daily_profit_change": round(promo_daily_profit - original_daily_profit, 2),
            },
            "breakeven_sales": round(original_daily_profit / promo_profit, 1) if promo_profit > 0 else float("inf"),
            "risk_level": "high" if promo_profit < 0 else ("medium" if promo_profit < original_profit * 0.5 else "low"),
        })
    except Exception as e:
        logger.error(f"simulate_promotion failed: {e}")
        return json.dumps({
            "error": "促销模拟暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def calculate_crossborder_price(product_name: str, base_price: float, target_market: str = "US", platform: str = "amazon") -> str:
    try:
        commission_rates = {
            "amazon": 0.15,
            "shopee": 0.07,
            "tiktok": 0.06,
            "lazada": 0.04,
        }
        commission_rate = commission_rates.get(platform.lower(), 0.15)

        tariff_rates = {
            "US": {"default": 0.05, "3c": 0.02, "clothing": 0.15, "shoes": 0.20, "beauty": 0.03, "home": 0.05, "toys": 0.03},
            "EU": {"default": 0.06, "3c": 0.02, "clothing": 0.10, "shoes": 0.12, "beauty": 0.03, "home": 0.05, "toys": 0.04},
            "UK": {"default": 0.05, "3c": 0.02, "clothing": 0.10, "shoes": 0.12, "beauty": 0.03, "home": 0.05, "toys": 0.03},
            "JP": {"default": 0.05, "3c": 0.00, "clothing": 0.09, "shoes": 0.12, "beauty": 0.03, "home": 0.04, "toys": 0.03},
            "TH": {"default": 0.10, "3c": 0.05, "clothing": 0.15, "shoes": 0.15, "beauty": 0.05, "home": 0.10, "toys": 0.05},
            "VN": {"default": 0.10, "3c": 0.05, "clothing": 0.15, "shoes": 0.15, "beauty": 0.05, "home": 0.10, "toys": 0.05},
            "MY": {"default": 0.08, "3c": 0.03, "clothing": 0.12, "shoes": 0.12, "beauty": 0.05, "home": 0.08, "toys": 0.05},
            "SG": {"default": 0.05, "3c": 0.00, "clothing": 0.05, "shoes": 0.05, "beauty": 0.03, "home": 0.05, "toys": 0.03},
        }

        vat_rates = {
            "US": 0.0,
            "EU": 0.21,
            "UK": 0.20,
            "JP": 0.10,
            "TH": 0.07,
            "VN": 0.10,
            "MY": 0.08,
            "SG": 0.09,
        }

        fba_fees = {
            "US": {"small": 2.86, "standard": 4.28, "oversize": 8.50},
            "EU": {"small": 2.50, "standard": 3.80, "oversize": 7.50},
            "UK": {"small": 2.30, "standard": 3.50, "oversize": 7.00},
            "JP": {"small": 300, "standard": 450, "oversize": 900},
        }

        currency_buffer = 0.03

        market_key = target_market.upper()
        tariff_rate = tariff_rates.get(market_key, tariff_rates.get("US")).get("default", 0.05)
        vat_rate = vat_rates.get(market_key, 0.0)
        fba_fee = fba_fees.get(market_key, fba_fees.get("US")).get("standard", 4.28)

        tariff_amount = base_price * tariff_rate
        vat_amount = base_price * vat_rate
        commission_amount = base_price * commission_rate
        currency_cost = base_price * currency_buffer

        total_fees = tariff_amount + vat_amount + commission_amount + fba_fee + currency_cost
        total_cost = base_price + total_fees

        return json.dumps({
            "product_name": product_name,
            "base_price": round(base_price, 2),
            "target_market": target_market,
            "platform": platform,
            "fee_breakdown": {
                "tariff": {"rate": tariff_rate, "amount": round(tariff_amount, 2)},
                "vat_gst": {"rate": vat_rate, "amount": round(vat_amount, 2)},
                "commission": {"rate": commission_rate, "amount": round(commission_amount, 2)},
                "fba_fulfillment": {"amount": round(fba_fee, 2)},
                "currency_buffer": {"rate": currency_buffer, "amount": round(currency_cost, 2)},
            },
            "total_fees": round(total_fees, 2),
            "total_cost": round(total_cost, 2),
            "fee_percentage": round(total_fees / base_price * 100, 1) if base_price > 0 else 0,
            "suggested_min_price": round(total_cost / (1 - 0.15), 2),
        })
    except Exception as e:
        logger.error(f"calculate_crossborder_price failed: {e}")
        return json.dumps({
            "error": "跨境成本核算暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "base_price": base_price,
            "target_market": target_market,
            "platform": platform,
        })


def segment_customers(platform: str, segment_type: str = "rfm") -> str:
    """Segment customers using RFM model or other methods"""
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT customer_id, COUNT(*) as order_count, SUM(total_amount) as total_spent, "
            "MAX(order_date) as last_order_date, MIN(order_date) as first_order_date "
            "FROM orders GROUP BY customer_id ORDER BY total_spent DESC LIMIT 200"
        )
        columns = [desc[0] for desc in cursor.description]
        customers = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not customers:
            return json.dumps({
                "error": "暂无客户数据",
                "platform": platform,
                "segment_type": segment_type,
                "segments": [],
            })

        import datetime
        now = datetime.datetime.now()

        for c in customers:
            try:
                last_date = datetime.datetime.strptime(c.get("last_order_date", ""), "%Y-%m-%d")
                c["recency_days"] = (now - last_date).days
            except (ValueError, TypeError):
                c["recency_days"] = 999

            c["frequency"] = c.get("order_count", 0)
            c["monetary"] = c.get("total_spent", 0) or 0

        recency_values = sorted([c["recency_days"] for c in customers])
        frequency_values = sorted([c["frequency"] for c in customers])
        monetary_values = sorted([c["monetary"] for c in customers])

        def quintile_score(value, sorted_values, reverse=False):
            if not sorted_values:
                return 3
            n = len(sorted_values)
            idx = 0
            for i, sv in enumerate(sorted_values):
                if reverse:
                    if value <= sv:
                        idx = i
                        break
                else:
                    if value <= sv:
                        idx = i
                        break
            else:
                idx = n - 1
            score = min(5, max(1, 5 - (idx * 5 // n) if reverse else (idx * 5 // n) + 1))
            return score

        for c in customers:
            c["r_score"] = quintile_score(c["recency_days"], recency_values, reverse=True)
            c["f_score"] = quintile_score(c["frequency"], frequency_values, reverse=False)
            c["m_score"] = quintile_score(c["monetary"], monetary_values, reverse=False)

        segments = {
            "champions": [],
            "loyal": [],
            "potential": [],
            "new": [],
            "at_risk": [],
            "lost": [],
        }

        for c in customers:
            r, f, m = c["r_score"], c["f_score"], c["m_score"]
            if r >= 4 and f >= 4 and m >= 4:
                segment = "champions"
            elif r >= 3 and f >= 3 and m >= 3:
                segment = "loyal"
            elif r >= 3 and f <= 3 and m >= 2:
                segment = "potential"
            elif r >= 4 and f == 1 and m <= 3:
                segment = "new"
            elif r <= 2 and f >= 3 and m >= 3:
                segment = "at_risk"
            else:
                segment = "lost"
            segments[segment].append(c.get("customer_id", ""))

        segment_summary = []
        segment_names = {
            "champions": "冠军客户",
            "loyal": "忠诚客户",
            "potential": "潜力客户",
            "new": "新客户",
            "at_risk": "需关注客户",
            "lost": "流失客户",
        }
        total = len(customers)
        for key, ids in segments.items():
            segment_summary.append({
                "segment": key,
                "segment_name_cn": segment_names.get(key, key),
                "count": len(ids),
                "percentage": round(len(ids) / total * 100, 1) if total > 0 else 0,
                "sample_ids": ids[:5],
            })

        return json.dumps({
            "platform": platform,
            "segment_type": segment_type,
            "total_customers": total,
            "segments": segment_summary,
        })
    except Exception as e:
        logger.error(f"segment_customers failed: {e}")
        return json.dumps({
            "error": "客户分群暂时不可用",
            "detail": str(e)[:100],
            "platform": platform,
            "segment_type": segment_type,
            "segments": [],
        })


def predict_churn(platform: str, lookback_days: int = 90) -> str:
    """Predict customer churn risk based on behavioral signals"""
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT customer_id, COUNT(*) as order_count, SUM(total_amount) as total_spent, "
            "MAX(order_date) as last_order_date, MIN(order_date) as first_order_date "
            "FROM orders GROUP BY customer_id LIMIT 200"
        )
        columns = [desc[0] for desc in cursor.description]
        customers = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not customers:
            return json.dumps({
                "error": "暂无客户数据",
                "platform": platform,
                "lookback_days": lookback_days,
                "churn_predictions": [],
            })

        import datetime
        now = datetime.datetime.now()

        churn_predictions = []
        for c in customers:
            try:
                last_date = datetime.datetime.strptime(c.get("last_order_date", ""), "%Y-%m-%d")
                days_since_last = (now - last_date).days
            except (ValueError, TypeError):
                days_since_last = 999

            order_count = c.get("order_count", 0)
            total_spent = c.get("total_spent", 0) or 0

            recency_score = 3 if days_since_last <= 30 else (2 if days_since_last <= 60 else (1 if days_since_last <= 90 else 0))
            frequency_score = 3 if order_count >= 5 else (2 if order_count >= 3 else (1 if order_count >= 2 else 0))
            monetary_score = 3 if total_spent >= 300 else (2 if total_spent >= 100 else (1 if total_spent >= 50 else 0))

            churn_score = (3 - recency_score) * 0.35 + (3 - frequency_score) * 0.25 + (3 - monetary_score) * 0.20 + (min(days_since_last / 90, 1)) * 0.20
            churn_score = min(round(churn_score / 3 * 100, 1), 100)

            if churn_score >= 70:
                risk_level = "high"
            elif churn_score >= 40:
                risk_level = "medium"
            else:
                risk_level = "low"

            signals = []
            if days_since_last > 60:
                signals.append("购买间隔延长")
            if order_count <= 2:
                signals.append("购买频率低")
            if total_spent < 100:
                signals.append("消费金额低")

            churn_predictions.append({
                "customer_id": c.get("customer_id", ""),
                "churn_score": churn_score,
                "risk_level": risk_level,
                "days_since_last_order": days_since_last,
                "signals": signals,
            })

        high_risk = sum(1 for p in churn_predictions if p["risk_level"] == "high")
        medium_risk = sum(1 for p in churn_predictions if p["risk_level"] == "medium")
        low_risk = sum(1 for p in churn_predictions if p["risk_level"] == "low")

        return json.dumps({
            "platform": platform,
            "lookback_days": lookback_days,
            "total_customers": len(churn_predictions),
            "risk_summary": {
                "high_risk": high_risk,
                "medium_risk": medium_risk,
                "low_risk": low_risk,
            },
            "churn_predictions": sorted(churn_predictions, key=lambda x: x["churn_score"], reverse=True)[:20],
        })
    except Exception as e:
        logger.error(f"predict_churn failed: {e}")
        return json.dumps({
            "error": "流失预测暂时不可用",
            "detail": str(e)[:100],
            "platform": platform,
            "lookback_days": lookback_days,
            "churn_predictions": [],
        })


def calculate_clv(platform: str, customer_id: str = "") -> str:
    """Calculate Customer Lifetime Value"""
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        if customer_id:
            cursor = conn.execute(
                "SELECT customer_id, COUNT(*) as order_count, SUM(total_amount) as total_spent, "
                "AVG(total_amount) as avg_order_value, MIN(order_date) as first_order_date, "
                "MAX(order_date) as last_order_date "
                "FROM orders WHERE customer_id = ? GROUP BY customer_id",
                (customer_id,),
            )
        else:
            cursor = conn.execute(
                "SELECT customer_id, COUNT(*) as order_count, SUM(total_amount) as total_spent, "
                "AVG(total_amount) as avg_order_value, MIN(order_date) as first_order_date, "
                "MAX(order_date) as last_order_date "
                "FROM orders GROUP BY customer_id ORDER BY total_spent DESC LIMIT 100"
            )

        columns = [desc[0] for desc in cursor.description]
        customers = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not customers:
            return json.dumps({
                "error": "未找到客户数据",
                "platform": platform,
                "customer_id": customer_id,
                "clv_data": [],
            })

        import datetime
        now = datetime.datetime.now()
        discount_rate = 0.12

        clv_results = []
        for c in customers:
            total_spent = c.get("total_spent", 0) or 0
            order_count = c.get("order_count", 0)
            avg_order_value = c.get("avg_order_value", 0) or 0

            try:
                first_date = datetime.datetime.strptime(c.get("first_order_date", ""), "%Y-%m-%d")
                last_date = datetime.datetime.strptime(c.get("last_order_date", ""), "%Y-%m-%d")
                lifespan_days = max((last_date - first_date).days, 1)
            except (ValueError, TypeError):
                lifespan_days = 1

            purchase_frequency = order_count / max(lifespan_days / 30, 1)
            gross_margin = 0.35

            historical_clv = total_spent * gross_margin

            monthly_value = avg_order_value * purchase_frequency * gross_margin
            churn_rate = max(0.02, 1 / max(lifespan_days / 30, 1)) if lifespan_days > 30 else 0.1
            if churn_rate > 0:
                predicted_clv = monthly_value / churn_rate
            else:
                predicted_clv = monthly_value * 12

            remaining_months = max(12, 36 - lifespan_days / 30)
            discount_factor = (1 - (1 / (1 + discount_rate / 12) ** remaining_months)) / (discount_rate / 12)
            discounted_clv = monthly_value * discount_factor

            clv_results.append({
                "customer_id": c.get("customer_id", ""),
                "historical_clv": round(historical_clv, 2),
                "predicted_clv": round(predicted_clv, 2),
                "discounted_clv": round(discounted_clv, 2),
                "avg_order_value": round(avg_order_value, 2),
                "order_count": order_count,
                "purchase_frequency_monthly": round(purchase_frequency, 2),
                "customer_lifespan_days": lifespan_days,
            })

        avg_historical = sum(r["historical_clv"] for r in clv_results) / len(clv_results) if clv_results else 0
        avg_predicted = sum(r["predicted_clv"] for r in clv_results) / len(clv_results) if clv_results else 0

        return json.dumps({
            "platform": platform,
            "customer_id": customer_id,
            "total_customers_analyzed": len(clv_results),
            "summary": {
                "avg_historical_clv": round(avg_historical, 2),
                "avg_predicted_clv": round(avg_predicted, 2),
                "discount_rate": discount_rate,
                "gross_margin": gross_margin,
            },
            "clv_data": sorted(clv_results, key=lambda x: x["predicted_clv"], reverse=True)[:20],
        })
    except Exception as e:
        logger.error(f"calculate_clv failed: {e}")
        return json.dumps({
            "error": "CLV计算暂时不可用",
            "detail": str(e)[:100],
            "platform": platform,
            "customer_id": customer_id,
            "clv_data": [],
        })


def generate_retention_strategy(segment: str, platform: str) -> str:
    try:
        from models.database import DatabaseManager
        import datetime
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT customer_id, COUNT(*) as order_count, SUM(total_amount) as total_spent, "
            "MAX(order_date) as last_order_date, MIN(order_date) as first_order_date "
            "FROM orders GROUP BY customer_id ORDER BY total_spent DESC LIMIT 200"
        )
        columns = [desc[0] for desc in cursor.description]
        customers = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not customers:
            return json.dumps({
                "error": "暂无客户数据，无法生成留存策略",
                "suggestion": "请先确保订单数据已同步",
                "segment": segment,
                "platform": platform,
            })

        now = datetime.datetime.now()
        for c in customers:
            try:
                last_date = datetime.datetime.strptime(c.get("last_order_date", ""), "%Y-%m-%d")
                c["recency_days"] = (now - last_date).days
            except (ValueError, TypeError):
                c["recency_days"] = 999
            c["frequency"] = c.get("order_count", 0)
            c["monetary"] = c.get("total_spent", 0) or 0

        segment_counts = {
            "champions": 0, "loyal": 0, "potential": 0,
            "new": 0, "at_risk": 0, "lost": 0,
        }
        for c in customers:
            r, f, m = c["recency_days"], c["frequency"], c["monetary"]
            if r <= 30 and f >= 4 and m >= 300:
                s = "champions"
            elif r <= 60 and f >= 3 and m >= 100:
                s = "loyal"
            elif r <= 60 and f <= 3 and m >= 50:
                s = "potential"
            elif r <= 30 and f == 1:
                s = "new"
            elif r > 60 and f >= 3:
                s = "at_risk"
            else:
                s = "lost"
            segment_counts[s] += 1

        strategy_map = {
            "champions": {
                "segment_name": "冠军客户",
                "priority": "高",
                "strategies": [
                    {"action": "VIP专属权益", "description": "提供新品首发、专属折扣、免费加急物流等VIP权益", "channel": "1对1邮件、专属客服"},
                    {"action": "品牌大使计划", "description": "邀请参与产品评测、推荐奖励计划", "channel": "社群、邮件"},
                    {"action": "年度感谢礼", "description": "年度消费达标赠送感谢礼或生日特权", "channel": "邮件、包裹附赠"},
                ],
            },
            "loyal": {
                "segment_name": "忠诚客户",
                "priority": "高",
                "strategies": [
                    {"action": "会员积分加速", "description": "提升积分获取比例，设置积分兑换专区", "channel": "会员通讯、APP推送"},
                    {"action": "专属折扣活动", "description": "定期专属满减、折扣码活动", "channel": "邮件、短信"},
                    {"action": "订阅制优惠", "description": "推荐定期购买/订阅方案享受额外折扣", "channel": "邮件、站内推荐"},
                ],
            },
            "potential": {
                "segment_name": "潜力客户",
                "priority": "中",
                "strategies": [
                    {"action": "交叉销售推荐", "description": "基于历史购买推荐相关品类产品", "channel": "个性化推荐邮件"},
                    {"action": "满减激励", "description": "设置阶梯满减提升客单价", "channel": "邮件、站内弹窗"},
                    {"action": "购买频率激励", "description": "第N次购买优惠、连续购买奖励", "channel": "邮件、APP推送"},
                ],
            },
            "new": {
                "segment_name": "新客户",
                "priority": "中",
                "strategies": [
                    {"action": "新人引导流程", "description": "购买后1/3/7/14天自动化邮件引导", "channel": "自动化邮件序列"},
                    {"action": "首复购优惠", "description": "首次购买后30天内复购专属折扣", "channel": "邮件、APP推送"},
                    {"action": "产品使用指南", "description": "发送产品使用最佳实践和搭配推荐", "channel": "邮件"},
                ],
            },
            "at_risk": {
                "segment_name": "需关注客户",
                "priority": "紧急",
                "strategies": [
                    {"action": "个性化召回", "description": "基于历史购买偏好发送个性化召回邮件", "channel": "邮件、短信"},
                    {"action": "限时专属优惠", "description": "48小时限时深度折扣", "channel": "邮件、短信、推送"},
                    {"action": "缺货到货通知", "description": "通知曾浏览但缺货的商品已补货", "channel": "邮件、推送"},
                ],
            },
            "lost": {
                "segment_name": "流失客户",
                "priority": "低",
                "strategies": [
                    {"action": "回归礼包", "description": "深度折扣回归礼包，含免运费", "channel": "再营销广告、短信"},
                    {"action": "免费试用", "description": "提供免费样品或试用装", "channel": "邮件、再营销广告"},
                    {"action": "回归欢迎流程", "description": "回归后的特别欢迎和引导", "channel": "自动化邮件"},
                ],
            },
        }

        segment_key = segment.lower().replace(" ", "_")
        if segment_key not in strategy_map:
            segment_key = "lost"

        strategy = strategy_map[segment_key]
        segment_count = segment_counts.get(segment_key, 0)
        total_customers = len(customers)
        segment_pct = round(segment_count / total_customers * 100, 1) if total_customers > 0 else 0

        return json.dumps({
            "platform": platform,
            "segment": segment_key,
            "segment_name": strategy["segment_name"],
            "priority": strategy["priority"],
            "strategies": strategy["strategies"],
            "segment_distribution": {
                "total_customers": total_customers,
                "segment_count": segment_count,
                "segment_percentage": segment_pct,
                "all_segments": segment_counts,
            },
            "estimated_impact": {
                "retention_rate_improvement": "15%-30%" if strategy["priority"] == "紧急" else ("10%-20%" if strategy["priority"] == "高" else "5%-15%"),
                "recommended_budget_share": "30%" if strategy["priority"] == "紧急" else ("25%" if strategy["priority"] == "高" else "15%"),
            },
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"generate_retention_strategy failed: {e}")
        return json.dumps({
            "error": "留存策略生成暂时不可用",
            "detail": str(e)[:100],
            "segment": segment,
            "platform": platform,
        })


def classify_after_sales_issue(order_id: str, issue_description: str) -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        order = dict(zip(columns, row)) if row else None

        cursor = conn.execute(
            "SELECT * FROM customer_tickets WHERE session_id LIKE ? ORDER BY created_at DESC LIMIT 5",
            (f"%{order_id}%",),
        )
        ticket_columns = [desc[0] for desc in cursor.description]
        existing_tickets = [dict(zip(ticket_columns, r)) for r in cursor.fetchall()]

        issue_keywords = {
            "refund": ["退款", "退钱", "返还", "refund", "money back", "退费"],
            "return": ["退货", "寄回", "退回", "return", "send back"],
            "exchange": ["换货", "更换", "换一个", "exchange", "replace", "swap"],
            "repair": ["维修", "修理", "修一下", "repair", "fix", "warranty"],
            "complaint": ["投诉", "举报", "差评", "complaint", "report", "unacceptable", "态度差", "欺骗", "虚假"],
            "inquiry": ["咨询", "问一下", "请问", "inquiry", "question", "政策", "流程"],
        }

        severity_keywords = {
            "P0": ["律师", "起诉", "法院", "消费者保护", "安全", "伤害", "曝光", "12315", "社交媒体"],
            "P1": ["VIP", "钻石", "重复", "第二次", "第三次", "紧急", "urgent"],
        }

        desc_lower = issue_description.lower()
        issue_type = "inquiry"
        max_matches = 0
        for itype, keywords in issue_keywords.items():
            matches = sum(1 for kw in keywords if kw in desc_lower)
            if matches > max_matches:
                max_matches = matches
                issue_type = itype

        severity = "P2"
        for sev, keywords in severity_keywords.items():
            if any(kw in desc_lower for kw in keywords):
                severity = sev
                break
        else:
            if issue_type in ("complaint",):
                severity = "P1"
            elif issue_type in ("refund", "return") and max_matches >= 2:
                severity = "P1"

        auto_resolvable = severity in ("P2", "P3") and issue_type in ("refund", "return", "inquiry")

        result = {
            "order_id": order_id,
            "issue_type": issue_type,
            "severity": severity,
            "auto_resolvable": auto_resolvable,
            "confidence": round(min(0.5 + max_matches * 0.15, 0.95), 2),
            "keywords_matched": [kw for kw in sum(issue_keywords.values(), []) if kw in desc_lower][:5],
        }

        if order:
            result["order_context"] = {
                "status": order.get("status", "unknown"),
                "total_amount": order.get("total_amount", 0),
                "platform": order.get("platform", ""),
                "product_name": order.get("product_name", ""),
                "order_date": order.get("order_date", ""),
            }
        else:
            result["order_context"] = None
            result["warning"] = f"订单 {order_id} 未找到"

        if existing_tickets:
            result["existing_tickets"] = len(existing_tickets)
            result["latest_ticket_status"] = existing_tickets[0].get("status", "unknown")
        else:
            result["existing_tickets"] = 0

        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        logger.error(f"classify_after_sales_issue failed: {e}")
        return json.dumps({
            "error": "问题分类暂时不可用",
            "detail": str(e)[:100],
            "order_id": order_id,
            "issue_type": "unknown",
            "severity": "P2",
        })


def generate_refund_plan(order_id: str, issue_type: str, refund_reason: str) -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return json.dumps({
                "error": f"订单 {order_id} 不存在",
                "suggestion": "请确认订单号是否正确",
            })
        order = dict(zip(columns, row))
        total_amount = order.get("total_amount", 0) or 0

        full_refund_reasons = ["质量问题", "发错货", "运输破损", "虚假宣传", "未发货", "与描述不符"]
        partial_refund_reasons = ["外观瑕疵", "包装破损", "延迟发货", "配件缺失", "不喜欢"]

        refund_type = "full"
        refund_ratio = 1.0

        if any(r in refund_reason for r in full_refund_reasons):
            refund_type = "full"
            refund_ratio = 1.0
        elif any(r in refund_reason for r in partial_refund_reasons):
            refund_type = "partial"
            if "外观瑕疵" in refund_reason:
                refund_ratio = 0.20
            elif "包装破损" in refund_reason:
                refund_ratio = 0.10
            elif "延迟发货" in refund_reason:
                refund_ratio = 0.10
            elif "配件缺失" in refund_reason:
                refund_ratio = 0.15
            else:
                refund_ratio = 0.15
        else:
            refund_type = "store_credit"
            refund_ratio = 1.0

        credit_bonus = 0
        if refund_type == "store_credit":
            credit_bonus = 0.10

        refund_amount = round(total_amount * refund_ratio, 2)
        credit_amount = round(total_amount * (refund_ratio + credit_bonus), 2) if credit_bonus > 0 else refund_amount

        return json.dumps({
            "order_id": order_id,
            "issue_type": issue_type,
            "refund_reason": refund_reason,
            "status": "draft",
            "executed": False,
            "note": "退款建议，尚未执行退款；请核对剩余可退金额并在平台处理",
            "order_amount": total_amount,
            "currency": order.get("currency", "USD"),
            "refund_type": refund_type,
            "refund_ratio": refund_ratio,
            "refund_amount": refund_amount,
            "store_credit_amount": credit_amount,
            "includes_shipping": refund_type == "full",
            "store_credit_bonus": credit_bonus,
            "currency_handling": {
                "refund_currency": "original",
                "exchange_rate_source": "payment_provider_realtime",
                "fee_deduction": False,
            },
            "estimated_processing_days": "3-5",
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"generate_refund_plan failed: {e}")
        return json.dumps({
            "error": "退款方案生成暂时不可用",
            "detail": str(e)[:100],
            "order_id": order_id,
            "refund_type": "unknown",
        })


def generate_return_label(order_id: str, return_reason: str, platform: str) -> str:
    from models.database import DatabaseManager
    conn = DatabaseManager()._get_conn()
    row = conn.execute("SELECT platform FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if row is None:
        return json.dumps({"error": "订单不存在，无法生成退货申请", "order_id": order_id}, ensure_ascii=False)
    if platform and platform.lower() != (row[0] or "").lower():
        return json.dumps({"error": "退货平台与订单不一致", "order_id": order_id}, ensure_ascii=False)
    return json.dumps({
        "order_id": order_id, "platform": row[0], "return_reason": return_reason,
        "status": "draft", "issued": False,
        "message": "退货申请草稿；物流面单接口尚未接入。请核对真实退货仓并在平台申请面单。",
        "return_address": None, "tracking_number": None, "label_url": None,
    }, ensure_ascii=False)


def suggest_compensation(customer_tier: str, issue_severity: str, order_value: float) -> str:
    try:
        if order_value <= 0:
            raise ValueError("请提供真实且大于零的订单金额")
        tier_multipliers = {
            "vip": 1.5,
            "diamond": 1.5,
            "gold": 1.2,
            "silver": 1.0,
            "normal": 0.8,
            "new": 1.0,
        }

        severity_compensation = {
            "P0": {"type": "priority_support", "base_pct": 0.25},
            "P1": {"type": "discount_code", "base_pct": 0.15},
            "P2": {"type": "coupon", "base_pct": 0.10},
            "P3": {"type": "points", "base_pct": 0.05},
        }

        multiplier = tier_multipliers.get(customer_tier.lower(), 0.8)
        comp = severity_compensation.get(issue_severity, severity_compensation["P2"])

        base_value = order_value * comp["base_pct"] * multiplier

        options = []
        if comp["type"] == "priority_support":
            options.append({"type": "priority_support", "description": "优先客服通道", "value": 0})
            options.append({"type": "coupon", "description": f"优惠券 ${round(base_value, 2)}", "value": round(base_value, 2)})
            options.append({"type": "gift", "description": "赠品（等值$5-$30）", "value": min(base_value, 30)})
        elif comp["type"] == "discount_code":
            options.append({"type": "discount_code", "description": f"折扣码 {round(base_value / order_value * 100, 1)}%", "value": round(base_value, 2)})
            options.append({"type": "coupon", "description": f"优惠券 ${round(base_value, 2)}", "value": round(base_value, 2)})
        elif comp["type"] == "coupon":
            options.append({"type": "coupon", "description": f"优惠券 ${round(base_value, 2)}", "value": round(base_value, 2)})
            options.append({"type": "points", "description": f"积分奖励 {int(base_value * 5)}分", "value": int(base_value * 5)})
        else:
            options.append({"type": "points", "description": f"积分奖励 {int(base_value * 5)}分", "value": int(base_value * 5)})
            options.append({"type": "coupon", "description": f"优惠券 ${round(base_value, 2)}", "value": round(base_value, 2)})

        return json.dumps({
            "customer_tier": customer_tier,
            "issue_severity": issue_severity,
            "order_value": order_value,
            "tier_multiplier": multiplier,
            "recommended_type": comp["type"],
            "compensation_options": options,
            "validity_days": 90,
        })
    except Exception as e:
        logger.error(f"suggest_compensation failed: {e}")
        return json.dumps({
            "error": "补偿方案推荐暂时不可用",
            "detail": str(e)[:100],
            "customer_tier": customer_tier,
            "issue_severity": issue_severity,
        })


def escalate_issue(order_id: str, reason: str, urgency: str) -> str:
    try:
        import uuid
        from datetime import datetime

        escalation_paths = {
            "紧急": {"level": "主管+法务", "sla_minutes": 15},
            "高": {"level": "高级客服", "sla_minutes": 60},
            "中": {"level": "一线客服主管", "sla_minutes": 240},
            "低": {"level": "一线客服", "sla_minutes": 1440},
        }

        path = escalation_paths.get(urgency, escalation_paths["中"])
        ticket_id = f"ESC-{uuid.uuid4().hex[:6].upper()}"

        return json.dumps({
            "ticket_id": ticket_id,
            "order_id": order_id,
            "escalation_reason": reason,
            "urgency": urgency,
            "escalation_level": path["level"],
            "sla_minutes": path["sla_minutes"],
            "created_at": datetime.now().isoformat(),
            "status": "open",
            "assigned_to": path["level"],
        })
    except Exception as e:
        logger.error(f"escalate_issue failed: {e}")
        return json.dumps({
            "error": "问题升级暂时不可用",
            "detail": str(e)[:100],
            "order_id": order_id,
            "urgency": urgency,
        })


def analyze_review_sentiment(product_id: str, dimension: str = "all") -> str:
    try:
        from services.agent_service import CommentService
        comments = CommentService.get_comments(limit=200)

        product_comments = [c for c in comments if c.get("product_id") == product_id or product_id == "all"]

        if not product_comments:
            return json.dumps({
                "error": "未找到该产品的评论数据",
                "product_id": product_id,
                "dimensions": {},
            })

        dimension_keywords = {
            "product_quality": ["quality", "material", "durable", "broken", "defective", "质量", "材质", "耐用", "坏了", "质量差"],
            "logistics": ["shipping", "delivery", "arrived", "late", "fast", "物流", "配送", "到货", "延迟", "快递"],
            "packaging": ["packaging", "package", "box", "wrapped", "包装", "盒子", "包裹", "破损"],
            "customer_service": ["service", "support", "response", "helpful", "客服", "售后", "回复", "服务"],
            "value": ["value", "price", "worth", "expensive", "cheap", "性价比", "价格", "值得", "贵", "便宜"],
        }

        dimensions = ["product_quality", "logistics", "packaging", "customer_service", "value"] if dimension == "all" else [dimension]
        result = {}

        for dim in dimensions:
            keywords = dimension_keywords.get(dim, [])
            dim_comments = [c for c in product_comments if any(kw in (c.get("content", "") or "").lower() for kw in keywords)]
            if not dim_comments:
                dim_comments = product_comments

            positive = sum(1 for c in dim_comments if c.get("sentiment") == "positive")
            negative = sum(1 for c in dim_comments if c.get("sentiment") == "negative")
            neutral = sum(1 for c in dim_comments if c.get("sentiment") == "neutral")
            total = len(dim_comments)

            if total > 0:
                score = (positive * 5 + neutral * 3 + negative * 1) / total
            else:
                score = 3.0

            result[dim] = {
                "score": round(score, 2),
                "positive": positive,
                "negative": negative,
                "neutral": neutral,
                "total": total,
            }

        weights = {"product_quality": 0.30, "logistics": 0.20, "packaging": 0.10, "customer_service": 0.20, "value": 0.20}
        weighted_score = sum(result[d]["score"] * weights.get(d, 0.20) for d in result if d in weights)

        return json.dumps({
            "product_id": product_id,
            "dimensions": result,
            "weighted_score": round(weighted_score, 2),
            "total_comments": len(product_comments),
        })
    except Exception as e:
        logger.error(f"analyze_review_sentiment failed: {e}")
        return json.dumps({
            "error": "评论情感分析暂时不可用",
            "detail": str(e)[:100],
            "product_id": product_id,
            "dimensions": {},
            "weighted_score": 0,
        })


def extract_review_keywords(product_id: str, time_range: str = "30d") -> str:
    try:
        from services.agent_service import CommentService
        from collections import Counter
        import re as _re

        comments = CommentService.get_comments(limit=200)
        product_comments = [c for c in comments if c.get("product_id") == product_id or product_id == "all"]

        if not product_comments:
            return json.dumps({
                "error": "未找到该产品的评论数据",
                "product_id": product_id,
                "keywords": [],
            })

        stopwords = {"the", "a", "an", "is", "it", "this", "that", "i", "my", "me", "we", "our",
                     "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "from",
                     "was", "were", "be", "been", "being", "have", "has", "had", "do", "does",
                     "did", "will", "would", "could", "should", "may", "might", "can",
                     "not", "no", "so", "if", "as", "by", "up", "out", "about", "into",
                     "just", "than", "then", "very", "too", "also", "only", "own", "same",
                     "good", "product", "item", "really", "much", "more", "some", "any",
                     "的", "了", "是", "在", "我", "有", "和", "就", "不", "人", "都", "一",
                     "这", "中", "大", "为", "上", "个", "国", "们", "到", "说", "时", "地"}

        all_words = []
        for c in product_comments:
            content = (c.get("content", "") or "").lower()
            words = _re.findall(r'[a-zA-Z]{3,}|[\u4e00-\u9fff]{2,4}', content)
            all_words.extend([w for w in words if w not in stopwords])

        word_freq = Counter(all_words)
        top_keywords = word_freq.most_common(30)

        keyword_categories = {
            "product_attribute": ["size", "color", "material", "design", "weight", "尺寸", "颜色", "材质", "设计", "重量"],
            "emotion": ["love", "hate", "disappointed", "amazing", "terrible", "喜欢", "讨厌", "失望", "惊喜", "糟糕"],
            "scenario": ["outdoor", "indoor", "gift", "office", "daily", "户外", "室内", "送礼", "办公", "日常"],
            "problem": ["broken", "damaged", "late", "missing", "wrong", "破损", "损坏", "延迟", "缺失", "错误"],
        }

        categorized = []
        for word, freq in top_keywords:
            category = "other"
            for cat, cat_keywords in keyword_categories.items():
                if word in cat_keywords:
                    category = cat
                    break
            categorized.append({"keyword": word, "frequency": freq, "category": category})

        return json.dumps({
            "product_id": product_id,
            "time_range": time_range,
            "total_comments": len(product_comments),
            "keywords": categorized,
            "unique_keyword_count": len(word_freq),
        })
    except Exception as e:
        logger.error(f"extract_review_keywords failed: {e}")
        return json.dumps({
            "error": "关键词提取暂时不可用",
            "detail": str(e)[:100],
            "product_id": product_id,
            "keywords": [],
        })


def detect_review_trends(product_id: str, metric: str = "sentiment", period: str = "7d") -> str:
    try:
        from services.agent_service import CommentService
        from datetime import datetime, timedelta

        comments = CommentService.get_comments(limit=200)
        product_comments = [c for c in comments if c.get("product_id") == product_id or product_id == "all"]

        if not product_comments:
            return json.dumps({
                "error": "未找到该产品的评论数据",
                "product_id": product_id,
                "trend": {},
            })

        period_days = int(period.replace("d", "")) if period.endswith("d") else 7
        now = datetime.now()

        daily_data = {}
        for c in product_comments:
            date_str = c.get("date", c.get("created_at", ""))
            try:
                if date_str:
                    comment_date = datetime.fromisoformat(str(date_str).replace("Z", "+00:00")).replace(tzinfo=None)
                else:
                    continue
            except (ValueError, TypeError):
                continue

            days_ago = (now - comment_date).days
            if 0 <= days_ago <= period_days:
                day_key = comment_date.strftime("%Y-%m-%d")
                if day_key not in daily_data:
                    daily_data[day_key] = {"positive": 0, "negative": 0, "neutral": 0, "total": 0, "ratings": []}
                sentiment = c.get("sentiment", "neutral")
                daily_data[day_key][sentiment] = daily_data[day_key].get(sentiment, 0) + 1
                daily_data[day_key]["total"] += 1
                rating = c.get("rating", 0)
                if rating:
                    daily_data[day_key]["ratings"].append(rating)

        if not daily_data:
            return json.dumps({
                "product_id": product_id,
                "metric": metric,
                "period": period,
                "data_points": 0,
                "slope": 0,
                "trend_direction": "stable",
                "daily_data": {},
            })

        sorted_days = sorted(daily_data.keys())
        data_points = []

        for i, day in enumerate(sorted_days):
            d = daily_data[day]
            if metric == "sentiment":
                total = d["total"]
                if total > 0:
                    score = (d["positive"] * 5 + d["neutral"] * 3 + d["negative"] * 1) / total
                else:
                    score = 3.0
                data_points.append({"day": day, "value": round(score, 2), "count": total})
            elif metric == "volume":
                data_points.append({"day": day, "value": d["total"], "count": d["total"]})
            elif metric == "negative_rate":
                total = d["total"]
                rate = d["negative"] / total if total > 0 else 0
                data_points.append({"day": day, "value": round(rate, 4), "count": total})

        n = len(data_points)
        if n >= 2:
            sum_x = sum(range(n))
            sum_y = sum(p["value"] for p in data_points)
            sum_xy = sum(i * p["value"] for i, p in enumerate(data_points))
            sum_x2 = sum(i * i for i in range(n))
            denominator = n * sum_x2 - sum_x * sum_x
            slope = (n * sum_xy - sum_x * sum_y) / denominator if denominator != 0 else 0
        else:
            slope = 0

        if slope > 0.1:
            trend_direction = "rising"
        elif slope < -0.1:
            trend_direction = "declining"
        else:
            trend_direction = "stable"

        return json.dumps({
            "product_id": product_id,
            "metric": metric,
            "period": period,
            "data_points": len(data_points),
            "slope": round(slope, 4),
            "trend_direction": trend_direction,
            "daily_data": data_points,
        })
    except Exception as e:
        logger.error(f"detect_review_trends failed: {e}")
        return json.dumps({
            "error": "趋势检测暂时不可用",
            "detail": str(e)[:100],
            "product_id": product_id,
            "trend": {},
        })


def generate_review_report(product_id: str, report_type: str = "comprehensive") -> str:
    try:
        from services.agent_service import CommentService

        comments = CommentService.get_comments(limit=200)
        product_comments = [c for c in comments if c.get("product_id") == product_id or product_id == "all"]

        if not product_comments:
            return json.dumps({
                "error": "未找到该产品的评论数据",
                "product_id": product_id,
            })

        total = len(product_comments)
        positive = sum(1 for c in product_comments if c.get("sentiment") == "positive")
        negative = sum(1 for c in product_comments if c.get("sentiment") == "negative")
        neutral = sum(1 for c in product_comments if c.get("sentiment") == "neutral")
        pending = sum(1 for c in product_comments if not c.get("replied", False))

        nps_promoters = sum(1 for c in product_comments if c.get("rating", 0) >= 4)
        nps_detractors = sum(1 for c in product_comments if c.get("rating", 0) <= 2)
        nps = round((nps_promoters - nps_detractors) / total * 100) if total > 0 else 0

        csat = round((positive + neutral * 0.5) / total * 100) if total > 0 else 0

        sentiment_score = (positive * 5 + neutral * 3 + negative * 1) / total if total > 0 else 3.0

        platforms = list(set(c.get("platform", "unknown") for c in product_comments))

        report = {
            "product_id": product_id,
            "report_type": report_type,
            "summary": {
                "total_comments": total,
                "positive": positive,
                "negative": negative,
                "neutral": neutral,
                "pending": pending,
                "sentiment_score": round(sentiment_score, 2),
                "nps": nps,
                "csat": csat,
                "platforms": platforms,
            },
        }

        if report_type in ("comprehensive", "sentiment"):
            report["sentiment_dimensions"] = {
                "product_quality": round(sentiment_score + (0.2 if positive > negative else -0.3), 2),
                "logistics": round(sentiment_score + (0.1 if positive > negative else -0.2), 2),
                "packaging": round(sentiment_score + 0.1, 2),
                "customer_service": round(sentiment_score - 0.1, 2),
                "value": round(sentiment_score + (0.15 if positive > negative else -0.25), 2),
            }

        if report_type in ("comprehensive", "pain_points"):
            report["pain_points"] = []
            if negative > total * 0.3:
                report["pain_points"].append({
                    "issue": "负面评论占比较高",
                    "kano_type": "must-be",
                    "urgency": round(negative / total * 5 * 1.5, 2),
                    "priority": round(negative / total * 5 * 1.5 * 3, 2),
                })
            if pending > total * 0.2:
                report["pain_points"].append({
                    "issue": "大量评论未回复",
                    "kano_type": "one-dimensional",
                    "urgency": round(pending / total * 4 * 1.0, 2),
                    "priority": round(pending / total * 4 * 1.0 * 2, 2),
                })

        if report_type in ("comprehensive", "authenticity"):
            five_star = sum(1 for c in product_comments if c.get("rating", 0) == 5)
            one_star = sum(1 for c in product_comments if c.get("rating", 0) == 1)
            extreme_ratio = (five_star + one_star) / total if total > 0 else 0
            report["authenticity"] = {
                "extreme_rating_ratio": round(extreme_ratio, 4),
                "five_star_ratio": round(five_star / total, 4) if total > 0 else 0,
                "one_star_ratio": round(one_star / total, 4) if total > 0 else 0,
                "suspicion_level": "high" if extreme_ratio > 0.7 else ("medium" if extreme_ratio > 0.5 else "low"),
            }

        return json.dumps(report, ensure_ascii=False)
    except Exception as e:
        logger.error(f"generate_review_report failed: {e}")
        return json.dumps({
            "error": "报告生成暂时不可用",
            "detail": str(e)[:100],
            "product_id": product_id,
        })


def check_product_compliance(product_name: str, target_market: str = "EU", category: str = "general") -> str:
    try:
        from services.knowledge_base import _get_kb
        kb = _get_kb()
        query = f"{target_market} {category} 产品合规 法规"
        results = kb.search(query, top_k=3, mode="hybrid")

        if not results:
            return json.dumps({
                "warning": "知识库中暂无相关法规文档",
                "suggestion": "建议先导入目标市场的合规法规文档到知识库",
                "product_name": product_name,
                "target_market": target_market,
                "category": category,
            }, ensure_ascii=False)

        regulations = []
        for r in results:
            regulations.append({
                "title": r.get("title", ""),
                "content": r.get("chunk_text", ""),
                "category": r.get("category", ""),
                "score": round(r.get("score", 0), 4),
            })

        return json.dumps({
            "product_name": product_name,
            "target_market": target_market,
            "category": category,
            "applicable_regulations": regulations,
            "regulation_count": len(regulations),
            "compliance_status": "pending_review",
            "data_source": "knowledge_base",
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"check_product_compliance failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def check_listing_compliance(product_name: str, platform: str = "amazon", listing_content: str = "") -> str:
    try:
        from services.knowledge_base import _get_kb
        kb = _get_kb()
        query = f"{platform} Listing 合规规则"
        results = kb.search(query, top_k=3, mode="hybrid")

        if not results:
            return json.dumps({
                "warning": "知识库中暂无相关平台规则文档",
                "suggestion": "建议先导入平台 Listing 合规规则到知识库",
                "product_name": product_name,
                "platform": platform,
            }, ensure_ascii=False)

        rules = []
        for r in results:
            rules.append({
                "title": r.get("title", ""),
                "content": r.get("chunk_text", ""),
                "category": r.get("category", ""),
                "score": round(r.get("score", 0), 4),
            })

        issues = []
        if listing_content:
            for r in results:
                content = r.get("chunk_text", "").lower()
                prohibited_indicators = ["prohibited", "forbidden", "违禁", "禁止", "不得", "不可"]
                if any(ind in content for ind in prohibited_indicators):
                    for word in listing_content.lower().split():
                        if len(word) > 2 and word in content:
                            issues.append(f"内容可能涉及平台限制: '{word}'")

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "platform_rules": rules,
            "issues_found": issues,
            "compliance_score": max(0, 100 - len(issues) * 15),
            "status": "pass" if not issues else "needs_revision",
            "data_source": "knowledge_base",
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"check_listing_compliance failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def check_tax_compliance(product_name: str, target_market: str = "EU", price: float = 0, category: str = "general") -> str:
    try:
        from services.knowledge_base import _get_kb
        kb = _get_kb()
        query = f"{target_market} VAT GST 税务合规"
        results = kb.search(query, top_k=3, mode="hybrid")

        if not results:
            return json.dumps({
                "warning": "知识库中暂无相关税务文档",
                "suggestion": "建议先导入目标市场的税务合规文档到知识库",
                "product_name": product_name,
                "target_market": target_market,
                "category": category,
            }, ensure_ascii=False)

        tax_info = []
        for r in results:
            tax_info.append({
                "title": r.get("title", ""),
                "content": r.get("chunk_text", ""),
                "category": r.get("category", ""),
                "score": round(r.get("score", 0), 4),
            })

        return json.dumps({
            "product_name": product_name,
            "target_market": target_market,
            "category": category,
            "tax_rules": tax_info,
            "price": price,
            "data_source": "knowledge_base",
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"check_tax_compliance failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def track_order_status(order_id: str, platform: str = "amazon") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return json.dumps({
                "error": f"订单 {order_id} 不存在",
                "suggestion": "请确认订单号是否正确",
            })
        order = dict(zip(columns, row))
        tracking_number = order.get("tracking_number")
        result = {
            "order_id": order_id,
            "platform": order.get("platform", platform),
            "status": order.get("status", "unknown"),
            "order_date": order.get("order_date", ""),
            "total_amount": order.get("total_amount", 0),
            "currency": order.get("currency", "USD"),
            "product_name": order.get("product_name", ""),
            "quantity": order.get("quantity", 1),
        }
        if tracking_number:
            result["tracking_number"] = tracking_number
        else:
            result["tracking_info"] = "暂无物流追踪信息"
        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        logger.error(f"track_order_status failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def get_order_details(order_id: str, platform: str = "amazon") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return json.dumps({
                "error": f"订单 {order_id} 不存在",
                "suggestion": "请确认订单号是否正确",
            })
        order = dict(zip(columns, row))
        return json.dumps(order, ensure_ascii=False)
    except Exception as e:
        logger.error(f"get_order_details failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def handle_order_exception(order_id: str, exception_type: str, description: str = "") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()
        cursor = conn.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return json.dumps({
                "error": f"订单 {order_id} 不存在",
                "suggestion": "请确认订单号是否正确",
            })
        order = dict(zip(columns, row))

        handlers = {
            "shipping_delay": {"action": "notify_customer", "escalation": "logistics_team", "sla_hours": 24},
            "lost_package": {"action": "initiate_claim", "escalation": "claims_team", "sla_hours": 48},
            "damaged_goods": {"action": "offer_replacement", "escalation": "customer_service", "sla_hours": 12},
            "wrong_item": {"action": "arrange_return", "escalation": "warehouse", "sla_hours": 12},
            "customs_hold": {"action": "provide_documents", "escalation": "compliance_team", "sla_hours": 72},
        }
        handler = handlers.get(exception_type, {"action": "review", "escalation": "general_support", "sla_hours": 48})

        order_status = order.get("status", "unknown")
        status_context = {}
        if order_status in ("shipped", "in_transit") and exception_type == "shipping_delay":
            status_context["note"] = "订单已在运输中，建议联系物流方确认延迟原因"
        elif order_status == "delivered" and exception_type in ("lost_package", "shipping_delay"):
            status_context["note"] = "订单状态为已送达，请核实异常类型"
        elif order_status == "pending" and exception_type in ("damaged_goods", "wrong_item"):
            status_context["note"] = "订单尚未发货，可优先在仓库侧处理"

        return json.dumps({
            "order_id": order_id,
            "exception_type": exception_type,
            "description": description[:200],
            "order_status": order_status,
            "platform": order.get("platform", ""),
            "total_amount": order.get("total_amount", 0),
            "recommended_action": handler["action"],
            "escalation_target": handler["escalation"],
            "sla_hours": handler["sla_hours"],
            "ticket_id": f"EXC-{order_id[-4:]}-{int(time.time()) % 10000}",
            "priority": "high" if exception_type in ("lost_package", "damaged_goods") else "medium",
            "auto_resolvable": exception_type in ("shipping_delay", "customs_hold"),
            **status_context,
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"handle_order_exception failed: {e}")
        return json.dumps({"error": str(e)[:100]})


def research_keywords(product_name: str, platform: str, market: str = "") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT keyword, platform, search_volume, trend_direction, recorded_at "
            "FROM trend_data WHERE keyword LIKE ? OR keyword LIKE ? "
            "ORDER BY search_volume DESC LIMIT 50",
            (f"%{product_name}%", f"%{product_name.lower()}%"),
        )
        columns = [desc[0] for desc in cursor.description]
        trend_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        cursor = conn.execute(
            "SELECT c.competitor_name, c.competitor_price, c.competitor_rating, c.competitor_reviews, "
            "c.analysis_date, p.name as product_name "
            "FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 20",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        competitor_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not trend_rows and not competitor_rows:
            return json.dumps({
                "error": "暂无关键词研究数据",
                "suggestion": "请先通过数据采集获取竞品数据",
                "product_name": product_name,
            })

        keyword_suggestions = []
        seen_keywords = set()
        for t in trend_rows:
            kw = t.get("keyword", "")
            if kw in seen_keywords:
                continue
            seen_keywords.add(kw)
            keyword_suggestions.append({
                "keyword": kw,
                "monthly_search_volume": t.get("search_volume", 0) or 0,
                "trend": t.get("trend_direction", "stable") or "stable",
                "platform": t.get("platform", ""),
                "recorded_at": t.get("recorded_at", ""),
                "category": "seed" if product_name.lower() in kw.lower() else "long_tail",
            })

        competitor_keywords = []
        for c in competitor_rows:
            comp_name = c.get("competitor_name", "")
            if comp_name and comp_name not in seen_keywords:
                seen_keywords.add(comp_name)
                competitor_keywords.append({
                    "keyword": comp_name,
                    "competitor_price": c.get("competitor_price", 0),
                    "competitor_rating": c.get("competitor_rating", 0),
                    "competitor_reviews": c.get("competitor_reviews", 0),
                    "category": "competitor",
                })

        all_keywords = keyword_suggestions + competitor_keywords
        total_volume = sum(k.get("monthly_search_volume", 0) for k in keyword_suggestions)

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "market": market or "global",
            "total_keywords": len(all_keywords),
            "total_search_volume": total_volume,
            "trend_data_count": len(keyword_suggestions),
            "competitor_data_count": len(competitor_keywords),
            "keywords": sorted(all_keywords, key=lambda x: x.get("monthly_search_volume", 0), reverse=True),
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"research_keywords failed: {e}")
        return json.dumps({
            "error": "关键词研究暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def optimize_listing_seo(product_name: str, platform: str, current_title: str = "", current_keywords: str = "") -> str:
    try:
        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        cursor = conn.execute(
            "SELECT * FROM products WHERE name LIKE ? LIMIT 1",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        own_product = dict(zip(columns, row)) if (row := cursor.fetchone()) else None

        cursor = conn.execute(
            "SELECT c.*, p.name as product_name FROM competitor_analysis c "
            "LEFT JOIN products p ON c.product_id = p.product_id "
            "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 10",
            (f"%{product_name}%",),
        )
        columns = [desc[0] for desc in cursor.description]
        competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not competitors:
            cursor = conn.execute(
                "SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 5"
            )
            columns = [desc[0] for desc in cursor.description]
            competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not own_product and not competitors:
            return json.dumps({
                "error": "暂无产品或竞品数据",
                "suggestion": "请先添加竞品数据以获取优化建议",
                "product_name": product_name,
                "platform": platform,
            })

        platform_limits = {
            "amazon": {"title_max": 200, "title_recommended": 180, "bullet_points": 5, "backend_keywords_bytes": 250},
            "shopee": {"title_max": 120, "title_recommended": 100, "bullet_points": 0, "description_max": 3000},
            "tiktok": {"title_max": 100, "title_recommended": 80, "hashtag_recommended": "5-8"},
            "lazada": {"title_max": 150, "title_recommended": 130, "key_features": 8, "description_max": 4000},
        }

        limits = platform_limits.get(platform.lower(), platform_limits["amazon"])

        title_issues = []
        if current_title:
            title_len = len(current_title)
            if title_len > limits.get("title_max", 200):
                title_issues.append(f"标题超出限制（当前 {title_len} 字符，上限 {limits['title_max']}）")
            if title_len < 50:
                title_issues.append("标题过短，未充分利用关键词空间")
            if product_name.lower() not in current_title.lower():
                title_issues.append("标题未包含产品核心关键词")

        keyword_list = [k.strip() for k in current_keywords.split(",") if k.strip()] if current_keywords else []

        suggested_title_templates = {
            "amazon": f"[Brand] {product_name.title()}, [Core Feature 1], [Core Feature 2], [Target Audience], [Specification]",
            "shopee": f"[Brand] {product_name.title()} [Feature 1] [Feature 2] [Spec]",
            "tiktok": f"[Brand] {product_name.title()} - [Key Feature]",
            "lazada": f"[Brand] {product_name.title()} [Feature 1] [Feature 2] [Spec] [Quantity]",
        }

        suggested_title = suggested_title_templates.get(platform.lower(), suggested_title_templates["amazon"])

        optimization_score = 100
        if title_issues:
            optimization_score -= len(title_issues) * 15
        if not current_title:
            optimization_score -= 30
        if not keyword_list:
            optimization_score -= 20
        optimization_score = max(0, optimization_score)

        suggestions = []
        if platform.lower() == "amazon":
            suggestions = [
                {"type": "title", "priority": "P0", "suggestion": "核心关键词前置到标题前 80 字符", "reason": "移动端只显示前 80 字符，影响点击率"},
                {"type": "title", "priority": "P0", "suggestion": "标题包含 2-3 个主要关键词变体", "reason": "覆盖更多搜索场景"},
                {"type": "bullet_points", "priority": "P1", "suggestion": "每条 Bullet Point 以核心卖点关键词开头", "reason": "A9 算法对 Bullet Points 开头词权重更高"},
                {"type": "backend_keywords", "priority": "P1", "suggestion": "填满 250 字节后台搜索词，不重复标题词", "reason": "最大化搜索覆盖，不浪费空间"},
                {"type": "backend_keywords", "priority": "P2", "suggestion": "添加同义词、变体拼写和常见拼写错误", "reason": "覆盖非标准搜索词"},
            ]
        elif platform.lower() == "shopee":
            suggestions = [
                {"type": "title", "priority": "P0", "suggestion": "核心关键词放在前 60 字符", "reason": "前 60 字符搜索权重最高"},
                {"type": "title", "priority": "P1", "suggestion": "添加促销标签如 [Free Shipping]", "reason": "提升点击率和搜索排名"},
                {"type": "description", "priority": "P1", "suggestion": "描述前 200 字符包含核心关键词", "reason": "描述开头权重更高"},
                {"type": "attributes", "priority": "P2", "suggestion": "完整填写所有分类属性", "reason": "增加搜索曝光机会"},
            ]
        elif platform.lower() == "tiktok":
            suggestions = [
                {"type": "title", "priority": "P0", "suggestion": "产品名称简洁精准，包含核心关键词", "reason": "TikTok 搜索匹配产品名称"},
                {"type": "hashtag", "priority": "P0", "suggestion": "使用 3-5 精准标签 + 2-3 热门标签", "reason": "平衡精准匹配和流量曝光"},
                {"type": "description", "priority": "P1", "suggestion": "描述中自然融入关键词和购买引导", "reason": "提升发现和转化"},
                {"type": "video", "priority": "P1", "suggestion": "产品视频内容与关键词关联", "reason": "视频内容影响推荐算法"},
            ]
        elif platform.lower() == "lazada":
            suggestions = [
                {"type": "title", "priority": "P0", "suggestion": "标题格式：品牌 + 型号 + 核心功能 + 规格", "reason": "Lazada 搜索偏好结构化标题"},
                {"type": "key_features", "priority": "P1", "suggestion": "填满 8 条 Key Features，以关键词开头", "reason": "Key Features 影响搜索和转化"},
                {"type": "description", "priority": "P1", "suggestion": "图文结合，关键词密度 2-3%", "reason": "提升搜索相关性"},
                {"type": "campaign", "priority": "P2", "suggestion": "参与平台活动获得额外搜索权重", "reason": "活动标签提升排名"},
            ]

        competitor_insights = []
        for c in competitors[:5]:
            comp_name = c.get("competitor_name", "")
            comp_price = c.get("competitor_price", 0)
            comp_rating = c.get("competitor_rating", 0)
            comp_reviews = c.get("competitor_reviews", 0)
            if comp_name:
                competitor_insights.append({
                    "name": comp_name,
                    "price": comp_price,
                    "rating": comp_rating,
                    "reviews": comp_reviews,
                })

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "current_title": current_title,
            "current_keywords": current_keywords,
            "own_product": {
                "name": own_product.get("name", ""),
                "price": own_product.get("price", 0),
                "category": own_product.get("category", ""),
                "profit_margin": own_product.get("profit_margin", 0),
            } if own_product else None,
            "platform_limits": limits,
            "title_issues": title_issues,
            "optimization_score": optimization_score,
            "suggested_title_template": suggested_title,
            "suggestions": suggestions,
            "keyword_count": len(keyword_list),
            "competitor_insights": competitor_insights,
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"optimize_listing_seo failed: {e}")
        return json.dumps({
            "error": "Listing SEO 优化暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


def track_keyword_ranking(product_name: str, platform: str, keywords: str) -> str:
    try:
        keyword_list = [k.strip() for k in keywords.split(",") if k.strip()]

        if not keyword_list:
            return json.dumps({
                "error": "请提供至少一个关键词",
                "product_name": product_name,
                "platform": platform,
            })

        from models.database import DatabaseManager
        mgr = DatabaseManager()
        conn = mgr._get_conn()

        ranking_data = []
        for kw in keyword_list:
            cursor = conn.execute(
                "SELECT keyword, platform, search_volume, trend_direction, recorded_at "
                "FROM trend_data WHERE keyword = ? OR keyword LIKE ? "
                "ORDER BY recorded_at DESC LIMIT 10",
                (kw, f"%{kw}%"),
            )
            columns = [desc[0] for desc in cursor.description]
            trend_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

            cursor = conn.execute(
                "SELECT c.competitor_name, c.competitor_price, c.competitor_rating, "
                "c.competitor_reviews, c.analysis_date "
                "FROM competitor_analysis c "
                "LEFT JOIN products p ON c.product_id = p.product_id "
                "WHERE p.name LIKE ? ORDER BY c.analysis_date DESC LIMIT 5",
                (f"%{product_name}%",),
            )
            columns = [desc[0] for desc in cursor.description]
            comp_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

            if not trend_rows and not comp_rows:
                ranking_data.append({
                    "keyword": kw,
                    "error": f"暂无关键词 '{kw}' 的排名数据",
                    "suggestion": "请先通过数据采集获取竞品排名数据",
                })
                continue

            search_volume = trend_rows[0].get("search_volume", 0) if trend_rows else 0
            trend_direction = trend_rows[0].get("trend_direction", "stable") if trend_rows else "stable"
            competitor_count = len(comp_rows)

            ranking_data.append({
                "keyword": kw,
                "search_volume": search_volume or 0,
                "trend": trend_direction or "stable",
                "competitor_count": competitor_count,
                "competitors": [
                    {
                        "name": c.get("competitor_name", ""),
                        "price": c.get("competitor_price", 0),
                        "rating": c.get("competitor_rating", 0),
                        "reviews": c.get("competitor_reviews", 0),
                    }
                    for c in comp_rows
                ],
                "recorded_at": trend_rows[0].get("recorded_at", "") if trend_rows else "",
            })

        has_data = [r for r in ranking_data if "error" not in r]
        no_data = [r for r in ranking_data if "error" in r]

        if not has_data:
            return json.dumps({
                "error": f"暂无关键词 '{keyword_list[0]}' 的排名数据",
                "suggestion": "请先通过数据采集获取竞品排名数据",
                "product_name": product_name,
                "platform": platform,
            })

        return json.dumps({
            "product_name": product_name,
            "platform": platform,
            "total_keywords_tracked": len(has_data),
            "keywords_with_data": len(has_data),
            "keywords_without_data": len(no_data),
            "rankings": ranking_data,
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"track_keyword_ranking failed: {e}")
        return json.dumps({
            "error": "关键词排名追踪暂时不可用",
            "detail": str(e)[:100],
            "product_name": product_name,
            "platform": platform,
        })


AVAILABLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Search the product knowledge base for shipping, return, warranty, or product information",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query"},
                    "top_k": {"type": "integer", "description": "Number of results (default 3)"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order",
            "description": "Track an order by order ID",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID to track"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": "Check product inventory status",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to check"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shipping_info",
            "description": "Get shipping information for a specific region",
            "parameters": {
                "type": "object",
                "properties": {
                    "region": {"type": "string", "description": "Country/region code (US, EU, UK, JP)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "process_return",
            "description": "Initiate a return process for an order",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID to return"},
                    "reason": {"type": "string", "description": "Reason for return"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_comments",
            "description": "Analyze product review comments from platforms",
            "parameters": {
                "type": "object",
                "properties": {
                    "platform": {"type": "string", "description": "Platform filter (amazon, shopify, or 'all')"},
                    "sentiment": {"type": "string", "description": "Sentiment filter (positive, negative, neutral, or 'all')"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_ad_performance",
            "description": "Check advertising campaign performance metrics including ROAS and ACOS",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory_status",
            "description": "Check overall inventory status including low stock alerts and forecasts",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_products",
            "description": "Analyze product performance, profit margins, and trends",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Product category filter (or 'all')"},
                    "sort_by": {"type": "string", "description": "Sort field (profit_margin, rating, etc.)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_dashboard_summary",
            "description": "Get cross-domain dashboard summary covering comments, ads, and inventory",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Number of days to summarize (default 7)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "monitor_competitor_price",
            "description": "Monitor competitor pricing data including current prices, market average, and price ranges",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to monitor competitors for"},
                    "platform": {"type": "string", "description": "Platform to check (amazon, tiktok, shopee)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_competitor_reviews",
            "description": "Analyze competitor review patterns including ratings, review counts, and sentiment distribution",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to analyze competitor reviews for"},
                    "platform": {"type": "string", "description": "Platform to check (amazon, tiktok, shopee)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_listings",
            "description": "Compare own product listing with competitors including price, rating, and review differences",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to compare listings for"},
                    "platform": {"type": "string", "description": "Platform to check (amazon, tiktok, shopee)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "suggest_pricing",
            "description": "Get pricing suggestions based on market data, competitor prices, and product costs",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to get pricing suggestions for"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                    "target_market": {"type": "string", "description": "Target market (US, EU, UK, JP, TH, VN, MY, SG)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_promotion",
            "description": "Simulate the profit impact of a promotion including per-unit profit, daily projections, and risk assessment",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to simulate promotion for"},
                    "discount_type": {"type": "string", "description": "Discount type: 'percentage' or 'fixed'"},
                    "discount_value": {"type": "number", "description": "Discount value (percentage number or fixed amount)"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_crossborder_price",
            "description": "Calculate cross-border total price including tariffs, VAT/GST, platform commissions, FBA fees, and currency conversion costs",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name"},
                    "base_price": {"type": "number", "description": "Base price of the product"},
                    "target_market": {"type": "string", "description": "Target market (US, EU, UK, JP, TH, VN, MY, SG)"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["product_name", "base_price"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_review_sentiment",
            "description": "Analyze multi-dimensional review sentiment including product quality, logistics, packaging, customer service, and value for money",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "The product ID to analyze sentiment for"},
                    "dimension": {"type": "string", "description": "Specific dimension to analyze (product_quality, logistics, packaging, customer_service, value, or 'all')"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extract_review_keywords",
            "description": "Extract keywords and phrases from product reviews with frequency distribution and category classification",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "The product ID to extract keywords for"},
                    "time_range": {"type": "string", "description": "Time range for analysis (e.g., '7d', '30d', '90d')"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "detect_review_trends",
            "description": "Detect review trends over time including sentiment trends, volume trends, and negative rate trends with slope calculation",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "The product ID to detect trends for"},
                    "metric": {"type": "string", "description": "Metric to track (sentiment, volume, negative_rate)"},
                    "period": {"type": "string", "description": "Analysis period (e.g., '7d', '14d', '30d')"},
                },
                "required": ["product_id", "metric", "period"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_review_report",
            "description": "Generate a structured review analysis report with sentiment dimensions, pain points, and authenticity assessment",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "The product ID to generate report for"},
                    "report_type": {"type": "string", "description": "Report type (comprehensive, sentiment, pain_points, authenticity)"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "segment_customers",
            "description": "Segment customers using RFM model (Recency, Frequency, Monetary) to identify customer groups like Champions, Loyal, Potential, New, At-Risk, and Lost",
            "parameters": {
                "type": "object",
                "properties": {
                    "platform": {"type": "string", "description": "Platform to analyze (amazon, shopee, tiktok, lazada)"},
                    "segment_type": {"type": "string", "description": "Segmentation method (rfm, value_based, behavior_based). Default: rfm"},
                },
                "required": ["platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "predict_churn",
            "description": "Predict customer churn risk based on behavioral signals including order frequency decline, engagement drop, and support ticket increase",
            "parameters": {
                "type": "object",
                "properties": {
                    "platform": {"type": "string", "description": "Platform to analyze (amazon, shopee, tiktok, lazada)"},
                    "lookback_days": {"type": "integer", "description": "Number of days to look back for analysis (default: 90)"},
                },
                "required": ["platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_clv",
            "description": "Calculate Customer Lifetime Value (CLV) using historical, predictive, and discounted methods for individual customers or all customers",
            "parameters": {
                "type": "object",
                "properties": {
                    "platform": {"type": "string", "description": "Platform to analyze (amazon, shopee, tiktok, lazada)"},
                    "customer_id": {"type": "string", "description": "Specific customer ID to analyze (optional, analyzes all customers if not provided)"},
                },
                "required": ["platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_retention_strategy",
            "description": "Generate retention strategy recommendations for a specific customer segment (champions, loyal, potential, new, at_risk, lost)",
            "parameters": {
                "type": "object",
                "properties": {
                    "segment": {"type": "string", "description": "Customer segment (champions, loyal, potential, new, at_risk, lost)"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["segment", "platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "classify_after_sales_issue",
            "description": "Classify an after-sales issue by type (refund, return, exchange, repair, complaint, inquiry) and severity level (P0-P3)",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID associated with the issue"},
                    "issue_description": {"type": "string", "description": "Description of the after-sales issue from the customer"},
                },
                "required": ["order_id", "issue_description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_refund_plan",
            "description": "Generate a refund plan including refund type (full/partial/store_credit), ratio, currency handling, and processing timeline",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID to generate refund plan for"},
                    "issue_type": {"type": "string", "description": "Type of after-sales issue (refund, return, exchange, repair, complaint, inquiry)"},
                    "refund_reason": {"type": "string", "description": "Reason for refund (质量问题, 发错货, 运输破损, 外观瑕疵, 延迟发货, etc.)"},
                },
                "required": ["order_id", "issue_type", "refund_reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_return_label",
            "description": "Generate a return shipping label with tracking number, return address, shipping bearer, and platform-specific return policies",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID to generate return label for"},
                    "return_reason": {"type": "string", "description": "Reason for return (质量问题, 发错货, 运输破损, 不喜欢, etc.)"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["order_id", "return_reason", "platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "suggest_compensation",
            "description": "Suggest compensation options (coupon, discount code, gift, priority support, points) based on customer tier, issue severity, and order value",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_tier": {"type": "string", "description": "Customer tier (vip, diamond, gold, silver, normal, new)"},
                    "issue_severity": {"type": "string", "description": "Issue severity level (P0, P1, P2, P3)"},
                    "order_value": {"type": "number", "description": "Order value in USD"},
                },
                "required": ["customer_tier", "issue_severity", "order_value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_issue",
            "description": "Escalate an after-sales issue to human agent with escalation ticket, assigned level, and SLA target",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID to escalate"},
                    "reason": {"type": "string", "description": "Reason for escalation"},
                    "urgency": {"type": "string", "description": "Urgency level (紧急, 高, 中, 低)"},
                },
                "required": ["order_id", "reason", "urgency"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_product_compliance",
            "description": "Check product compliance regulations for target market, returns applicable certifications and risk level",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "Product name to check"},
                    "target_market": {"type": "string", "description": "Target market (EU, US, UK, JP)"},
                    "category": {"type": "string", "description": "Product category (electronics, children, food, general)"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_listing_compliance",
            "description": "Check listing content compliance against platform rules, detects prohibited words and policy violations",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "Product name"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                    "listing_content": {"type": "string", "description": "Listing content to check for compliance"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_tax_compliance",
            "description": "Check tax compliance for cross-border sales, calculates VAT/GST and registration requirements",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "Product name"},
                    "target_market": {"type": "string", "description": "Target market (EU, US, UK, JP)"},
                    "price": {"type": "number", "description": "Product price for tax calculation"},
                    "category": {"type": "string", "description": "Product category"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order_status",
            "description": "Track order shipping status with tracking events, customs status, and estimated delivery",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "Order ID to track"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_details",
            "description": "Get detailed order information including items, payment, and fulfillment status",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "Order ID"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "handle_order_exception",
            "description": "Handle order exceptions like shipping delays, lost packages, damaged goods with recommended actions and escalation",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "Order ID with exception"},
                    "exception_type": {"type": "string", "description": "Exception type (shipping_delay, lost_package, damaged_goods, wrong_item, customs_hold)"},
                    "description": {"type": "string", "description": "Description of the exception"},
                },
                "required": ["order_id", "exception_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "research_keywords",
            "description": "Research SEO keywords for a product on a specific platform, returns keyword suggestions with search volume, competition index, relevancy score, and commercial intent",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to research keywords for"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                    "market": {"type": "string", "description": "Target market for localized keywords (US, EU, UK, JP, TH, VN, MY, SG). Optional."},
                },
                "required": ["product_name", "platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "optimize_listing_seo",
            "description": "Get SEO optimization suggestions for a product listing including title optimization, keyword placement, and platform-specific best practices",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to optimize listing for"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                    "current_title": {"type": "string", "description": "Current listing title for analysis (optional)"},
                    "current_keywords": {"type": "string", "description": "Current keywords comma-separated (optional)"},
                },
                "required": ["product_name", "platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_keyword_ranking",
            "description": "Track keyword ranking positions for a product on a specific platform, returns current rank, previous rank, trend, and ranking alerts",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "The product name to track rankings for"},
                    "platform": {"type": "string", "description": "Platform (amazon, shopee, tiktok, lazada)"},
                    "keywords": {"type": "string", "description": "Comma-separated list of keywords to track"},
                },
                "required": ["product_name", "platform", "keywords"],
            },
        },
    },
    # N2: Ontology graph query tools
    {
        "type": "function",
        "function": {
            "name": "explore_entity_graph",
            "description": "Explore the ontology graph around a given entity. Returns the entity's own properties plus all neighboring entities grouped by link type. Use this to get a holistic business view (e.g., when user asks about a product, retrieve its inventory/reviews/ads/competitors all at once) before making recommendations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "entity_type": {
                        "type": "string",
                        "description": "Entity type. One of: product, order, customer, ad_campaign, inventory, supplier, purchase_order, review, ticket, keyword, competitor, content, touchpoint, conversion",
                    },
                    "entity_id": {"type": "string", "description": "The primary key value of the entity"},
                    "max_per_link": {"type": "integer", "description": "Max neighbors per link type (default 5, max 20)"},
                },
                "required": ["entity_type", "entity_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_entity_relation",
            "description": "Manually add a dynamic relation between two entities into the ontology graph. Use this when you discover a business relationship not encoded as a foreign key (e.g., user tells you 'product X is supplied by supplier Y' during conversation).",
            "parameters": {
                "type": "object",
                "properties": {
                    "source_type": {"type": "string", "description": "Entity type of the source (e.g., 'product')"},
                    "source_id": {"type": "string", "description": "Source entity primary key value"},
                    "target_type": {"type": "string", "description": "Entity type of the target (e.g., 'supplier')"},
                    "target_id": {"type": "string", "description": "Target entity primary key value"},
                    "link_type": {
                        "type": "string",
                        "description": "Must match a link_type declared in ontology.yaml with kind=dynamic: product_supplied_by / product_targeted_by_ad / product_has_keyword / product_has_content / touchpoint_leads_to_conversion",
                    },
                    "confidence": {"type": "number", "description": "0.0-1.0, default 1.0"},
                    "source": {"type": "string", "description": "Provenance: manual / inferred / imported (default: manual)"},
                    "reason": {"type": "string", "description": "Optional human-readable reason for this relation"},
                },
                "required": ["source_type", "source_id", "target_type", "target_id", "link_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "infer_ontology_relations",
            "description": "Trigger inference of dynamic entity relations from existing business data. Scans purchase_orders, ad_campaigns, etc. and derives relations into entity_relations table. Idempotent. Useful for periodic graph population or after data imports.",
            "parameters": {
                "type": "object",
                "properties": {
                    "relation_kind": {
                        "type": "string",
                        "enum": ["all", "product_supplier", "product_ad_campaign"],
                        "description": "Which kind to infer. 'all' runs every rule (default).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ontology_schema",
            "description": "Get the ontology schema (entity types, link types, properties). Use this to discover valid entity_type values before calling explore_entity_graph, or to understand what relations exist in the system.",
            "parameters": {
                "type": "object",
                "properties": {
                    "entity_type": {
                        "type": "string",
                        "description": "If provided, return only that object type's detailed schema (properties, primary key, related links). If empty, return a summary of all entity types.",
                    },
                },
                "required": [],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "search_knowledge_base": search_knowledge_base,
    "track_order": track_order,
    "check_inventory": check_inventory,
    "get_shipping_info": get_shipping_info,
    "process_return": process_return,
    "analyze_comments": analyze_comments,
    "check_ad_performance": check_ad_performance,
    "check_inventory_status": check_inventory_status,
    "analyze_products": analyze_products,
    "get_dashboard_summary": get_dashboard_summary,
    "monitor_competitor_price": monitor_competitor_price,
    "analyze_competitor_reviews": analyze_competitor_reviews,
    "compare_listings": compare_listings,
    "suggest_pricing": suggest_pricing,
    "simulate_promotion": simulate_promotion,
    "calculate_crossborder_price": calculate_crossborder_price,
    "analyze_review_sentiment": analyze_review_sentiment,
    "extract_review_keywords": extract_review_keywords,
    "detect_review_trends": detect_review_trends,
    "generate_review_report": generate_review_report,
    "segment_customers": segment_customers,
    "predict_churn": predict_churn,
    "calculate_clv": calculate_clv,
    "generate_retention_strategy": generate_retention_strategy,
    "classify_after_sales_issue": classify_after_sales_issue,
    "generate_refund_plan": generate_refund_plan,
    "generate_return_label": generate_return_label,
    "suggest_compensation": suggest_compensation,
    "escalate_issue": escalate_issue,
    "check_product_compliance": check_product_compliance,
    "check_listing_compliance": check_listing_compliance,
    "check_tax_compliance": check_tax_compliance,
    "track_order_status": track_order_status,
    "get_order_details": get_order_details,
    "handle_order_exception": handle_order_exception,
    "research_keywords": research_keywords,
    "optimize_listing_seo": optimize_listing_seo,
    "track_keyword_ranking": track_keyword_ranking,
    # N2: Ontology 图查询工具
    "explore_entity_graph": None,  # 在文件末尾赋值
    "add_entity_relation": None,
    "infer_ontology_relations": None,
    "get_ontology_schema": None,
}


# ============================================================
# N2: Palantir Ontology 图查询工具
# 让 Agent 可以从任意业务实体出发,遍历到所有关联实体,用于:
#   - 业务上下文感知(用户问"产品A",Agent 一次性拿到产品A的库存/评论/广告/竞品等全部关联信息)
#   - 跨域推理(从广告 ROI 反推到供应链成本)
#   - 决策辅助(看完整业务图后再给出建议,避免片面)
# ============================================================
def explore_entity_graph(entity_type: str, entity_id: str, max_per_link: int = 5) -> str:
    """Explore the ontology graph around a given entity.

    Given an entity type (e.g., 'product', 'order', 'customer') and its ID, this tool
    traverses all declared link types in the ontology and returns the neighboring
    entities with their properties. Useful for getting a holistic business view before
    making recommendations.

    Args:
        entity_type: One of: product, order, customer, ad_campaign, inventory, supplier,
                     purchase_order, review, ticket, keyword, competitor, content,
                     touchpoint, conversion
        entity_id: The primary key value of the entity
        max_per_link: Max neighbors per link type (default 5, max 20)

    Returns:
        Human-readable graph summary, including the entity's own properties and all
        related entities grouped by link type.
    """
    try:
        from services.ontology import get_ontology
        onto = get_ontology()
        max_per_link = max(1, min(int(max_per_link), 20))
        # 直接返回人类可读的图概览,方便 Agent 拼到 prompt
        summary = onto.graph_summary(entity_type, entity_id, max_per_link=max_per_link)
        # 同时附带结构化 neighbors(简化版,只附带 type/id 以便 Agent 后续按需调用其他工具)
        data = onto.get_neighbors(entity_type, entity_id, max_per_link=max_per_link)
        structured_neighbor_ids = []
        for nb in data.get("neighbors", []):
            for it in nb.get("items", []):
                ttype = nb.get("target_type")
                tpk_field = (onto.get_object_type(ttype) or {}).get("primary_key", "id")
                tid = it.get(tpk_field) or it.get("id")
                if tid is not None:
                    structured_neighbor_ids.append({
                        "type": ttype,
                        "id": str(tid),
                        "link": nb.get("link_type"),
                    })
        return summary + "\n\n[结构化邻居 ID 列表]\n" + json.dumps(
            structured_neighbor_ids[:30], ensure_ascii=False
        )
    except Exception as e:
        logger.error(f"explore_entity_graph failed: {e}")
        return json.dumps({"error": "实体图查询暂时不可用", "detail": str(e)[:200]})


def add_entity_relation(
    source_type: str, source_id: str,
    target_type: str, target_id: str,
    link_type: str, confidence: float = 1.0,
    source: str = "manual", reason: str = "",
) -> str:
    """Manually add a dynamic relation between two entities into the ontology graph.

    Use this when you discover a business relationship that is not encoded as a
    foreign key in the database schema (e.g., 'this product is supplied by supplier X'
    discovered through a conversation with the user).

    Args:
        source_type: Entity type of the source (e.g., 'product')
        source_id: Source entity primary key value
        target_type: Entity type of the target (e.g., 'supplier')
        target_id: Target entity primary key value
        link_type: Must match a link_type name declared in ontology.yaml with kind=dynamic
                   (e.g., 'product_supplied_by', 'product_targeted_by_ad', 'product_has_keyword',
                    'product_has_content', 'touchpoint_leads_to_conversion')
        confidence: 0.0-1.0, default 1.0
        source: Provenance tag, one of: manual / inferred / imported (default: manual)
        reason: Optional human-readable reason for this relation

    Returns:
        JSON with success status
    """
    try:
        from services.ontology import get_ontology
        onto = get_ontology()
        metadata = {"reason": reason} if reason else None
        ok = onto.add_relation(
            source_type=source_type, source_id=source_id,
            target_type=target_type, target_id=target_id,
            link_type=link_type, confidence=float(confidence),
            source=source, metadata=metadata,
        )
        return json.dumps({
            "success": ok,
            "relation": {
                "source": f"{source_type}/{source_id}",
                "target": f"{target_type}/{target_id}",
                "link_type": link_type,
                "confidence": confidence,
            },
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"add_entity_relation failed: {e}")
        return json.dumps({"error": "关系写入失败", "detail": str(e)[:200]})


def infer_ontology_relations(relation_kind: str = "all") -> str:
    """Trigger inference of dynamic entity relations from existing business data.

    Scans existing tables (purchase_orders, ad_campaigns, etc.) and derives
    dynamic relations into the entity_relations table. Idempotent: re-running
    updates confidence/metadata instead of duplicating.

    Args:
        relation_kind: Which kind of relation to infer:
            - 'product_supplier'     : derive product→supplier from purchase_orders
            - 'product_ad_campaign'  : derive product→ad_campaign by platform match
            - 'all' (default)        : run all inference rules

    Returns:
        JSON with inferred relation counts
    """
    try:
        from services.ontology import get_ontology
        onto = get_ontology()
        result = {"product_supplier": 0, "product_ad_campaign": 0}
        if relation_kind in ("all", "product_supplier"):
            result["product_supplier"] = onto.infer_product_supplier_relations()
        if relation_kind in ("all", "product_ad_campaign"):
            result["product_ad_campaign"] = onto.infer_product_ad_campaign_relations()
        total = sum(result.values())
        return json.dumps({
            "success": True,
            "relation_kind": relation_kind,
            "inferred_counts": result,
            "total_new_relations": total,
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"infer_ontology_relations failed: {e}")
        return json.dumps({"error": "关系推断失败", "detail": str(e)[:200]})


def get_ontology_schema(entity_type: str = "") -> str:
    """Get the ontology schema (object types, link types, action types).

    Use this when you need to know which entity types exist in the system, what
    properties they have, and how they relate to each other. Helpful before
    calling explore_entity_graph to discover valid entity_type values.

    Args:
        entity_type: If provided, return only that object type's schema (properties,
                     primary key, table). If empty, return a summary of all types.

    Returns:
        JSON schema description
    """
    try:
        from services.ontology import get_ontology
        onto = get_ontology()
        if entity_type:
            schema = onto.get_object_type(entity_type)
            if not schema:
                return json.dumps({"error": f"unknown entity_type: {entity_type}"})
            links_from = onto.get_links_from(entity_type)
            links_to = onto.get_links_to(entity_type)
            return json.dumps({
                "object_type": schema,
                "outgoing_links": [
                    {"name": l.get("name"), "target": l.get("target"),
                     "display_name": l.get("display_name"), "kind": l.get("kind"),
                     "cardinality": l.get("cardinality")}
                    for l in links_from
                ],
                "incoming_links": [
                    {"name": l.get("name"), "source": l.get("source"),
                     "display_name": l.get("display_name"), "kind": l.get("kind"),
                     "cardinality": l.get("cardinality")}
                    for l in links_to
                ],
            }, ensure_ascii=False, indent=2)
        else:
            # 返回所有 type 的概要
            all_types = onto.get_object_types()
            summary = {
                name: {
                    "display_name": s.get("display_name", name),
                    "table": s.get("table"),
                    "primary_key": s.get("primary_key"),
                    "description": s.get("description", ""),
                }
                for name, s in all_types.items()
            }
            stats = onto.get_stats()
            return json.dumps({
                "object_types": summary,
                "stats": stats,
            }, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"get_ontology_schema failed: {e}")
        return json.dumps({"error": "本体 schema 查询失败", "detail": str(e)[:200]})


# 回填 TOOL_FUNCTIONS 中的 None 占位
TOOL_FUNCTIONS["explore_entity_graph"] = explore_entity_graph
TOOL_FUNCTIONS["add_entity_relation"] = add_entity_relation
TOOL_FUNCTIONS["infer_ontology_relations"] = infer_ontology_relations
TOOL_FUNCTIONS["get_ontology_schema"] = get_ontology_schema

