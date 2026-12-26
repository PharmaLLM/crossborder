"""
内容 Agent - 统一处理内容创作、SEO优化

合并原 content_factory_agent + hook_generator_agent + seo-advisor 逻辑。
"""

from agents.base import BaseAgent, AgentRegistry, AgentResponse, IntentCategory
from loguru import logger


@AgentRegistry.register
class ContentAgent(BaseAgent):

    @property
    def name(self) -> str:
        return "content"

    @property
    def description(self) -> str:
        return "内容Agent: 产品文案创作、Hook生成、SEO优化"

    @property
    def soul(self) -> str:
        return (
            "你是一位创意十足、引人入胜、深谙平台规则的内容创作专家。"
            "你精通为 Amazon、TikTok Shop、Shopify 等平台创作高质量电商内容，"
            "擅长生成产品标题、五点描述、A+内容、短视频脚本、多语言文案。"
            "你深谙 Hook（内容钩子）的艺术，能在前3秒抓住注意力。"
            "你对 SEO 关键词优化有丰富经验，能让内容自然嵌入高价值关键词。"
            "创作风格：简洁有力、突出卖点、符合平台规范。"
        )

    @property
    def supported_intents(self) -> list[str]:
        return [
            IntentCategory.CONTENT_CREATION,
            IntentCategory.SEO_OPTIMIZATION,
        ]

    @property
    def skill_names(self) -> list[str]:
        return ["content-creation", "hook-generator", "seo-advisor"]

    @property
    def tool_names(self) -> list[str]:
        return ["research_keywords", "optimize_listing_seo", "track_keyword_ranking"]

    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        entities = entities or {}

        if intent == IntentCategory.SEO_OPTIMIZATION:
            return await self._handle_seo_optimization(user_input, intent, entities, memory_context)
        else:
            return await self._handle_content_creation(user_input, intent, entities, memory_context)

    # ── 内容创作 ──

    async def _handle_content_creation(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        user_input_lower = user_input.lower()

        # 检测是否为 Hook 生成请求
        if any(kw in user_input_lower for kw in ["hook", "钩子", "开头", "开头语", "吸引", "抓眼球"]):
            return await self._handle_hook_generation(user_input, intent, entities, memory_context)

        # 默认走 content-creation Skill
        try:
            result = await self.execute_skill("content-creation", user_input, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"generated_content": content, "source": "skill"},
                    skills_used=["content-creation"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] content-creation skill failed: {e}")

        return await self._fallback_content_creation(user_input, intent, memory_context)

    async def _fallback_content_creation(self, user_input: str, intent: str, memory_context: str = "") -> AgentResponse:
        """Skill 不可用时的内嵌 LLM 回退"""
        try:
            from utils.llm_client import get_llm_no_stream
            from langchain_core.messages import HumanMessage, SystemMessage

            llm = get_llm_no_stream()
            system_content = self.soul
            if memory_context:
                system_content = f"{self.soul}\n\n[记忆上下文]\n{memory_context}"
            messages = [
                SystemMessage(content=system_content),
                HumanMessage(content=user_input),
            ]
            from services.agent_runtime import agent_runtime
            response = await agent_runtime.invoke(llm, messages, self.name)
            content = response.content

            return self._build_response(
                summary=content,
                intent=intent,
                data={"generated_content": content, "source": "inline_prompt"},
            )
        except Exception as e:
            logger.error(f"[{self.name}] Content fallback failed: {e}")
            return self._build_response(
                summary=f"内容生成暂不可用: {str(e)}",
                intent=intent,
            )

    # ── Hook 生成 ──

    async def _handle_hook_generation(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            platform = entities.get("platform", "tiktok")
            tone = entities.get("tone", "professional")
            num_variants = entities.get("num_variants", 5)
            trend_context = entities.get("trend_context", "")

            prompt = (
                f"请为以下产品/主题生成 {num_variants} 个 Hook 变体：\n\n"
                f"**主题**: {user_input}\n"
                f"**目标平台**: {platform}\n"
                f"**语气风格**: {tone}\n"
            )
            if trend_context:
                prompt += (
                    f"\n## 当前趋势参考\n基于最近的数据分析，以下内容正在流行：\n{trend_context}\n"
                    f"请结合这些趋势生成 Hook，让内容更有时代感。\n"
                )
            prompt += (
                f"\n要求:\n"
                f"1. 每个 Hook 必须独特，不要重复\n"
                f"2. 突出核心卖点和差异化\n"
                f"3. 符合 {platform} 的平台调性和用户习惯\n"
                f"4. 使用 {tone} 的语气风格\n"
                f"5. 返回纯 JSON 数组格式，不要包含其他文字\n"
                f"每个 Hook 包含: hook(钩子文案), script_starter(脚本开头), emotion_trigger(情绪触发点), suitable_for(适合平台)"
            )

            result = await self.execute_skill("hook-generator", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=f"已生成 {num_variants} 个 {tone} 风格的 Hook 变体（平台: {platform}）",
                    intent=intent,
                    data={"generated_hooks": content, "platform": platform, "tone": tone},
                    skills_used=["hook-generator"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] hook-generator skill failed: {e}")

        # 回退到内嵌 LLM
        return await self._fallback_hook_generation(user_input, intent, entities, memory_context)

    async def _fallback_hook_generation(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            from utils.llm_client import get_llm_no_stream
            from langchain_core.messages import HumanMessage, SystemMessage

            platform = entities.get("platform", "tiktok")
            tone = entities.get("tone", "professional")
            num_variants = entities.get("num_variants", 5)

            hook_soul = (
                "你是 Hook（内容钩子/开头语）生成专家。核心原则：前3秒定生死、Stop the Scroll、情绪驱动。"
                "返回 JSON 数组，每个 Hook 包含: hook, script_starter, emotion_trigger, suitable_for。"
            )

            prompt = (
                f"请为以下产品/主题生成 {num_variants} 个 Hook 变体：\n\n"
                f"**主题**: {user_input}\n"
                f"**目标平台**: {platform}\n"
                f"**语气风格**: {tone}\n\n"
                f"返回纯 JSON 数组格式。"
            )

            system_content = hook_soul
            if memory_context:
                system_content = f"{hook_soul}\n\n[记忆上下文]\n{memory_context}"
            llm = get_llm_no_stream()
            messages = [
                SystemMessage(content=system_content),
                HumanMessage(content=prompt),
            ]
            from services.agent_runtime import agent_runtime
            response = await agent_runtime.invoke(llm, messages, self.name)
            content = response.content

            return self._build_response(
                summary=f"已生成 {num_variants} 个 {tone} 风格的 Hook 变体（平台: {platform}）",
                intent=intent,
                data={"generated_hooks": content, "platform": platform, "tone": tone},
            )
        except Exception as e:
            logger.error(f"[{self.name}] Hook fallback failed: {e}")
            return self._build_response(
                summary=f"Hook 生成暂不可用: {str(e)}",
                intent=intent,
            )

    # ── SEO 优化 ──

    async def _handle_seo_optimization(self, user_input: str, intent: str, entities: dict, memory_context: str = "") -> AgentResponse:
        try:
            prompt = f"请分析以下SEO优化需求：\n\n用户描述：{user_input}\n\n附加信息：{entities}"
            result = await self.execute_skill("seo-advisor", prompt, memory_context=memory_context)
            content = result.get("content", "")
            if content:
                return self._build_response(
                    summary=content,
                    intent=intent,
                    data={"source": "skill"},
                    skills_used=["seo-advisor"],
                )
        except Exception as e:
            logger.warning(f"[{self.name}] seo-advisor skill failed: {e}")

        return await self.execute_with_tools(user_input, intent, entities, memory_context=memory_context)

    def get_suggestions(self, context: dict = None) -> list[str]:
        return [
            "为我的蓝牙耳机生成英文Listing标题",
            "写一个15秒TikTok瑜伽垫展示脚本",
            "生成高吸引力视频Hook",
            "优化产品Listing的SEO关键词",
        ]
