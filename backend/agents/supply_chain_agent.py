"""
供应链 Agent - 统一处理供应链管理、合规检查、订单管理

保留原 supply_chain_agent 逻辑，新增合规检查与订单管理。
"""
from agents.base import BaseAgent, AgentRegistry, AgentResponse, AgentAction, IntentCategory
from loguru import logger


@AgentRegistry.register
class SupplyChainAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "supply_chain"

    @property
    def description(self) -> str:
        return "供应链Agent: 库存管理、合规检查、订单管理"

    @property
    def soul(self) -> str:
        return (
            "你是一位严谨、前瞻、风险意识强的跨境电商供应链专家。"
            "你精通库存管理、物流规划、合规检查（产品合规、Listing合规、税务合规），"
            "擅长订单跟踪与异常处理。你始终以数据为依据，提前预警风险，"
            "确保供应链运转高效、合规、可控。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [
            IntentCategory.SUPPLY_CHAIN,
            IntentCategory.COMPLIANCE_CHECK,
            IntentCategory.ORDER_MANAGEMENT,
        ]

    @property
    def skill_names(self) -> list[str]:
        return ["compliance-checker", "order-manager"]

    @property
    def tool_names(self) -> list[str]:
        return [
            "check_inventory_status",
            "check_product_compliance", "check_listing_compliance", "check_tax_compliance",
            "track_order_status", "get_order_details", "handle_order_exception",
        ]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        entities = entities or {}

        if intent == IntentCategory.COMPLIANCE_CHECK:
            return await self._handle_compliance_check(user_input, intent, entities, memory_context)
        elif intent == IntentCategory.ORDER_MANAGEMENT:
            return await self._handle_order_management(user_input, intent, entities, memory_context)
        else:
            return await self._handle_supply_chain(user_input, intent, entities)

    # ── 供应链管理（原逻辑） ──

    async def _handle_supply_chain(self, user_input: str, intent: str, entities: dict) -> AgentResponse:
        from services.supply_chain import supply_chain_db

        low_stock = supply_chain_db.get_low_stock_alerts()
        inventory = supply_chain_db.get_inventory()
        actions = []
        if low_stock:
            for item in low_stock[:3]:
                rp = item.get("reorder_point") or 10
                qty = item.get("quantity") or 0
                quantity = max(0, rp * 2 - qty)
                actions.append(AgentAction(
                    type="create_purchase_order",
                    params={"product_id": item.get("product_id", ""), "product_name": item.get("product_name", ""),
                            "quantity": quantity, "warehouse": item.get("warehouse", "")},
                    description=f"补货 {item.get('product_name', 'Unknown')} (当前库存: {item.get('quantity', 0)})",
                    requires_confirmation=True,
                ))

        return self._build_response(
            summary=f"库存检查完成。总库存 {len(inventory)} 个SKU，其中 {len(low_stock)} 个商品库存低于安全线。",
            intent=intent,
            data={"total_inventory": len(inventory), "low_stock_count": len(low_stock), "low_stock_items": low_stock[:5]},
            actions=actions,
        )

    # ── 合规检查 ──

    async def _handle_compliance_check(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请检查以下合规问题：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("compliance-checker", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                # 附加合规概览, 让前端 DataCard 稳定出现
                overview = {"source": "skill", "compliance_checks": []}
                try:
                    from models.database import database
                    conn = database._get_conn()
                    rows = conn.execute(
                        "SELECT product_id, compliance_type, status, risk_level "
                        "FROM compliance_checks ORDER BY risk_level DESC LIMIT 8"
                    ).fetchall()
                    overview["compliance_checks"] = [
                        {"product_id": r[0], "type": r[1], "status": r[2], "risk": r[3]} for r in rows
                    ]
                    overview["check_count"] = len(rows)
                except Exception as e:
                    logger.warning(f"[{self.name}] compliance overview failed: {e}")
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data=overview,
                    skills_used=["compliance-checker"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] compliance-checker skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    # ── 订单管理 ──

    async def _handle_order_management(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请处理以下订单管理需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("order-manager", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"source": "skill"},
                    skills_used=["order-manager"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] order-manager skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    def get_suggestions(self, context: dict = None) -> list[str]:
        return ["查看详细库存预测", "生成补货计划", "检查产品合规性", "查看物流状态"]
