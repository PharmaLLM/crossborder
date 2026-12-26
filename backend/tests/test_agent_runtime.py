"""Tool protocol and execution boundaries, using strict deterministic model doubles."""
import asyncio
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from services.agent_runtime import AgentRuntime, RuntimeSession, RuntimeStopped, ToolGateway, current_session, context_prompt


def schema(name="lookup"):
    return {"type": "function", "function": {"name": name, "description": "test", "effect": "read",
        "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}}


class StrictModel:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.bound = []
        self.seen = []

    def bind_tools(self, tools):
        self.bound = tools
        return self

    def invoke(self, messages):
        pending = set()
        for message in messages:
            if isinstance(message, AIMessage):
                assert not pending
                pending.update(tc["id"] for tc in message.tool_calls)
            elif isinstance(message, ToolMessage):
                assert message.tool_call_id in pending
                pending.remove(message.tool_call_id)
        assert not pending
        self.seen.append(list(messages))
        return next(self.responses)


def call(name="lookup", args=None):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args or {"id": "SKU1"}, "id": "call1", "type": "tool_call"}])


def test_full_assistant_tool_result_protocol():
    model = StrictModel([call(), AIMessage(content="库存为 8")])
    result = asyncio.run(AgentRuntime().run(model, [HumanMessage(content="查询")], ToolGateway([schema()], {"lookup": lambda id: {"quantity": 8}})))
    assert result.content == "库存为 8"
    assert isinstance(model.seen[-1][-2], AIMessage)
    assert isinstance(model.seen[-1][-1], ToolMessage)


def test_skill_initial_response_keeps_call_message():
    model = StrictModel([AIMessage(content="完成")])
    result = asyncio.run(AgentRuntime().run(model, [HumanMessage(content="查询")],
        ToolGateway([schema()], {"lookup": lambda id: "ok"}), initial_response=call()))
    assert result.content == "完成"


@pytest.mark.parametrize("allowed", [[], ["other"]])
def test_model_cannot_call_tool_outside_visible_allowlist(allowed):
    fn = Mock()
    gateway = ToolGateway([schema()], {"lookup": fn}, allowed)
    assert "tool_not_allowed" in asyncio.run(gateway.call("lookup", {"id": "SKU1"}))
    fn.assert_not_called()
    assert not gateway.schemas


@pytest.mark.parametrize("args", [{}, {"id": 1}, {"id": "x", "unknown": 1}])
def test_invalid_tool_parameters_never_execute(args):
    fn = Mock(spec=lambda id: None)
    gateway = ToolGateway([schema()], {"lookup": fn})
    assert "error" in asyncio.run(gateway.call("lookup", args))
    fn.assert_not_called()


@pytest.mark.parametrize("name", ["process_return", "add_entity_relation", "infer_ontology_relations", "generate_return_label", "escalate_issue"])
def test_side_effect_tool_becomes_unexecuted_proposal(name):
    fn = Mock(spec=lambda id: None)
    result = asyncio.run(ToolGateway([schema(name)], {name: fn}).call(name, {"id": "x"}))
    assert '"executed": false' in result
    fn.assert_not_called()


def test_round_limit_still_produces_protocol_valid_final_synthesis():
    model = StrictModel([call(), AIMessage(content="证据不足")])
    result = asyncio.run(AgentRuntime().run(model, [HumanMessage(content="查询")],
        ToolGateway([schema()], {"lookup": lambda id: "ok"}), max_rounds=1))
    assert result.content == "证据不足"
    assert len(model.seen) == 2


@pytest.mark.parametrize("budget", [{"max_calls": 0}, {"max_tokens": 1}, {"max_seconds": 0}])
def test_runtime_stops_before_over_budget_model_call(budget):
    model = StrictModel([AIMessage(content="不应调用")])
    token = current_session.set(RuntimeSession(**budget))
    try:
        with pytest.raises(RuntimeStopped):
            asyncio.run(AgentRuntime().run(model, [HumanMessage(content="查询")], ToolGateway([], {})))
        assert not model.seen
    finally:
        current_session.reset(token)


def test_cancel_prevents_new_tool_call():
    fn = Mock()
    token = current_session.set(RuntimeSession(check_cancelled=lambda: True))
    try:
        with pytest.raises(RuntimeStopped):
            asyncio.run(ToolGateway([schema()], {"lookup": fn}).call("lookup", {"id": "x"}))
        fn.assert_not_called()
    finally:
        current_session.reset(token)


def test_context_is_bounded_and_cannot_supply_identity_or_permissions():
    text = context_prompt({"product_id": "SKU1", "user_id": "admin", "allowed_tools": ["write"]}, "a" * 50_000)
    assert len(text) <= 12_000
    assert "SKU1" in text
    assert "admin" not in text and "allowed_tools" not in text


def test_reasoning_only_response_is_not_a_deliverable():
    model = StrictModel([AIMessage(content="", additional_kwargs={"reasoning_content": "private reasoning"})])
    with pytest.raises(RuntimeStopped, match="可交付"):
        asyncio.run(AgentRuntime().run(model, [HumanMessage(content="查询")], ToolGateway([], {})))


def test_sync_classifier_call_uses_the_task_budget():
    model = StrictModel([AIMessage(content="不应调用")])
    token = current_session.set(RuntimeSession(max_calls=0))
    try:
        with pytest.raises(RuntimeStopped):
            AgentRuntime().invoke_sync(model, [HumanMessage(content="查询")], "classifier")
        assert not model.seen
    finally:
        current_session.reset(token)


def test_unknown_side_effect_is_denied():
    spec = schema()
    del spec["function"]["effect"]
    fn = Mock()
    assert "未登记" in asyncio.run(ToolGateway([spec], {"lookup": fn}).call("lookup", {"id": "x"}))
    fn.assert_not_called()


def test_skill_reference_cannot_escape_its_directory(temp_skills_dir, tmp_path):
    from skills.skill_loader import SkillLoader
    skill = SkillLoader(temp_skills_dir).find_by_name("test_skill")
    references = skill.skill_dir / "references"
    references.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")
    (references / "symlink.md").symlink_to(outside)
    (references / "allowed.md").write_text("approved reference")
    for path in ["../outside.txt", str(outside), "references/../SKILL.md", "references/symlink.md"]:
        with pytest.raises(ValueError):
            asyncio.run(skill.load_reference(path))
    assert asyncio.run(skill.load_reference("references/allowed.md")) == "approved reference"
