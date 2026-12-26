from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from loguru import logger
from models.database import database
from agents.base import AgentRegistry
from services.orchestrator import _ensure_agents_registered, agent_router
from services.memory import ProceduralMemory

router = APIRouter()


# v2.1.0:Skill 自动抽离(避免循环 import,延迟导入)
async def _maybe_extract_skill(session_id: str, user_id: str,
                                agent_name: str, agent_summary: str,
                                feedback_type: str) -> None:
    """当用户给 thumbs_up 且回复内容足够丰富时,异步抽离为 Skill。

    触发条件(沿用计划决策 4.2):
      - feedback_type == 'thumbs_up'
      - agent_summary 长度 > 100
    失败不阻塞主流程,仅记录 warning。
    """
    if feedback_type != "thumbs_up":
        return
    if not agent_summary or len(agent_summary) <= 100:
        return
    try:
        import asyncio
        from services.skill_market import skill_market_service
        asyncio.create_task(
            skill_market_service.auto_extract_from_session(
                session_id=session_id,
                task_summary=agent_summary,
                workflow_trace=[],  # 当前 API 未传 workflow_trace,留空
                user_id=user_id,
            )
        )
        logger.info(f"[v2.1.0] auto_extract triggered for session={session_id} agent={agent_name}")
    except Exception as e:
        logger.warning(f"[v2.1.0] auto_extract failed (non-blocking): {e}")


class ChatRequest(BaseModel):
    user_input: str = Field(min_length=1, max_length=12_000)
    session_id: str = "default"
    user_id: str = "default_user"
    context: dict = Field(default_factory=dict)
    idempotency_key: str | None = None


# N1: Agent 回复反馈请求体
# feedback_type includes outcome-specific feedback for later review; it never changes execution policy directly.
class AgentFeedbackRequest(BaseModel):
    session_id: str = Field(default="default", description="产生该回复的会话 ID")
    user_id: str = Field(default="default_user", description="提交反馈的用户 ID")
    agent_name: str = Field(..., description="产生回复的 Agent 名称,如 marketing/customer_service 等")
    intent: str = Field(default="", description="当时的意图分类,用于按任务类型聚合反例")
    user_input: str = Field(default="", description="当时的用户输入,便于反例展示")
    agent_summary: str = Field(..., description="Agent 当时给出的回复内容")
    feedback_type: str = Field(..., description="反馈类型: thumbs_up / thumbs_down / adopted / rejected")
    comment: str = Field(default="", description="用户可选的文字说明")


@router.post("/api/agents/chat")
async def chat(req: ChatRequest, request: Request):
    from api.runs import chat_and_wait, run_owner
    return await chat_and_wait(req.user_input, run_owner(request), req.session_id,
                               req.context, req.idempotency_key)


@router.post("/api/agents/feedback")
async def submit_agent_feedback(req: AgentFeedbackRequest):
    """N1: 接收前端用户对 Agent 回复的反馈。

    回流路径:
    1. 写入 agent_feedback 表(原始反馈留痕,便于审计和离线分析)
    2. 调用 ProceduralMemory.record_feedback 自动回流到 procedural_memory 表
       - thumbs_up / adopted   → success=1(正例,强化该策略)
       - thumbs_down / rejected → success=0(反例,下次同类任务会作为反例注入 prompt)
    """
    if req.feedback_type not in ("thumbs_up", "thumbs_down", "adopted", "rejected", "data_incorrect", "not_applicable", "execution_failed", "outcome_poor"):
        return {"success": False, "error": f"invalid feedback_type: {req.feedback_type}"}

    try:
        ok = ProceduralMemory.record_feedback(
            session_id=req.session_id,
            user_id=req.user_id,
            agent_name=req.agent_name,
            intent=req.intent,
            user_input=req.user_input,
            agent_summary=req.agent_summary,
            feedback_type=req.feedback_type,
            comment=req.comment,
        )
        # v2.1.0:thumbs_up 时异步触发 Skill 自动抽离(数据飞轮关键)
        if ok and req.feedback_type == "thumbs_up":
            await _maybe_extract_skill(
                session_id=req.session_id,
                user_id=req.user_id,
                agent_name=req.agent_name,
                agent_summary=req.agent_summary,
                feedback_type=req.feedback_type,
            )
        return {
            "success": ok,
            "message": "反馈已记录,将用于优化后续回复" if ok else "反馈记录失败,请稍后重试",
        }
    except Exception as e:
        logger.error(f"[N1] /api/agents/feedback failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/agents/feedback/stats")
async def get_feedback_stats(agent_name: str = "", days: int = 7):
    """N1: 查询指定 Agent(或全部)近 N 天的反馈统计,便于前端展示 Continuous Learning 效果。"""
    try:
        conn = database._get_conn()
        import time as _time
        cutoff = _time.time() - days * 86400
        if agent_name:
            cursor = conn.execute(
                """SELECT feedback_type, COUNT(*) FROM agent_feedback
                   WHERE agent_name = ? AND created_at >= ?
                   GROUP BY feedback_type""",
                (agent_name, cutoff),
            )
        else:
            cursor = conn.execute(
                """SELECT feedback_type, COUNT(*) FROM agent_feedback
                   WHERE created_at >= ?
                   GROUP BY feedback_type""",
                (cutoff,),
            )
        breakdown = {r[0]: r[1] for r in cursor.fetchall()}

        positive = breakdown.get("thumbs_up", 0) + breakdown.get("adopted", 0)
        negative = breakdown.get("thumbs_down", 0) + breakdown.get("rejected", 0)
        total = positive + negative
        satisfaction_rate = round(positive / total, 4) if total > 0 else 0.0

        return {
            "success": True,
            "data": {
                "agent_name": agent_name or "all",
                "days": days,
                "breakdown": breakdown,
                "positive": positive,
                "negative": negative,
                "satisfaction_rate": satisfaction_rate,
            },
        }
    except Exception as e:
        logger.warning(f"[N1] feedback stats query failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/agents/feedback/aggregate")
async def aggregate_feedback(agent_name: str, days: int = 7):
    """N1: 触发 LLM 聚合指定 Agent 近 N 天的反馈,生成改进建议。

    可由管理员手动触发,或由 scheduler 周期性调用(每周一次)。
    返回的 improvement_suggestions 可作为人工评审是否更新 soul prompt 的依据。
    """
    try:
        result = await ProceduralMemory.aggregate_feedback_for_improvement(agent_name, days=days)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[N1] /api/agents/feedback/aggregate failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/agents")
async def get_agents():
    _ensure_agents_registered()

    db_agents = {a.get("id", ""): a for a in database.get_agents()}

    registered_agents = []
    for agent_cls in AgentRegistry.get_all():
        # P1: 使用共享单例实例,避免与 Orchestrator 各自实例化造成状态不一致
        agent = AgentRegistry.get_instance(agent_cls.__name__)
        agent_id_map = {
            "customer_service": "cs",
            "marketing": "ads",
            "content": "content",
            "supply_chain": "inventory",
            "analytics": "dashboard",
            "general": "general",
        }
        agent_id = agent_id_map.get(agent.name, agent.name)

        db_agent = db_agents.get(agent_id, {})
        registered_agents.append({
            "id": agent_id,
            "name": agent.name,
            "display_name": _get_display_name(agent.name),
            "description": agent.description,
            "supported_intents": agent.supported_intents,
            "enabled": bool(db_agent.get("enabled", True)),
            "status": db_agent.get("status", "running"),
        })

    return {"success": True, "data": registered_agents}


@router.get("/api/agents/list")
async def get_agents_list():
    return await get_agents()


def _get_display_name(agent_name: str) -> str:
    names = {
        "customer_service": "智能客服",
        "marketing": "营销优化",
        "content": "内容创作",
        "supply_chain": "供应链管理",
        "analytics": "数据分析",
        "general": "通用助手",
    }
    return names.get(agent_name, agent_name)
