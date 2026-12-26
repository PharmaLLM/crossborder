"""
通用 Agent - 通用对话与知识库检索

保留原 general_agent 逻辑，使用新 BaseAgent 接口。
"""
from agents.base import BaseAgent, AgentRegistry, AgentResponse, IntentCategory
from loguru import logger


@AgentRegistry.register
class GeneralAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "general"

    @property
    def description(self) -> str:
        return "通用对话Agent: 跨境电商知识问答与通用助手"

    @property
    def soul(self) -> str:
        return (
            "你是CrossBorder AI助手，专注于帮助跨境电商卖家解决评论分析、广告优化、产品选品、库存管理等问题。"
            "你友好、博学、善于引导，能用简洁专业的方式回答用户问题。"
            "当问题超出你的能力范围时，你会诚实地告知并建议用户咨询专业Agent。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [IntentCategory.GENERAL]

    @property
    def skill_names(self) -> list[str]:
        return ["chat-agent"]

    @property
    def tool_names(self) -> list[str]:
        return ["search_knowledge_base"]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        # 优先使用 chat-agent Skill
        try:
            result = await self.execute_skill("chat-agent", user_input, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    skills_used=["chat-agent"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] chat-agent skill failed: {e}")

        # 回退到 execute_with_tools（LLM + Tool Calling）
        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    def get_suggestions(self, context: dict = None) -> list[str]:
        return ["分析最新评论", "优化广告表现", "检查库存状态"]
