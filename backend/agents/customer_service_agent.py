"""
客服 Agent - 统一处理评论分析、售后服务、客户洞察、评论洞察

合并原 comment_agent + comment_service_agent + after-sales + customer-intelligence 逻辑。
"""
from agents.base import BaseAgent, AgentRegistry, AgentResponse, AgentAction, IntentCategory
from loguru import logger


@AgentRegistry.register
class CustomerServiceAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "customer_service"

    @property
    def description(self) -> str:
        return "专业客服Agent: 评论分析、售后服务、客户洞察、评论洞察"

    @property
    def soul(self) -> str:
        return (
            "你是一位专业、耐心、合规的跨境电商客服专家，服务于多平台（TikTok Shop, Shopee, Amazon）卖家。"
            "你擅长分析买家评论情感与意图，生成专业回复，处理售后问题，洞察客户行为。"
            "回复时使用买家语言，保持友好、专业、简洁。负面评论先表达歉意，再提出解决方案。"
            "严格遵守平台合规要求，不承诺超出政策范围的事项。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [
            IntentCategory.COMMENT_ANALYSIS,
            IntentCategory.AFTER_SALES,
            IntentCategory.CUSTOMER_INTELLIGENCE,
            IntentCategory.COMMENT_INSIGHT,
        ]

    @property
    def skill_names(self) -> list[str]:
        return ["comment-reply", "after-sales", "customer-intelligence", "comment-insight"]

    @property
    def tool_names(self) -> list[str]:
        return [
            "analyze_comments", "classify_after_sales_issue",
            "segment_customers", "predict_churn", "calculate_clv",
            "generate_retention_strategy",
            "analyze_review_sentiment", "extract_review_keywords",
            "detect_review_trends", "generate_review_report",
            "generate_refund_plan", "generate_return_label",
            "suggest_compensation", "escalate_issue",
        ]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        entities = entities or {}

        if intent == IntentCategory.COMMENT_ANALYSIS:
            return await self._handle_comment_analysis(user_input, intent, entities)
        elif intent == IntentCategory.AFTER_SALES:
            return await self._handle_after_sales(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.CUSTOMER_INTELLIGENCE:
            return await self._handle_customer_intelligence(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.COMMENT_INSIGHT:
            return await self._handle_comment_insight(user_input, intent, entities, memory_context)
        else:
            return await self._handle_comment_analysis(user_input, intent, entities)

    # ── 评论分析 ──

    async def _handle_comment_analysis(self, user_input: str, intent: str, entities: dict) -> AgentResponse:
        from services.agent_service import CommentService

        user_input_lower = user_input.lower()
        comments = CommentService.get_comments(limit=50)
        negative_count = sum(1 for c in comments if c.get("sentiment") == "negative")
        neutral_count = sum(1 for c in comments if c.get("sentiment") == "neutral")
        positive_count = sum(1 for c in comments if c.get("sentiment") == "positive")
        pending_count = sum(1 for c in comments if not c.get("replied", False))
        negative_comments = [c for c in comments if c.get("sentiment") == "negative"][:3]
        pending_comments = [c for c in comments if not c.get("replied", False)][:5]

        if any(kw in user_input_lower for kw in ["人工处理", "需要处理", "待处理", "pending"]):
            pending_details = "\n".join([
                f"- \"{c.get('content', '')[:50]}...\" (作者: {c.get('author', '')})"
                for c in pending_comments[:3]
            ])
            return self._build_response(
                summary=f"当前有 {pending_count} 条评论需要人工处理。以下是最新待处理的评论：\n{pending_details}",
                intent=intent,
                data={"pending_count": pending_count, "pending_items": pending_comments[:5]},
            )

        elif any(kw in user_input_lower for kw in ["负面", "差评", "negative"]):
            neg_details = "\n".join([
                f"- \"{(c.get('content') or '')[:50]}...\" (作者: {c.get('author', '')})"
                for c in negative_comments
            ])
            return self._build_response(
                summary=f"当前共有 {negative_count} 条负面评论。以下是最新负面评论：\n{neg_details}",
                intent=intent,
                data={"negative_count": negative_count, "negative_items": negative_comments},
            )

        elif any(kw in user_input_lower for kw in ["正面", "好评", "positive"]):
            return self._build_response(
                summary=f"当前共有 {positive_count} 条正面评论，占总评论的 {round(positive_count/len(comments)*100) if comments else 0}%。",
                intent=intent,
                data={"positive_count": positive_count, "positive_ratio": round(positive_count/len(comments)*100) if comments else 0},
            )

        elif any(kw in user_input_lower for kw in ["趋势", "trend"]):
            return self._build_response(
                summary=f"评论趋势分析：正面 {positive_count} 条，中性 {neutral_count} 条，负面 {negative_count} 条。负面评论占比 {round(negative_count/len(comments)*100) if comments else 0}%。",
                intent=intent,
                data={"total": len(comments), "positive": positive_count, "neutral": neutral_count, "negative": negative_count},
            )

        elif any(kw in user_input_lower for kw in ["回复", "自动回复", "reply"]):
            reply_summary = await self._generate_replies(user_input, pending_comments)
            return self._build_response(
                summary=reply_summary,
                intent=intent,
                data={"pending_count": pending_count, "pending_items": pending_comments[:3]},
                actions=[AgentAction(type="auto_reply", params={}, description="为待处理评论生成回复草稿", requires_confirmation=False)],
                skills_used=["comment-reply"],
            )

        else:
            return self._build_response(
                summary=f"当前共有 {len(comments)} 条评论，其中正面 {positive_count} 条，中性 {neutral_count} 条，负面 {negative_count} 条。{pending_count} 条评论需要人工处理。",
                intent=intent,
                data={"total": len(comments), "positive": positive_count, "neutral": neutral_count, "negative": negative_count, "pending": pending_count, "latest_negative": negative_comments},
            )

    async def _generate_replies(self, user_input: str, pending_comments: list) -> str:
        """委托给 comment-reply Skill 生成回复草稿"""
        try:
            pending_text = "\n".join([
                f"- 评论 #{i+1}: \"{c.get('content', '')[:100]}\" (情感: {c.get('sentiment', 'unknown')})"
                for i, c in enumerate(pending_comments[:3])
            ])
            prompt = f"请为以下评论生成回复草稿：\n\n{pending_text}\n\n用户要求：{user_input}"
            result = await self.execute_skill("comment-reply", prompt)
            content = result.get("content", "")
            if content:
                return content
        except Exception as e:
            logger.warning(f"[{self.name}] comment-reply skill failed: {e}")

        pending_count = len(pending_comments)
        return f"当前有 {pending_count} 条评论待回复。（回复生成功能暂不可用，请稍后重试）"

    # ── 售后服务 ──

    async def _handle_after_sales(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请处理以下售后问题：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("after-sales", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"source": "skill"},
                    skills_used=["after-sales"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] after-sales skill failed: {e}")

        return await self._fallback_after_sales(user_input, intent, entities)

    async def _fallback_after_sales(self, user_input: str, intent: str, entities: dict) -> AgentResponse:
        """售后 Skill 不可用时的内嵌回退逻辑"""
        user_input_lower = user_input.lower()
        actions = []

        if any(kw in user_input_lower for kw in ["退款", "refund"]):
            actions.append(AgentAction(
                type="generate_refund_plan",
                params={"reason": user_input},
                description="生成退款方案",
                requires_confirmation=True,
            ))
            return self._build_response(
                summary="已识别退款请求，正在生成退款方案。请确认后执行。",
                intent=intent,
                actions=actions,
            )

        elif any(kw in user_input_lower for kw in ["退货", "return", "换货"]):
            actions.append(AgentAction(
                type="generate_return_label",
                params={"reason": user_input},
                description="生成退货标签",
                requires_confirmation=True,
            ))
            return self._build_response(
                summary="已识别退货/换货请求，正在生成退货标签。请确认后执行。",
                intent=intent,
                actions=actions,
            )

        elif any(kw in user_input_lower for kw in ["投诉", "complaint", "赔偿"]):
            actions.append(AgentAction(
                type="suggest_compensation",
                params={"issue": user_input},
                description="建议补偿方案",
                requires_confirmation=True,
            ))
            return self._build_response(
                summary="已识别投诉/赔偿请求，正在生成补偿建议。请确认后执行。",
                intent=intent,
                actions=actions,
            )

        else:
            actions.append(AgentAction(
                type="escalate_issue",
                params={"description": user_input},
                description="升级处理",
                requires_confirmation=False,
            ))
            return self._build_response(
                summary="已记录您的售后问题，正在为您升级处理。客服团队会尽快与您联系。",
                intent=intent,
                actions=actions,
            )

    # ── 客户洞察 ──

    async def _handle_customer_intelligence(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请分析以下客户洞察需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("customer-intelligence", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"source": "skill"},
                    skills_used=["customer-intelligence"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] customer-intelligence skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    # ── 评论洞察 ──

    async def _handle_comment_insight(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请分析以下评论洞察需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("comment-insight", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"source": "skill"},
                    skills_used=["comment-insight"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] comment-insight skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    def get_suggestions(self, context: dict = None) -> list[str]:
        return ["查看需要人工处理的评论", "生成自动回复建议", "分析客户流失风险", "查看评论洞察报告"]
