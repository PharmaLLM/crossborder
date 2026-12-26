from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional
import asyncio
import threading

from pydantic import BaseModel
from loguru import logger

from utils.prompt_safety import sanitize_user_input
# P3: 可观测性 - LLM / Tool / Agent 指标
from utils.metrics import instrument_agent_execution
from config.constants import (
    MAX_SKILL_ROUNDS,
)


class IntentCategory(str, Enum):
    """意图类别枚举 - 单一来源"""
    COMMENT_ANALYSIS = "comment_analysis"
    AD_OPTIMIZATION = "ad_optimization"
    PRODUCT_ANALYSIS = "product_analysis"
    SUPPLY_CHAIN = "supply_chain"
    CONTENT_CREATION = "content_creation"
    DASHBOARD = "dashboard"
    ATTRIBUTION = "attribution"
    COMPETITOR_MONITORING = "competitor_monitoring"
    COMPLIANCE_CHECK = "compliance_check"
    ORDER_MANAGEMENT = "order_management"
    PRICING_STRATEGY = "pricing_strategy"
    CUSTOMER_INTELLIGENCE = "customer_intelligence"
    AFTER_SALES = "after_sales"
    SEO_OPTIMIZATION = "seo_optimization"
    COMMENT_INSIGHT = "comment_insight"
    GENERAL = "general"


class AgentAction(BaseModel):
    type: str
    params: dict = {}
    description: str = ""
    requires_confirmation: bool = False


class AgentResponse(BaseModel):
    agent: str
    intent: str
    summary: str
    actions: list[AgentAction] = []
    data: dict = {}
    suggestions: list[str] = []
    requires_followup: bool = False
    skills_used: list[str] = []
    collaboration_trace: list[dict] = []


class BaseAgent(ABC):
    """
    统一 Agent 抽象基类 - 第一公民

    每个 Agent 包含:
    - 身份: name, description, soul
    - 能力: supported_intents, skill_names, tool_names
    - 依赖注入: _skill_loader, _tool_functions (由 Orchestrator 注入)
    """

    def __init_subclass__(cls, **kwargs):
        """P3: 子类创建时自动给 execute 方法加上 instrument_agent_execution 装饰器。

        这样无需修改每个 agent 子类文件,所有现有/未来 Agent 的 execute 调用
        都会自动记录 agent_executions_total / agent_execution_duration_seconds 指标。
        """
        super().__init_subclass__(**kwargs)
        # 只装饰子类自己定义的 execute(避免重复装饰基类的抽象方法)
        if "execute" in cls.__dict__:
            original = cls.__dict__["execute"]
            if asyncio.iscoroutinefunction(original) and not getattr(original, "_instrumented", False):
                wrapped = instrument_agent_execution(original)
                wrapped._instrumented = True
                cls.execute = wrapped

    # ── 身份属性（子类必须实现）──

    @property
    @abstractmethod
    def name(self) -> str:
        """Agent 唯一标识"""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Agent 描述"""
        ...

    @property
    @abstractmethod
    def soul(self) -> str:
        """Agent 人格定义（作为 system prompt 的核心）"""
        ...

    @property
    @abstractmethod
    def supported_intents(self) -> list[str]:
        """支持的意图列表"""
        ...

    # ── 能力属性（子类可选覆盖）──

    @property
    def skill_names(self) -> list[str]:
        """该 Agent 拥有的 Skill 列表"""
        return []

    @property
    def tool_names(self) -> list[str]:
        """该 Agent 可用的 Tool 列表"""
        return []

    # ── 依赖注入（由 Orchestrator 设置）──

    _skill_loader = None
    _tool_functions: dict = {}
    _tool_schemas: list = []

    def inject_dependencies(self, skill_loader, tool_functions: dict, tool_schemas: list):
        """注入共享依赖"""
        self._skill_loader = skill_loader
        self._tool_functions = tool_functions
        self._tool_schemas = tool_schemas

    # ── 核心方法 ──

    def can_handle(self, intent: str) -> bool:
        return intent in self.supported_intents

    @abstractmethod
    async def execute(self, user_input: str, intent: str, entities: dict = None, memory_context: str = "") -> AgentResponse:
        """执行核心逻辑 - 子类必须实现

        Args:
            memory_context: 由 Orchestrator 注入的记忆上下文片段(用户画像/情景记忆/最佳实践/会话交接)。
                           子类应将其向下传递给 execute_skill / execute_with_tools,以注入到 LLM 的 system prompt。
        """
        ...

    def get_suggestions(self, context: dict = None) -> list[str]:
        return []

    # ── Skill 调用 ──

    async def execute_skill(self, skill_name: str, user_input: str, memory_context: str = "") -> dict:
        from services.agent_runtime import execute_skill
        if not self._skill_loader:
            return {"content": "", "skill_name": skill_name}
        skill = self._skill_loader.find_by_name(skill_name)
        if not skill:
            return {"content": "", "skill_name": skill_name}
        result = await execute_skill(skill, user_input, self._tool_schemas,
                                     self._tool_functions, memory=memory_context)
        return {"content": result.content, "skill_name": skill_name,
                "actions": result.actions, "tools": result.tools}

    async def _process_skill_tool_calls(self, skill, user_input: str, skill_result: dict, memory_context: str = "") -> dict:
        """Compatibility path for a Skill's initial model response."""
        from langchain_core.messages import AIMessage, SystemMessage, HumanMessage
        from services.agent_runtime import ToolGateway, agent_runtime, context_prompt
        from utils.llm_client import get_llm_no_stream
        body = await skill.load_body()
        messages = [SystemMessage(content=body + "\n" + context_prompt({}, memory_context)),
                    HumanMessage(content=user_input)]
        initial = AIMessage(content=skill_result.get("content", ""),
                            tool_calls=skill_result.get("tool_calls", []))
        result = await agent_runtime.run(
            get_llm_no_stream(), messages,
            ToolGateway(self._tool_schemas, self._tool_functions, skill.metadata.allowed_tools or []),
            agent=self.name, initial_response=initial,
        )
        return {"content": result.content, "skill_name": skill.metadata.name,
                "actions": result.actions, "tools": result.tools}

    def _select_skill(self, intent: str) -> Optional[str]:
        """根据意图选择合适的 Skill"""
        intent_to_skill = {}
        for skill_name in self.skill_names:
            if self._skill_loader:
                skill = self._skill_loader.find_by_name(skill_name)
                if skill and skill.metadata.metadata:
                    skill_intent = skill.metadata.metadata.get("intent", "")
                    if skill_intent:
                        intent_to_skill[skill_intent] = skill_name

        # 直接匹配
        if intent in intent_to_skill:
            return intent_to_skill[intent]

        # 默认返回第一个 Skill
        if self.skill_names:
            return self.skill_names[0]

        return None

    # ── 统一的 Tool Calling 循环 ──

    async def execute_with_tools(self, user_input: str, intent: str = "general", entities: dict = None, memory_context: str = "") -> AgentResponse:
        from langchain_core.messages import SystemMessage, HumanMessage
        from services.agent_runtime import ToolGateway, agent_runtime, context_prompt, current_session
        from utils.llm_client import get_task_llm
        session = current_session.get()
        messages = [
            SystemMessage(content=self.soul + "\n" + context_prompt(session.context if session else entities, memory_context)),
            HumanMessage(content=sanitize_user_input(user_input)),
        ]
        result = await agent_runtime.run(
            get_task_llm(session.context.get("model_profile", "standard") if session else "standard"), messages,
            ToolGateway(self._tool_schemas, self._tool_functions, self.tool_names),
            agent=self.name, max_rounds=MAX_SKILL_ROUNDS,
            emit=session.emit if session else None,
        )
        return AgentResponse(
            agent=self.name, intent=intent, summary=result.content,
            data={"tools_used": result.tools},
            actions=[AgentAction(**a) for a in result.actions],
            suggestions=self.get_suggestions(),
        )

    def _build_response(self, summary: str, intent: str, data: dict = None,
                        actions: list[AgentAction] = None, skills_used: list[str] = None) -> AgentResponse:
        """构建标准 AgentResponse"""
        return AgentResponse(
            agent=self.name,
            intent=intent,
            summary=summary,
            data=data or {},
            actions=actions or [],
            suggestions=self.get_suggestions(),
            skills_used=skills_used or [],
        )


class AgentRegistry:
    """Agent 注册中心（线程安全）- 优化版本：延迟构建意图映射"""

    _agents: dict[str, type[BaseAgent]] = {}
    _intent_map: dict[str, type[BaseAgent]] = {}  # 延迟构建的意图到Agent映射
    _intent_map_built: bool = False
    _instances: dict[str, BaseAgent] = {}  # P1: 共享单例实例缓存,消除双重实例化
    _lock = threading.Lock()

    @classmethod
    def register(cls, agent_cls: type[BaseAgent]):
        with cls._lock:
            cls._agents[agent_cls.__name__] = agent_cls
            # 注册时不再实例化 agent；意图映射延迟到首次 find_by_intent 调用
            cls._intent_map_built = False
        return agent_cls

    @classmethod
    def _ensure_intent_map(cls):
        """延迟构建意图映射，避免注册时实例化所有 agent"""
        if cls._intent_map_built:
            return
        with cls._lock:
            if cls._intent_map_built:
                return
            for agent_cls in cls._agents.values():
                try:
                    instance = agent_cls()
                    for intent in instance.supported_intents:
                        cls._intent_map[intent] = agent_cls
                except (TypeError, AttributeError) as e:
                    # Q2: Agent 实例化或属性访问异常(如 supported_intents 未实现)
                    logger.warning(f"Failed to build intent map for {agent_cls.__name__} (init error): {e}")
                except Exception as e:
                    # Q2: 其他未预期异常兜底
                    logger.warning(f"Failed to build intent map for {agent_cls.__name__}: {e}")
            cls._intent_map_built = True

    @classmethod
    def get_all(cls) -> list[type[BaseAgent]]:
        with cls._lock:
            return list(cls._agents.values())

    @classmethod
    def get(cls, name: str) -> type[BaseAgent] | None:
        with cls._lock:
            return cls._agents.get(name)

    @classmethod
    def get_instance(cls, name: str, *args, **kwargs) -> BaseAgent | None:
        """P1: 返回 Agent 的共享单例实例。

        全系统(Orchestrator、Supervisor 等)通过该入口获取实例,确保同一 Agent
        类在进程内只实例化一次,消除此前 Orchestrator 内部再 new 一遍造成的
        双重实例化与状态不一致。
        """
        with cls._lock:
            inst = cls._instances.get(name)
            if inst is not None:
                return inst
            agent_cls = cls._agents.get(name)
            if agent_cls is None:
                return None
            inst = agent_cls(*args, **kwargs)
            cls._instances[name] = inst
            return inst

    @classmethod
    def get_all_instances(cls) -> list[BaseAgent]:
        """P1: 返回所有已注册 Agent 的共享单例实例列表(按需实例化)。"""
        instances: list[BaseAgent] = []
        for agent_cls in cls.get_all():
            inst = cls.get_instance(agent_cls.__name__)
            if inst is not None:
                instances.append(inst)
        return instances

    @classmethod
    def find_by_intent(cls, intent: str) -> type[BaseAgent] | None:
        """根据意图查找 Agent（延迟构建映射，首次调用时实例化）"""
        cls._ensure_intent_map()
        with cls._lock:
            return cls._intent_map.get(intent)

    @classmethod
    def clear(cls):
        with cls._lock:
            cls._agents.clear()
