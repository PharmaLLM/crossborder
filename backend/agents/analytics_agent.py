"""
分析 Agent - 统一处理数据看板、归因分析、产品分析

合并原 dashboard_agent + attribution_agent + product_analyst_agent 逻辑。
"""
from agents.base import BaseAgent, AgentRegistry, AgentResponse, IntentCategory
from loguru import logger


@AgentRegistry.register
class AnalyticsAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "analytics"

    @property
    def description(self) -> str:
        return "分析Agent: 数据看板、归因分析、产品分析"

    @property
    def soul(self) -> str:
        return (
            "你是一位客观、严谨、注重可执行性的数据分析专家。"
            "你擅长跨域数据聚合与看板解读，精通多渠道归因分析（首次触点、末次触点、线性、时间衰减、位置归因等模型），"
            "对产品选品与趋势分析有深刻洞察。"
            "你的分析始终基于数据，输出清晰、可落地的行动建议，而非模糊的描述。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [
            IntentCategory.DASHBOARD,
            IntentCategory.ATTRIBUTION,
            IntentCategory.PRODUCT_ANALYSIS,
        ]

    @property
    def skill_names(self) -> list[str]:
        return ["dashboard-interpret", "product-advisor", "comment-insight"]

    @property
    def tool_names(self) -> list[str]:
        return [
            "get_dashboard_summary", "analyze_products",
            "analyze_review_sentiment", "extract_review_keywords", "detect_review_trends",
        ]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        entities = entities or {}

        if intent == IntentCategory.DASHBOARD:
            return await self._handle_dashboard(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.ATTRIBUTION:
            return await self._handle_attribution(user_input, intent, entities)
        elif intent == IntentCategory.PRODUCT_ANALYSIS:
            return await self._handle_product_analysis(user_input, intent, entities, memory_context)
        else:
            return await self._handle_dashboard(user_input, intent, entities, memory_context)

    # ── 数据看板 ──

    async def _handle_dashboard(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            data_summary = self._collect_dashboard_data()
            summary = await self._generate_interpretation(user_input, data_summary, memory_context)

            return self._build_response(
                summary=summary,
                intent=intent,
                data={"dashboard_summary": data_summary},
                skills_used=["dashboard-interpret"],
            )
        except Exception as e:
            logger.error(f"[{self.name}] Dashboard execution failed: {e}")
            return self._build_response(
                summary=f"数据概览暂不可用: {str(e)}",
                intent=intent,
            )

    async def _generate_interpretation(self, user_input, data_summary, memory_context: str = ""):
        """委托给 dashboard-interpret Skill 生成业务洞察"""
        try:
            sections = data_summary.get("sections", {})
            data_text = "业务数据概览:\n"
            for section_name, section_data in sections.items():
                if isinstance(section_data, dict) and "status" not in section_data:
                    data_text += f"- {section_name}: {section_data}\n"
            prompt = f"请分析以下业务数据并提供洞察建议：\n\n{data_text}\n\n用户问题: {user_input}"
            result = await self.execute_skill("dashboard-interpret", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return content
        except Exception as e:
            logger.warning(f"[{self.name}] dashboard-interpret skill failed: {e}")

        return self._fallback_interpret(data_summary)

    def _fallback_interpret(self, data_summary):
        sections = data_summary.get("sections", {})
        parts = ["## 数据概览\n"]
        for name, data in sections.items():
            if isinstance(data, dict) and "status" not in data:
                parts.append(f"### {name}")
                for k, v in data.items():
                    parts.append(f"- {k}: {v}")
        return "\n".join(parts) if len(parts) > 1 else "数据已加载完毕。"

    @staticmethod
    def _collect_dashboard_data() -> dict:
        summary = {"sections": {}}

        try:
            from services.agent_service import CommentService
            comments = CommentService.get_comments(limit=10)
            negative_count = sum(1 for c in comments if c.get("sentiment") == "negative")
            summary["sections"]["comments"] = {
                "total": len(comments),
                "negative": negative_count,
                "pending_reply": sum(1 for c in comments if not c.get("reply")),
            }
        except Exception as e:
            logger.warning(f"Dashboard comments fetch failed: {e}")
            summary["sections"]["comments"] = {"status": "unavailable"}

        try:
            from services.ad_optimization import ad_optimization_db
            campaigns = ad_optimization_db.get_campaigns()
            low_roas = [c for c in campaigns if c.get("roas", 0) < 2.0]
            high_acos = [c for c in campaigns if c.get("acos", 0) > 30]
            summary["sections"]["ads"] = {
                "total_campaigns": len(campaigns),
                "low_roas_count": len(low_roas),
                "high_acos_count": len(high_acos),
            }
        except Exception as e:
            logger.warning(f"Dashboard ads fetch failed: {e}")
            summary["sections"]["ads"] = {"status": "unavailable"}

        try:
            from services.supply_chain import supply_chain_db
            inventory = supply_chain_db.get_inventory()
            low_stock = supply_chain_db.get_low_stock_alerts()
            summary["sections"]["supply_chain"] = {
                "total_products": len(inventory),
                "low_stock_count": len(low_stock),
            }
        except Exception as e:
            logger.warning(f"Dashboard supply chain fetch failed: {e}")
            summary["sections"]["supply_chain"] = {"status": "unavailable"}

        try:
            from services.product_analysis import product_analysis_db
            products = product_analysis_db.get_all_products()
            summary["sections"]["products"] = {
                "total": len(products),
            }
        except Exception as e:
            logger.warning(f"Dashboard products fetch failed: {e}")
            summary["sections"]["products"] = {"status": "unavailable"}

        try:
            from services.attribution import attribution_service
            attribution = attribution_service.get_overall_attribution("position_based")
            summary["sections"]["attribution"] = {
                "total_revenue": attribution.get("total_revenue", 0),
                "total_conversions": attribution.get("total_conversions", 0),
                "channel_count": attribution.get("channels", 0),
                "top_channel": max(attribution.get("attribution", {}).items(), key=lambda x: x[1].get("weight", 0))[0] if attribution.get("attribution") else "N/A",
            }
        except Exception as e:
            logger.warning(f"Dashboard attribution fetch failed: {e}")
            summary["sections"]["attribution"] = {"status": "unavailable"}

        return summary

    # ── 归因分析（纯 Python 逻辑，来自原 attribution_agent） ──

    async def _handle_attribution(self, user_input: str, intent: str, entities: dict) -> AgentResponse:
        from services.attribution import attribution_service

        user_input_lower = user_input.lower()

        try:
            if any(kw in user_input_lower for kw in ["归因", "attribution", "渠道贡献", "channel contribution"]):
                return self._handle_attribution_query(entities)
            elif any(kw in user_input_lower for kw in ["对比", "compare", "模型对比", "model comparison"]):
                return self._handle_model_comparison(entities)
            elif any(kw in user_input_lower for kw in ["触点", "touchpoint", "路径", "path", "journey"]):
                return self._handle_touchpoint_query(entities)
            elif any(kw in user_input_lower for kw in ["渠道表现", "channel performance", "roi", "投资回报"]):
                return self._handle_channel_performance(entities)
            else:
                return self._handle_general_attribution()
        except Exception as e:
            logger.error(f"[{self.name}] Attribution execution failed: {e}")
            return self._build_response(
                summary=f"归因分析暂不可用: {str(e)}",
                intent=intent,
            )

    def _handle_attribution_query(self, entities: dict = None) -> AgentResponse:
        from services.attribution import attribution_service, AttributionModel

        model = entities.get("model", "position_based") if entities else "position_based"
        start_date = entities.get("start_date") if entities else None
        end_date = entities.get("end_date") if entities else None

        attribution = attribution_service.get_overall_attribution(model, start_date, end_date)

        if not attribution.get("attribution"):
            return self._build_response(
                summary="暂无归因数据。请先记录用户触点和转化事件。",
                intent=IntentCategory.ATTRIBUTION,
            )

        total_revenue = attribution.get("total_revenue", 0)
        total_conversions = attribution.get("total_conversions", 0)
        channels = attribution.get("attribution", {})

        channel_summary = "\n".join([
            f"- {ch}: 权重 {data.get('weight', 0)*100:.1f}%, 转化 {data.get('conversions', 0)}, 收入 ¥{data.get('attributed_revenue', 0):.2f}"
            for ch, data in sorted(channels.items(), key=lambda x: x[1].get('weight', 0), reverse=True)
        ])

        model_names = {
            "first_touch": "首次触点", "last_touch": "末次触点",
            "linear": "线性", "time_decay": "时间衰减",
            "position_based": "位置归因", "shapley": "Shapley值", "markov": "马尔可夫链",
        }

        return self._build_response(
            summary=f"【{model_names.get(model, model)}归因分析】\n"
                    f"总收入: ¥{total_revenue:.2f}, 总转化: {total_conversions}, 渠道数: {attribution.get('channels', 0)}\n\n"
                    f"渠道贡献度：\n{channel_summary}",
            intent=IntentCategory.ATTRIBUTION,
            data={"attribution": attribution},
        )

    def _handle_model_comparison(self, entities: dict = None) -> AgentResponse:
        from services.attribution import attribution_service

        start_date = entities.get("start_date") if entities else None
        end_date = entities.get("end_date") if entities else None

        comparison = attribution_service.compare_models(start_date, end_date)

        if not comparison.get("comparison"):
            return self._build_response(
                summary="暂无归因模型对比数据。",
                intent=IntentCategory.ATTRIBUTION,
            )

        comparison_text = "【归因模型对比】\n\n"
        model_names = {
            "first_touch": "首次触点", "last_touch": "末次触点",
            "linear": "线性", "time_decay": "时间衰减",
            "position_based": "位置归因", "shapley": "Shapley值", "markov": "马尔可夫链",
        }

        for model, data in comparison.get("comparison", {}).items():
            comparison_text += f"【{model_names.get(model, model)}】\n"
            comparison_text += f"  总收入: ¥{data.get('total_revenue', 0):.2f}, 总转化: {data.get('total_conversions', 0)}\n"
            comparison_text += f"  渠道数: {data.get('channels', 0)}\n\n"

        return self._build_response(
            summary=comparison_text,
            intent=IntentCategory.ATTRIBUTION,
            data={"comparison": comparison},
        )

    def _handle_touchpoint_query(self, entities: dict = None) -> AgentResponse:
        from services.attribution import attribution_service

        start_date = entities.get("start_date") if entities else None
        end_date = entities.get("end_date") if entities else None
        limit = entities.get("limit", 50) if entities else 50

        paths = attribution_service.get_touchpoint_paths(start_date, end_date, limit)

        if not paths:
            return self._build_response(
                summary="暂无触点路径数据。请先记录用户触点。",
                intent=IntentCategory.ATTRIBUTION,
            )

        path_count = len(paths)
        avg_length = sum(p.get("path_length", 0) for p in paths) / path_count if path_count > 0 else 0
        conversion_rate = sum(1 for p in paths if p.get("has_conversion")) / path_count * 100 if path_count > 0 else 0

        return self._build_response(
            summary=f"【触点路径分析】\n"
                    f"用户路径数: {path_count}\n"
                    f"平均路径长度: {avg_length:.1f} 个触点\n"
                    f"转化率: {conversion_rate:.1f}%\n",
            intent=IntentCategory.ATTRIBUTION,
            data={"paths": paths, "stats": {"count": path_count, "avg_length": avg_length, "conversion_rate": conversion_rate}},
        )

    def _handle_channel_performance(self, entities: dict = None) -> AgentResponse:
        from services.attribution import attribution_service

        start_date = entities.get("start_date") if entities else None
        end_date = entities.get("end_date") if entities else None

        performance = attribution_service.get_channel_performance(start_date, end_date)

        if not performance:
            return self._build_response(
                summary="暂无渠道表现数据。请先记录触点和转化数据。",
                intent=IntentCategory.ATTRIBUTION,
            )

        perf_text = "【渠道表现分析】\n\n"
        for ch, data in sorted(performance.items(), key=lambda x: x[1].get("roi", 0), reverse=True):
            perf_text += f"【{ch}】\n"
            perf_text += f"  触点: {data.get('touchpoints', 0)}, 活动: {data.get('campaigns', 0)}\n"
            perf_text += f"  转化用户: {data.get('converting_users', 0)}\n"
            perf_text += f"  成本: ¥{data.get('total_cost', 0):.2f}, 收入: ¥{data.get('attributed_revenue', 0):.2f}\n"
            perf_text += f"  ROI: {data.get('roi', 0):.1f}%\n\n"

        return self._build_response(
            summary=perf_text,
            intent=IntentCategory.ATTRIBUTION,
            data={"performance": performance},
        )

    def _handle_general_attribution(self) -> AgentResponse:
        return self._build_response(
            summary="我是归因分析Agent，支持以下功能：\n\n"
                    "1. **多渠道归因分析** - 支持5种归因模型：\n"
                    "   - 首次触点归因\n"
                    "   - 末次触点归因\n"
                    "   - 线性归因\n"
                    "   - 时间衰减归因\n"
                    "   - 位置归因\n\n"
                    "2. **模型对比分析** - 对比不同归因模型的结果\n\n"
                    "3. **触点路径分析** - 分析用户转化路径\n\n"
                    "4. **渠道表现分析** - 评估各渠道ROI\n\n"
                    "请告诉我您想分析什么？",
            intent=IntentCategory.ATTRIBUTION,
        )

    # ── 产品分析 ──

    async def _handle_product_analysis(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        from services.product_analysis import product_analysis_db

        user_input_lower = user_input.lower()
        products = product_analysis_db.get_all_products()
        trends = product_analysis_db.get_trends()

        if not products:
            return self._build_response(
                summary="暂无产品数据。请先添加产品信息以进行分析。",
                intent=intent,
            )

        high_margin = [p for p in products if (p.get("profit_margin") or 0) > 30]
        low_margin = [p for p in products if p.get("gross_margin") is not None and p["gross_margin"] <= 15]
        trending_up = [t for t in trends if t.get("trend_direction") == "up"]

        if any(kw in user_input_lower for kw in ["选品", "recommend", "推荐"]):
            advisory = await self._generate_product_advisory(user_input, products, trends, memory_context)
            recommendations = sorted(products, key=lambda p: p.get("gross_margin") or 0, reverse=True)[:5]
            return self._build_response(
                summary="以下为已有商品的采购毛利分析，尚不构成新品采购推荐。请在智能选品工作区补充候选证据、费用和商家约束。\n\n"+advisory,
                intent=intent,
                data={"existing_product_comparison": recommendations, "source": "skill_advisory", "scope": "procurement_gross_margin"},
                skills_used=["product-advisor"],
            )
        else:
            summary = f"产品分析完成。共 {len(products)} 个产品，高利润率产品（>30%）{len(high_margin)} 个，低利润率产品（≤15%）{len(low_margin)} 个。趋势关键词中 {len(trending_up)} 个呈上升趋势。"
            advisory = await self._generate_product_advisory(user_input, products, trends, memory_context)
            return self._build_response(
                summary=f"{summary}\n\n{advisory}",
                intent=intent,
                data={"total_products": len(products), "high_margin": len(high_margin), "low_margin": len(low_margin), "trending_up": len(trending_up)},
                skills_used=["product-advisor"],
            )

    async def _generate_product_advisory(self, user_input, products, trends, memory_context: str = ""):
        """委托给 product-advisor Skill 生成分析建议"""
        try:
            high_margin = [p for p in products if (p.get("profit_margin") or 0) > 30]
            data_summary = (
                f"产品数据:\n"
                f"- 总产品数: {len(products)}\n"
                f"- 高利润率产品(>30%): {len(high_margin)}\n"
                f"- 趋势关键词上升: {len([t for t in trends if t.get('trend_direction') == 'up'])}\n"
            )
            for p in sorted(products, key=lambda x: (x.get("profit_margin") or 0), reverse=True)[:5]:
                data_summary += (
                    f"- {p.get('name', 'Unknown')}: 仅扣采购成本的毛利率={p.get('gross_margin')}%, "
                    f"月销量=未知，币种={p.get('currency') or '未知'}\n"
                )
            prompt = f"请分析以下产品数据并提供建议：\n\n{data_summary}\n\n用户要求: {user_input}"
            result = await self.execute_skill("product-advisor", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return content
        except Exception as e:
            logger.warning(f"[{self.name}] product-advisor skill failed: {e}")

        return "（详细产品分析建议暂不可用，请稍后重试）"

    def get_suggestions(self, context: dict = None) -> list[str]:
        return [
            "今天的整体运营状况如何？",
            "查看归因分析结果",
            "对比不同归因模型",
            "查看选品推荐",
        ]
