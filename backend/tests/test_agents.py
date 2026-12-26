"""
测试 Agent 注册和路由
"""
import pytest
from agents.base import BaseAgent, AgentRegistry, IntentCategory


class MockAgent(BaseAgent):
    """测试用 Mock Agent"""
    
    @property
    def name(self) -> str:
        return "mock_agent"
    
    @property
    def description(self) -> str:
        return "Mock agent for testing"
    
    @property
    def soul(self) -> str:
        return "You are a mock agent."
    
    @property
    def supported_intents(self) -> list[str]:
        return [IntentCategory.GENERAL]
    
    async def execute(self, user_input: str, intent: str, entities: dict = None):
        from agents.base import AgentResponse
        return AgentResponse(
            agent=self.name,
            intent=intent,
            summary=f"Mock response to: {user_input}",
        )


class TestAgentRegistry:
    """测试 Agent 注册中心"""
    
    def setup_method(self):
        """每个测试前清空注册表"""
        AgentRegistry.clear()
    
    def test_register_agent(self):
        """测试注册 Agent"""
        AgentRegistry.register(MockAgent)
        agents = AgentRegistry.get_all()
        assert len(agents) == 1
        assert MockAgent in agents
    
    def test_get_agent_by_name(self):
        """测试通过名称获取 Agent"""
        AgentRegistry.register(MockAgent)
        agent_cls = AgentRegistry.get("MockAgent")
        assert agent_cls == MockAgent
    
    def test_get_nonexistent_agent(self):
        """测试获取不存在的 Agent"""
        agent_cls = AgentRegistry.get("NonExistentAgent")
        assert agent_cls is None
    
    def test_find_by_intent(self):
        """测试通过意图查找 Agent"""
        AgentRegistry.register(MockAgent)
        agent_cls = AgentRegistry.find_by_intent(IntentCategory.GENERAL)
        assert agent_cls == MockAgent
    
    def test_find_by_intent_not_found(self):
        """测试查找不支持的意图"""
        AgentRegistry.register(MockAgent)
        agent_cls = AgentRegistry.find_by_intent(IntentCategory.AD_OPTIMIZATION)
        assert agent_cls is None
    
    def test_clear_registry(self):
        """测试清空注册表"""
        AgentRegistry.register(MockAgent)
        assert len(AgentRegistry.get_all()) == 1
        AgentRegistry.clear()
        assert len(AgentRegistry.get_all()) == 0
    
    def test_multiple_agents_same_intent(self):
        """测试多个 Agent 支持相同意图"""
        AgentRegistry.register(MockAgent)
        
        class AnotherMockAgent(MockAgent):
            @property
            def name(self) -> str:
                return "another_mock_agent"
        
        AgentRegistry.register(AnotherMockAgent)
        
        # 后注册的应该覆盖先注册的
        agent_cls = AgentRegistry.find_by_intent(IntentCategory.GENERAL)
        assert agent_cls == AnotherMockAgent


class TestBaseAgent:
    """测试 BaseAgent 基类"""
    
    def test_can_handle_intent(self):
        """测试意图处理能力检查"""
        agent = MockAgent()
        assert agent.can_handle(IntentCategory.GENERAL) is True
        assert agent.can_handle(IntentCategory.AD_OPTIMIZATION) is False
    
    def test_skill_names_default(self):
        """测试默认 skill_names"""
        agent = MockAgent()
        assert agent.skill_names == []
    
    def test_tool_names_default(self):
        """测试默认 tool_names"""
        agent = MockAgent()
        assert agent.tool_names == []

