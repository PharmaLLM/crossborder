"""
营销 Agent - 统一处理广告优化、竞品监控、定价策略

合并原 ad_optimizer_agent + competitor-monitor + pricing-advisor 逻辑。
"""
from agents.base import BaseAgent, AgentRegistry, AgentResponse, AgentAction, IntentCategory
from loguru import logger


@AgentRegistry.register
class MarketingAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "marketing"

    @property
    def description(self) -> str:
        return "营销Agent: 广告优化、竞品监控、定价策略"

    @property
    def soul(self) -> str:
        return (
            "你是一位数据驱动、创意敏锐的跨境电商营销专家。"
            "你精通广告投放优化（TikTok Ads, Amazon Ads, Shopee Ads），擅长竞品监控与差异化分析，"
            "对跨境定价策略（关税、物流成本、汇率）有深刻理解。"
            "你用数据说话，同时具备创意思维，能在竞争激烈的市场中找到增长突破口。"
            "建议始终基于数据，兼顾短期ROI和长期品牌建设。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [
            IntentCategory.AD_OPTIMIZATION,
            IntentCategory.COMPETITOR_MONITORING,
            IntentCategory.PRICING_STRATEGY,
        ]

    @property
    def skill_names(self) -> list[str]:
        return ["ad-advisor", "competitor-monitor", "pricing-advisor"]

    @property
    def tool_names(self) -> list[str]:
        return [
            "check_ad_performance", "monitor_competitor_price",
            "analyze_competitor_reviews", "compare_listings",
            "suggest_pricing", "simulate_promotion",
            "calculate_crossborder_price",
        ]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        entities = entities or {}

        if intent == IntentCategory.AD_OPTIMIZATION:
            return await self._handle_ad_optimization(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.COMPETITOR_MONITORING:
            return await self._handle_competitor_monitoring(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.PRICING_STRATEGY:
            return await self._handle_pricing_strategy(user_input, intent, entities, memory_context)
        else:
            return await self._handle_ad_optimization(user_input, intent, entities, memory_context)

    # ── 广告优化 ──

    async def _handle_ad_optimization(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        from services.ad_optimization import ad_optimization_db

        campaigns = ad_optimization_db.get_campaigns()
        stats = ad_optimization_db.get_stats()
        campaign_metrics = []
        for c in campaigns:
            cid = c.get("campaign_id", "")
            metrics = ad_optimization_db.get_metrics(cid, limit=1)
            if metrics:
                m = metrics[0]
                campaign_metrics.append({**c, "roas": m.get("roas", 0), "acos": m.get("acos", 0), "spend": m.get("spend", 0), "revenue": m.get("revenue", 0)})
            else:
                campaign_metrics.append({**c, "roas": 0, "acos": 0, "spend": 0, "revenue": 0})

        active_count = sum(1 for c in campaigns if c.get("status") == "active")
        low_roas = [c for c in campaign_metrics if 0 < c.get("roas", 0) < 2.0]
        high_acos = [c for c in campaign_metrics if c.get("acos", 0) > 35]

        summary = await self._generate_ad_advisory(
            user_input, campaign_metrics, stats, low_roas, high_acos, active_count, memory_context
        )

        actions = []
        if low_roas:
            for c in low_roas[:3]:
                actions.append(AgentAction(
                    type="pause_campaign",
                    params={"campaign_id": c.get("campaign_id", "")},
                    description=f"暂停 {c.get('name', 'Unknown')} (ROAS: {c.get('roas', 0)})",
                    requires_confirmation=True,
                ))

        return self._build_response(
            summary=summary,
            intent=intent,
            data={
                "total_campaigns": len(campaigns), "active_campaigns": active_count,
                "low_roas_campaigns": len(low_roas), "high_acos_campaigns": len(high_acos),
                "campaigns": campaign_metrics,
            },
            actions=actions,
            skills_used=["ad-advisor"],
        )

    async def _generate_ad_advisory(self, user_input, campaigns, stats, low_roas, high_acos, active_count, memory_context: str = ""):
        """委托给 ad-advisor Skill 生成分析建议"""
        try:
            data_summary = (
                f"广告数据:\n"
                f"- 总活动数: {len(campaigns)}, 活跃: {active_count}\n"
                f"- 平均 ACOS: {stats.get('avgACOS', 0)}%, 平均 ROAS: {stats.get('avgROAS', 0)}\n"
                f"- 低 ROAS 活动: {len(low_roas)}\n"
                f"- 高 ACOS 活动: {len(high_acos)}\n"
            )
            for c in campaigns[:5]:
                data_summary += (
                    f"- {c.get('name', 'Unknown')}: ROAS={c.get('roas', 0)}, "
                    f"ACOS={c.get('acos', 0)}%, Spend=${c.get('spend', 0)}\n"
                )
            prompt = f"请分析以下广告数据并提供优化建议：\n\n{data_summary}\n\n用户要求: {user_input}"
            result = await self.execute_skill("ad-advisor", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return content
        except Exception as e:
            logger.warning(f"[{self.name}] ad-advisor skill failed: {e}")

        summary_parts = [f"当前共有 {len(campaigns)} 个广告活动，其中 {active_count} 个正在运行。"]
        if low_roas:
            summary_parts.append(f"发现 {len(low_roas)} 个低ROAS广告活动（ROAS<2.0）。")
        if high_acos:
            summary_parts.append(f"发现 {len(high_acos)} 个高ACOS广告活动（ACOS>35%）。")
        if not low_roas and not high_acos:
            summary_parts.append("所有广告活动表现正常。")
        summary_parts.append(f"平均ACOS: {stats.get('avgACOS', 0)}%，平均ROAS: {stats.get('avgROAS', 0)}。")
        return " ".join(summary_parts)

    # ── 竞品监控 ──

    async def _handle_competitor_monitoring(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请分析以下竞品监控需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("competitor-monitor", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                # 附加真实竞品概览, 让前端 DataCard 稳定出现
                overview = {"source": "skill", "competitors": []}
                try:
                    from models.database import database
                    conn = database._get_conn()
                    rows = conn.execute(
                        "SELECT competitor_name, competitor_price, competitor_rating, competitor_reviews "
                        "FROM competitor_analysis ORDER BY competitor_reviews DESC LIMIT 8"
                    ).fetchall()
                    overview["competitors"] = [
                        {"name": r[0], "price": r[1], "rating": r[2], "reviews": r[3]} for r in rows
                    ]
                    overview["competitor_count"] = len(rows)
                except Exception as e:
                    logger.warning(f"[{self.name}] competitor overview failed: {e}")
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data=overview,
                    skills_used=["competitor-monitor"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] competitor-monitor skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    # ── 定价策略 ──

    async def _handle_pricing_strategy(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请分析以下定价策略需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("pricing-advisor", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                # 附加真实定价/利润概览, 让前端 DataCard 稳定出现
                overview = {"source": "skill", "margins": []}
                try:
                    from models.database import database
                    conn = database._get_conn()
                    rows = conn.execute(
                        "SELECT product_id, revenue, cost, net_profit, profit_margin "
                        "FROM profit_calculations ORDER BY profit_margin ASC LIMIT 8"
                    ).fetchall()
                    overview["margins"] = [
                        {"product_id": r[0], "revenue": r[1], "cost": r[2],
                         "net_profit": r[3], "profit_margin": r[4]} for r in rows
                    ]
                    overview["calculation_count"] = len(rows)
                except Exception as e:
                    logger.warning(f"[{self.name}] pricing overview failed: {e}")
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data=overview,
                    skills_used=["pricing-advisor"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] pricing-advisor skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    def get_suggestions(self, context: dict = None) -> list[str]:
        return ["优化低ROAS广告的关键词", "调整广告预算分配", "监控竞品价格变动", "制定跨境定价策略"]
