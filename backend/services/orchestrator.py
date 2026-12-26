"""
统一路由器 - 纯 Agent 路由

Orchestrator 只负责"找到对的角色"，Agent 内部决定"用什么能力"。
- 单一意图 → 对应 Agent
- 复合意图 → SupervisorAgent 分解委派
- 低置信度 → GeneralAgent
"""
import asyncio
import json
import threading
from pathlib import Path
from loguru import logger
from langchain_core.messages import HumanMessage, SystemMessage
from services.tools import AVAILABLE_TOOLS, TOOL_FUNCTIONS
from services.observability import trace_collector
from agents.base import AgentResponse, IntentCategory, BaseAgent, AgentRegistry
from skills.skill_loader import SkillLoader
from services.memory import memory_manager
from models.database import vector_store
from services.intent_classifier import CalibratedIntentClassifier
from services.coreference_resolver import CoreferenceResolver
from utils.structured_output import safe_parse_intent
from config.constants import INTENT_CONFIDENCE_THRESHOLD
from services.agent_runtime import RuntimeStopped, current_session


_AGENTS_REGISTERED = False
_AGENTS_REGISTER_LOCK = threading.Lock()


def _ensure_agents_registered():
    """自动扫描并注册 Agent 模块"""
    global _AGENTS_REGISTERED
    if _AGENTS_REGISTERED:
        return
    with _AGENTS_REGISTER_LOCK:
        if _AGENTS_REGISTERED:
            return
        if AgentRegistry.get_all():
            _AGENTS_REGISTERED = True
            return
        import agents.customer_service_agent
        import agents.marketing_agent
        import agents.content_agent
        import agents.supply_chain_agent
        import agents.analytics_agent
        import agents.general_agent
        _AGENTS_REGISTERED = True


class UnifiedAgentRouter:
    """纯 Agent 路由器 - 不直接调用 Skill"""

    def __init__(self):
        self._classifier = CalibratedIntentClassifier()
        self._coref_resolver = CoreferenceResolver()
        self._last_memory_boosted = False  # 上次路由是否注入了检索增强记忆
        _ensure_agents_registered()

        # 共享的 SkillLoader 实例
        skills_dir = Path(__file__).parent.parent / "skills"
        self._skill_loader = SkillLoader(skills_dir)

        # v2.1.0: 从 Skill Market DB 加载 market/cloned Skill 合并到内存
        try:
            from services.skill_market import skill_market_service
            market_count = skill_market_service.sync_to_loader(self._skill_loader)
            if market_count > 0:
                logger.info(f"[Orchestrator] Loaded {market_count} market skills from DB")
        except Exception as e:
            logger.warning(f"[Orchestrator] Skill Market sync failed (non-blocking): {e}")

        # P1: 通过 AgentRegistry.get_instance 获取共享单例,避免双重实例化。
        # 注入依赖只在首次实例化时生效,后续 get_instance 直接返回缓存实例。
        self._agent_instances: dict[str, BaseAgent] = {}
        for agent_cls in AgentRegistry.get_all():
            agent = AgentRegistry.get_instance(agent_cls.__name__)
            agent.inject_dependencies(self._skill_loader, TOOL_FUNCTIONS, AVAILABLE_TOOLS)
            self._agent_instances[agent.name] = agent

        # SupervisorAgent（延迟初始化）
        self._supervisor = None

        logger.info(
            f"UnifiedAgentRouter initialized with {len(self._agent_instances)} agents and "
            f"{len(self._skill_loader.skills)} skills: "
            f"agents={list(self._agent_instances.keys())} "
            f"skills={self._skill_loader.list_skills()}"
        )

    def _get_supervisor(self):
        """延迟初始化 SupervisorAgent"""
        if self._supervisor is None:
            from services.multi_agent.collaboration import SupervisorAgent
            self._supervisor = SupervisorAgent()
        return self._supervisor

    async def route(self, user_input: str, intent_result: dict = None, session_id: str = "default", user_id: str = "default_user") -> AgentResponse:
        trace = trace_collector.start_trace("orchestrator", "routing", user_input)
        try:
            # Q3 修复:入口护栏 — 拦截 PII/敏感词/越狱输入
            input_check = self._check_input_guardrail(user_input)
            if not input_check.passed:
                logger.warning(f"[Guardrails] Input blocked: {input_check.reason}")
                trace_collector.end_trace(trace, error=f"input_guardrail:{input_check.reason}")
                return AgentResponse(
                    agent="guardrails", intent=IntentCategory.GENERAL,
                    summary=f"您的消息无法处理:{input_check.reason}。请重新描述您的需求,避免包含敏感信息(如密码、银行卡、身份证号等)。",
                    suggestions=["重新描述您的问题", "联系人工客服"],
                )

            vector_store.save_chat_message(session_id, "user", user_input)
            result = await self._unified_route(user_input, session_id=session_id, user_id=user_id)

            # Q3 修复:出口护栏 — 检查 Agent 输出是否包含违规内容
            output_check = self._check_output_guardrail(result.summary)
            if not output_check.passed:
                logger.warning(f"[Guardrails] Output blocked for agent={result.agent}: {output_check.reason}")
                # 用安全提示替换原始 summary,保留其他字段
                result = AgentResponse(
                    agent=result.agent, intent=result.intent,
                    summary="该回复内容经安全审核未通过,已拦截。如需进一步帮助,请联系人工客服。",
                    data={}, actions=[],
                    skills_used=result.skills_used, suggestions=result.suggestions,
                )

            vector_store.save_chat_message(session_id, "assistant", result.summary)
            memory_manager.record_session_episode(user_id, session_id, user_input, result.summary, result.intent)
            trace_collector.end_trace(trace, response=result.summary)
            return result
        except RuntimeStopped:
            raise
        except asyncio.TimeoutError as e:
            if current_session.get():
                raise
            # Q2: 路由整体超时(含子任务超时上浮)
            trace_collector.end_trace(trace, error=str(e))
            logger.error(f"Unified routing timed out: {e}")
            return AgentResponse(
                agent="orchestrator", intent=IntentCategory.GENERAL,
                summary="请求处理超时,请稍后重试或简化您的问题。",
                suggestions=["请稍后重试", "简化您的问题"],
            )
        except (KeyError, AttributeError, TypeError) as e:
            if current_session.get():
                raise
            # Q2: 路由过程中的数据结构异常
            trace_collector.end_trace(trace, error=str(e))
            logger.error(f"Unified routing data error: {e}")
            return AgentResponse(
                agent="orchestrator", intent=IntentCategory.GENERAL,
                summary=f"处理请求时遇到数据错误: {str(e)}",
                suggestions=["请稍后重试", "检查后端服务是否正常运行"],
            )
        except Exception as e:
            if current_session.get():
                raise
            # Q2: 其他未预期异常兜底
            trace_collector.end_trace(trace, error=str(e))
            logger.error(f"Unified routing failed: {e}")
            return AgentResponse(
                agent="orchestrator", intent=IntentCategory.GENERAL,
                summary=f"处理请求时遇到错误: {str(e)}",
                suggestions=["请稍后重试", "检查后端服务是否正常运行"],
            )

    def _check_input_guardrail(self, text: str):
        """入口护栏:检查用户输入是否包含 PII/敏感词/越狱模式。

        失败时返回 GuardrailsResult(passed=False),降级策略:guardrails 自身异常时放行(避免误杀业务流量)。
        """
        try:
            from services.guardrails import guardrails
            return guardrails.check_user_message(text)
        except ImportError as e:
            # Q2: guardrails 模块不可用(降级放行,避免误杀业务流量)
            logger.warning(f"[Guardrails] Module not available, degrading (allow): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)
        except (ValueError, TypeError) as e:
            # Q2: guardrails 输入类型/值异常
            logger.warning(f"[Guardrails] Input check degraded (allow, value error): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)
        except Exception as e:
            # Q2: 其他未预期异常兜底(降级放行)
            logger.warning(f"[Guardrails] Input check degraded (allow): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)

    def _check_output_guardrail(self, text: str):
        """出口护栏:检查 Agent 输出是否包含违规内容(敏感词/敏感模式)。

        失败时返回 GuardrailsResult(passed=False),降级策略:guardrails 自身异常时放行。
        """
        try:
            from services.guardrails import guardrails
            return guardrails.check_reply(text)
        except ImportError as e:
            # Q2: guardrails 模块不可用(降级放行)
            logger.warning(f"[Guardrails] Module not available, degrading (allow): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)
        except (ValueError, TypeError) as e:
            # Q2: guardrails 输出类型/值异常
            logger.warning(f"[Guardrails] Output check degraded (allow, value error): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)
        except Exception as e:
            # Q2: 其他未预期异常兜底(降级放行)
            logger.warning(f"[Guardrails] Output check degraded (allow): {e}")
            from services.guardrails import GuardrailsResult
            return GuardrailsResult(True, modified_text=text)

    async def _unified_route(self, user_input: str, session_id: str = "default", user_id: str = "default_user") -> AgentResponse:
        # 1. 指代消解
        resolved_input, was_resolved = await asyncio.wait_for(
            asyncio.to_thread(self._resolve_coreference, user_input, session_id), 90)
        if was_resolved:
            logger.info(f"Coreference resolved: '{user_input}' → '{resolved_input}'")

        # 2. 意图分类
        context_summary = self._get_context_summary(session_id)
        intent_result = await asyncio.wait_for(
            asyncio.to_thread(self._classifier.classify, resolved_input, context_summary), 90)
        intent_result = safe_parse_intent(json.dumps(intent_result)) if isinstance(intent_result, dict) else intent_result
        if not isinstance(intent_result, dict):
            intent_result = {"intent": IntentCategory.GENERAL, "confidence": 0.5, "entities": {}}

        intent = intent_result.get("intent", IntentCategory.GENERAL)
        confidence = intent_result.get("confidence", 0.5)
        entities = intent_result.get("entities", {})

        session = current_session.get()
        if session and session.emit:
            await session.emit("intent", {"intent": intent, "confidence": confidence})
        # Domain Skills in durable runs share one execution loop and permission gateway.
        skill = self._skill_loader.find_by_intent(intent) if session else None
        if skill and not self._is_composite_intent(resolved_input, intent, confidence):
            from services.agent_runtime import execute_skill
            memory = await self._build_memory_enhanced_prompt(user_input, session_id, user_id, intent, skill.metadata.name)
            if session.emit:
                await session.emit("routing", {"target": f"skill:{skill.metadata.name}", "intent": intent})
            result = await execute_skill(skill, resolved_input, AVAILABLE_TOOLS, TOOL_FUNCTIONS, memory, session.emit)
            return AgentResponse(agent=f"skill:{skill.metadata.name}", intent=intent, summary=result.content,
                                 actions=result.actions, data={"tools_used": result.tools},
                                 skills_used=[skill.metadata.name])


        # 3. 路由
        # 检测复合意图
        is_composite = self._is_composite_intent(resolved_input, intent, confidence)
        if is_composite:
            return await self._route_to_supervisor(resolved_input, session_id, user_id)

        # 单一意图 → Agent
        agent = self._find_agent(intent)
        if agent and confidence >= INTENT_CONFIDENCE_THRESHOLD:
            # 修复: _build_memory_enhanced_prompt 现已是 async,直接 await
            memory_context = await self._build_memory_enhanced_prompt(
                resolved_input, session_id, user_id, intent, agent.name,
            )
            if memory_context:
                logger.debug(f"[Orchestrator] Injected memory context to {agent.name} ({len(memory_context)} chars)")
            try:
                return await agent.execute(resolved_input, intent, entities, memory_context=memory_context)
            except asyncio.TimeoutError as e:
                # Q2: Agent 执行超时
                logger.error(f"Agent {agent.name} timed out: {e}")
            except (KeyError, AttributeError, TypeError) as e:
                # Q2: Agent 返回值结构异常
                logger.error(f"Agent {agent.name} data error: {e}")
            except Exception as e:
                # Q2: 其他未预期异常兜底
                logger.error(f"Agent {agent.name} execution failed: {e}")

        # 低置信度 → 按意图"就近回退"到专门 fallback agent(避免跨 agent 共享上下文混淆),
        # 否则回退到 GeneralAgent 的 Tool Calling。
        from config.constants import INTENT_FALLBACK_AGENTS
        fallback_name = INTENT_FALLBACK_AGENTS.get(intent)
        fallback_agent = self._agent_instances.get(fallback_name) if fallback_name else None
        if fallback_agent:
            memory_context = await self._build_memory_enhanced_prompt(
                resolved_input, session_id, user_id, intent, fallback_agent.name,
            )
            return await fallback_agent.execute_with_tools(resolved_input, intent, entities, memory_context=memory_context)

        general = self._agent_instances.get("general")
        if general:
            memory_context = await self._build_memory_enhanced_prompt(
                resolved_input, session_id, user_id, intent, general.name,
            )
            return await general.execute_with_tools(resolved_input, intent, entities, memory_context=memory_context)

        return AgentResponse(
            agent="orchestrator", intent=intent,
            summary="无法处理您的请求，请稍后重试。",
            suggestions=["重新描述您的问题"],
        )

    def _is_composite_intent(self, user_input: str, intent: str, confidence: float) -> bool:
        """检测是否为复合意图"""
        # Scope words such as "所有订单" are not independent goals.
        domains = [
            ("广告", "投放", "roas", "acos"),
            ("库存", "补货", "供应链"),
            ("评论", "差评", "客服"),
            ("文案", "脚本", "listing"),
        ]
        text = user_input.lower()
        independent = sum(any(word in text for word in domain) for domain in domains)
        return independent >= 2 and any(word in text for word in ("同时", "并且", "以及", "分别", "一起", "综合"))

    async def _route_to_supervisor(self, user_input: str, session_id: str, user_id: str) -> AgentResponse:
        """路由到 SupervisorAgent 进行多 Agent 协作"""
        supervisor = self._get_supervisor()
        try:
            result = await supervisor.handle_request(
                user_input, self._agent_instances
            )
            return AgentResponse(
                agent="supervisor",
                intent="composite",
                summary=result.summary,
                data={
                    "subtask_results": result.subtask_results,
                    "blackboard_snapshot": result.blackboard_snapshot,
                    "duration_ms": result.duration_ms,
                },
                suggestions=self._build_supervisor_suggestions(result),
                collaboration_trace=[
                    {"agent": st.get("agent", ""), "description": st.get("description", ""), "status": st.get("status", "")}
                    for st in result.subtask_results
                ],
            )
        except asyncio.TimeoutError as e:
            # Q2: SupervisorAgent 协作超时
            logger.error(f"SupervisorAgent timed out: {e}")
            general = self._agent_instances.get("general")
            if general:
                return await general.execute_with_tools(user_input, "general")
            return AgentResponse(
                agent="orchestrator", intent=IntentCategory.GENERAL,
                summary="多 Agent 协作超时,请稍后重试。",
                suggestions=["请尝试拆分您的问题分别提问"],
            )
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.error(f"SupervisorAgent failed: {e}")
            general = self._agent_instances.get("general")
            if general:
                return await general.execute_with_tools(user_input, "general")
            return AgentResponse(
                agent="orchestrator", intent=IntentCategory.GENERAL,
                summary=f"多 Agent 协作失败: {str(e)}",
                suggestions=["请尝试拆分您的问题分别提问"],
            )

    @staticmethod
    def _build_supervisor_suggestions(result) -> list[str]:
        suggestions = []
        for st in result.subtask_results:
            agent = st.get("agent", "")
            if agent == "customer_service":
                suggestions.append("查看评论处理详情")
            elif agent == "marketing":
                suggestions.append("查看广告优化建议")
            elif agent == "analytics":
                suggestions.append("查看数据分析报告")
            elif agent == "supply_chain":
                suggestions.append("查看库存补货建议")
        return suggestions[:5] if suggestions else ["查看各模块详情"]

    def _resolve_coreference(self, user_input: str, session_id: str) -> tuple[str, bool]:
        try:
            context_messages = vector_store.get_chat_history(session_id, limit=6)
            messages = [{"role": h["role"], "content": h["content"]} for h in context_messages]
            return self._coref_resolver.resolve(user_input, messages)
        except (KeyError, AttributeError, TypeError) as e:
            # Q2: 历史消息结构异常(role/content 缺失或类型不对)
            logger.warning(f"Coreference resolution data error: {e}")
            return user_input, False
        except Exception as e:
            # Q2: 其他未预期异常兜底(LLM 调用失败等)
            logger.warning(f"Coreference resolution failed: {e}")
            return user_input, False

    @staticmethod
    def _get_context_summary(session_id: str) -> str:
        try:
            history = vector_store.get_chat_history(session_id, limit=6)
            if not history:
                return ""
            parts = [f"{h['role']}: {h['content'][:100]}" for h in history[-3:]]
            return " | ".join(parts)
        except (KeyError, TypeError, IndexError) as e:
            # Q2: history 项缺少 role/content 字段或类型异常
            logger.debug(f"Context summary skipped (data error): {e}")
            return ""
        except Exception:
            # Q2: 其他未预期异常兜底
            return ""

    def _find_agent(self, intent: str) -> BaseAgent:
        """根据意图查找 Agent"""
        for agent in self._agent_instances.values():
            if agent.can_handle(intent):
                return agent
        return self._agent_instances.get("general")

    async def _build_memory_enhanced_prompt(
        self, user_input: str, session_id: str, user_id: str, intent: str, agent_name: str
    ) -> str:
        """构建记忆增强的 System Prompt 片段"""
        try:
            ctx = await memory_manager.get_full_context(session_id, user_id, user_input, intent, agent_name)
        except (KeyError, AttributeError, TypeError) as e:
            # Q2: 记忆上下文结构异常
            logger.warning(f"Memory context retrieval data error: {e}")
            return ""
        except Exception as e:
            # Q2: 其他未预期异常兜底(数据库错误等)
            logger.warning(f"Memory context retrieval failed: {e}")
            return ""

        parts: list[str] = []

        # 用户画像
        profile = ctx.get("user_profile", {})
        if profile:
            preferred = profile.get("preferred_platforms", [])
            categories = profile.get("categories", [])
            language = profile.get("language", "")
            if preferred or categories or language:
                parts.append(
                    f"[用户画像] 平台偏好: {', '.join(preferred) if isinstance(preferred, list) else preferred}; "
                    f"品类: {', '.join(categories) if isinstance(categories, list) else categories}; "
                    f"语言: {language}"
                )

        # 情景记忆
        episodic = ctx.get("episodic_memory", [])
        if episodic:
            summaries = []
            for ep in episodic[:3]:
                if isinstance(ep, dict):
                    s = ep.get("summary") or ep.get("content", "")
                    if s:
                        summaries.append(s[:120])
            if summaries:
                parts.append(f"[历史对话要点] {'; '.join(summaries)}")

        # 最佳实践
        approaches = ctx.get("best_approaches", [])
        if approaches:
            approach_strs = []
            for a in approaches[:3]:
                if isinstance(a, dict):
                    approach_strs.append(f"{a.get('strategy', '')}(成功率{a.get('success_rate', '')})")
                elif isinstance(a, str):
                    approach_strs.append(a)
            if approach_strs:
                parts.append(f"[推荐策略] {', '.join(approach_strs)}")

        # N1: 负反馈反例 — 帮助 Agent 避开曾让用户不满意的回复方式
        negatives = ctx.get("negative_examples", [])
        if negatives:
            case_strs = []
            for idx, n in enumerate(negatives[:3], 1):
                if not isinstance(n, dict):
                    continue
                q = (n.get("user_input") or "")[:80]
                bad_reply = (n.get("agent_summary") or "")[:120]
                comment = (n.get("comment") or "").strip()
                case_strs.append(
                    f"反例{idx}: 用户问「{q}」 → 之前回复「{bad_reply}」"
                    + (f"(用户反馈: {comment})" if comment else "")
                )
            if case_strs:
                parts.append(
                    "[反例提醒] 以下回复曾被用户标记为不满意,请避免类似的回复方式:\n"
                    + "\n".join(case_strs)
                )

        # 会话交接
        handoff = ctx.get("session_handoff")
        if handoff and isinstance(handoff, dict):
            pending = handoff.get("pending_tasks", [])
            last_decision = handoff.get("last_decision", "")
            if pending or last_decision:
                parts.append(f"[会话交接] 上次决策: {last_decision}; 待办: {', '.join(pending) if isinstance(pending, list) else pending}")

        memory_prompt = "\n\n".join(parts) if parts else ""
        session = current_session.get()
        if session and session.context:
            from services.agent_runtime import context_prompt
            memory_prompt = context_prompt(session.context, memory_prompt)
        # 记录本次是否注入了检索增强记忆(供前端展示"记忆增强"信号)
        self._last_memory_boosted = bool(approaches or negatives)
        return memory_prompt


# 快捷工作流
QUICK_WORKFLOWS = {
    "ad_optimize": {"name": "一键广告优化", "icon": "Zap", "description": "扫描低ROAS广告并生成优化建议", "intent": IntentCategory.AD_OPTIMIZATION, "prompt": "帮我分析广告表现，找出低ROAS广告并给出优化建议"},
    "comment_reply": {"name": "30秒差评回复", "icon": "MessageCircle", "description": "自动生成差评回复草稿", "intent": IntentCategory.COMMENT_ANALYSIS, "prompt": "帮我查看最新差评并生成回复建议"},
    "stock_alert": {"name": "库存预警", "icon": "Package", "description": "检查低库存商品并预测断货时间", "intent": IntentCategory.SUPPLY_CHAIN, "prompt": "帮我检查库存状态，找出可能断货的商品"},
    "competitor_report": {"name": "竞品监控日报", "icon": "TrendingUp", "description": "生成竞品分析报告", "intent": IntentCategory.COMPETITOR_MONITORING, "prompt": "帮我分析竞品动态和差评趋势"},
    "content_generate": {"name": "智能内容生成", "icon": "FileText", "description": "根据产品信息生成文案", "intent": IntentCategory.CONTENT_CREATION, "prompt": "帮我生成产品文案"},
}

agent_router = UnifiedAgentRouter()
