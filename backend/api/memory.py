"""F15: Memory Browser API — 提供 5 类记忆系统的浏览与 Consolidation 触发接口。

端点概览:
  GET  /api/memory/stats         — 各类记忆条目数统计
  GET  /api/memory/profiles      — 用户画像列表(分页)
  GET  /api/memory/profiles/{uid}— 单个用户画像详情
  GET  /api/memory/episodes      — 情景记忆列表(分页,可按 user_id 过滤)
  GET  /api/memory/entities      — 实体记忆列表(可按 user_id/entity_type 过滤)
  GET  /api/memory/procedural    — 程序性记忆列表(可按 agent_name 过滤)
  GET  /api/memory/handoffs      — 会话交接列表
  POST /api/memory/consolidate   — 触发记忆固化(可选 user_id/session_id)
"""
import time
from fastapi import APIRouter, Query

from services.memory import memory_manager, BaseMemoryStore, SemanticMemory, ProceduralMemory
from loguru import logger

router = APIRouter(prefix="/api/memory", tags=["memory"])


def _safe_query(sql: str, params: tuple = ()) -> list:
    """安全执行查询,返回 dict 列表;失败返回空列表。"""
    try:
        with BaseMemoryStore.db_conn() as conn:
            cursor = conn.execute(sql, params)
            cols = [d[0] for d in cursor.description] if cursor.description else []
            return [dict(zip(cols, row)) for row in cursor.fetchall()]
    except Exception as e:
        logger.warning(f"Memory query failed: {e}")
        return []


# ---------------------------------------------------------------------------
# 1. 统计
# ---------------------------------------------------------------------------
@router.get("/stats")
async def get_memory_stats():
    """返回各类记忆存储的条目数统计。"""
    stats = memory_manager.get_stats()
    return {
        "success": True,
        "data": {
            "working_memory_messages": stats.working_memory_messages,
            "episodic_memory_count": stats.episodic_memory_count,
            "episodic_vec_count": stats.episodic_vec_count,
            "user_profile_count": stats.user_profile_count,
            "entity_memory_count": stats.entity_memory_count,
            "procedural_memory_count": stats.procedural_memory_count,
            "session_handoff_count": stats.session_handoff_count,
        },
    }


# ---------------------------------------------------------------------------
# 2. 用户画像 (Semantic Memory)
# ---------------------------------------------------------------------------
@router.get("/profiles")
async def list_profiles(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """列出所有用户画像(分页)。"""
    rows = _safe_query(
        "SELECT user_id, interaction_count, total_sessions, avg_session_length, "
        "language, budget_range, preferred_platforms, categories, frequent_intents, "
        "last_interaction_at "
        "FROM user_profiles ORDER BY interaction_count DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    # 解析 JSON 字段
    import json
    for r in rows:
        for k in ("preferred_platforms", "categories", "frequent_intents"):
            if r.get(k):
                try:
                    r[k] = json.loads(r[k]) if isinstance(r[k], str) else r[k]
                except (json.JSONDecodeError, TypeError):
                    pass
        r["last_interaction_at"] = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["last_interaction_at"]))
            if r.get("last_interaction_at") else None
        )
    return {"success": True, "data": rows, "total": len(rows)}


@router.get("/profiles/{user_id}")
async def get_profile_detail(user_id: str):
    """获取单个用户画像的完整详情。"""
    profile = SemanticMemory.get_user_profile(user_id)
    return {"success": True, "data": profile}


# ---------------------------------------------------------------------------
# 3. 情景记忆 (Episodic Memory)
# ---------------------------------------------------------------------------
@router.get("/episodes")
async def list_episodes(
    user_id: str = Query(default=""),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """列出情景记忆条目(可按 user_id 过滤)。"""
    if user_id:
        rows = _safe_query(
            "SELECT user_id, session_id, query, response, intent, created_at "
            "FROM episodic_memory WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        )
    else:
        rows = _safe_query(
            "SELECT user_id, session_id, query, response, intent, created_at "
            "FROM episodic_memory ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
    for r in rows:
        r["created_at_fmt"] = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["created_at"]))
            if r.get("created_at") else None
        )
    return {"success": True, "data": rows, "count": len(rows)}


# ---------------------------------------------------------------------------
# 4. 实体记忆 (Entity Memory)
# ---------------------------------------------------------------------------
@router.get("/entities")
async def list_entities(
    user_id: str = Query(default=""),
    entity_type: str = Query(default=""),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """列出实体记忆(可按 user_id / entity_type 过滤)。"""
    clauses = []
    params: list = []
    if user_id:
        clauses.append("user_id = ?")
        params.append(user_id)
    if entity_type:
        clauses.append("entity_type = ?")
        params.append(entity_type)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])
    rows = _safe_query(
        f"SELECT user_id, entity_type, entity_id, entity_name, summary, created_at "
        f"FROM entity_memory {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        tuple(params),
    )
    for r in rows:
        r["created_at_fmt"] = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["created_at"]))
            if r.get("created_at") else None
        )
    return {"success": True, "data": rows, "count": len(rows)}


# ---------------------------------------------------------------------------
# 5. 程序性记忆 (Procedural Memory)
# ---------------------------------------------------------------------------
@router.get("/procedural")
async def list_procedural(
    agent_name: str = Query(default=""),
    success_only: bool = Query(default=False),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """列出程序性记忆(Agent 最佳实践与失败案例)。"""
    clauses = []
    params: list = []
    if agent_name:
        clauses.append("agent_name = ?")
        params.append(agent_name)
    if success_only:
        clauses.append("success = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])
    rows = _safe_query(
        f"SELECT agent_name, task_type, approach, success, result_summary, created_at "
        f"FROM procedural_memory {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        tuple(params),
    )
    for r in rows:
        r["success"] = bool(r.get("success"))
        r["created_at_fmt"] = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["created_at"]))
            if r.get("created_at") else None
        )
    return {"success": True, "data": rows, "count": len(rows)}


# ---------------------------------------------------------------------------
# 6. 会话交接 (Session Handoff)
# ---------------------------------------------------------------------------
@router.get("/handoffs")
async def list_handoffs(
    user_id: str = Query(default=""),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """列出会话交接记录。"""
    import json
    if user_id:
        rows = _safe_query(
            "SELECT user_id, from_session, to_session, summary, decisions, pending_tasks, created_at "
            "FROM session_handoff WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        )
    else:
        rows = _safe_query(
            "SELECT user_id, from_session, to_session, summary, decisions, pending_tasks, created_at "
            "FROM session_handoff ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
    for r in rows:
        for k in ("decisions", "pending_tasks"):
            if r.get(k):
                try:
                    r[k] = json.loads(r[k]) if isinstance(r[k], str) else r[k]
                except (json.JSONDecodeError, TypeError):
                    pass
        r["created_at_fmt"] = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["created_at"]))
            if r.get("created_at") else None
        )
    return {"success": True, "data": rows, "count": len(rows)}


# ---------------------------------------------------------------------------
# 7. 触发记忆固化
# ---------------------------------------------------------------------------
@router.post("/consolidate")
async def trigger_consolidation(
    user_id: str = Query(default=""),
    session_id: str = Query(default=""),
):
    """手动触发记忆固化(Working→Episodic→Semantic→Procedural)。

    传入 user_id + session_id 时执行全链路固化;
    不传参数时仅执行全局程序性记忆固化与过期清理。
    """
    try:
        total = memory_manager.consolidate(
            user_id=user_id or None,
            session_id=session_id or None,
        )
        return {
            "success": True,
            "data": {"consolidated_count": total},
            "message": f"固化完成,共处理 {total} 条记忆",
        }
    except Exception as e:
        logger.error(f"Memory consolidation failed: {e}")
        return {"success": False, "error": str(e)}
