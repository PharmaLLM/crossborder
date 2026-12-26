import json
import struct
import time
import threading
from dataclasses import dataclass
from typing import Optional
from loguru import logger

from models.database import vector_store
# Q1: 引入 BaseMemoryStore 基类,消除 _get_conn / ensure_table 重复代码
from services.memory_base import BaseMemoryStore


MAX_CONTEXT_MESSAGES = 20
SUMMARY_TRIGGER_COUNT = 30
EMBEDDING_DIM = 768
# P1修复: 会话摘要内存 TTL(秒),超时未使用则自动淘汰,防止异常结束的 session 造成内存泄漏
SUMMARY_TTL_SECONDS = 3600


async def _run_sync(func, *args):
    """遗留优化①: 将同步的 SQLite 读写从事件循环中剥离。

    get_full_context 是 async 方法,但其内部调用的 EpisodicMemory/SemanticMemory/
    ProceduralMemory/SessionHandoff 方法均是同步函数,直接调用会阻塞 asyncio 事件循环,
    拖慢整个服务的并发吞吐。这里统一用 asyncio 默认线程池执行,避免阻塞。
    （LLM 调用另有专用线程池 utils.llm_executor，此处仅限数据库 I/O。）
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, func, *args)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class WorkingMemory:

    # P1修复: 存储值为 (摘要文本, 写入时间戳) 元组,支持 TTL 过期淘汰
    _running_summaries: dict[str, tuple[str, float]] = {}
    _lock = threading.Lock()

    @staticmethod
    async def get_context_messages(session_id: str, max_messages: int = MAX_CONTEXT_MESSAGES) -> list[dict]:
        history = vector_store.get_chat_history(session_id, limit=SUMMARY_TRIGGER_COUNT)

        if len(history) <= max_messages:
            return [{"role": h["role"], "content": h["content"]} for h in history]

        older = history[:-max_messages]
        recent = history[-max_messages:]

        summary = await WorkingMemory._incremental_summarize(older, session_id)

        context = []
        if summary:
            context.append({"role": "system", "content": f"[对话摘要] {summary}"})
        context.extend([{"role": h["role"], "content": h["content"]} for h in recent])
        return context

    @staticmethod
    async def _incremental_summarize(older_messages: list[dict], session_id: str) -> str:
        if not older_messages:
            return ""

        running = WorkingMemory._get_running_summary(session_id)

        new_parts = [f"{m['role']}: {m['content'][:200]}" for m in older_messages]
        new_text = "\n".join(new_parts)

        if len(new_text) < 50:
            return running

        try:
            from utils.llm_client import get_llm_no_stream
            from langchain_core.messages import HumanMessage, SystemMessage
            from utils.llm_executor import run_llm
            llm = get_llm_no_stream()

            if running:
                prompt = f"基于已有摘要：{running}\n\n新增对话：{new_text}\n\n请更新摘要，保留关键信息和决策要点，2-3句话。"
            else:
                prompt = f"请将以下对话历史压缩为2-3句话的摘要，保留关键信息和决策要点。\n{new_text}"

            # P0修复: LLM 同步调用放入专用线程池,避免阻塞事件循环
            response = await run_llm(llm.invoke, [
                SystemMessage(content="你是对话摘要生成器。输出简洁的中文摘要。"),
                HumanMessage(content=prompt),
            ])
            result = response.content
            WorkingMemory._set_running_summary(session_id, result)
            return result
        except Exception as e:
            logger.warning(f"Failed to incremental summarize: {e}")
            key_frames = WorkingMemory._extract_key_frames(older_messages)
            WorkingMemory._set_running_summary(session_id, key_frames)
            return key_frames

    @staticmethod
    def _extract_key_frames(messages: list[dict]) -> str:
        frames = []
        for m in messages:
            if m["role"] == "user" and len(m["content"]) > 5:
                frames.append(f"[Q: {m['content'][:80]}]")
            elif m["role"] == "assistant" and len(m["content"]) > 10:
                conclusion = m["content"][:60]
                frames.append(f"[A: {conclusion}]")
        return " → ".join(frames[:5]) if frames else ""

    @staticmethod
    def _get_running_summary(session_id: str) -> str:
        """P1修复: 读取会话摘要并按 TTL 自动淘汰过期条目,防止内存泄漏。"""
        now = time.time()
        with WorkingMemory._lock:
            entry = WorkingMemory._running_summaries.get(session_id)
            if entry is None:
                return ""
            text, ts = entry
            if now - ts > SUMMARY_TTL_SECONDS:
                del WorkingMemory._running_summaries[session_id]
                return ""
            return text

    @staticmethod
    def _set_running_summary(session_id: str, text: str) -> None:
        """P1修复: 写入会话摘要并记录时间戳(配合 TTL 使用)。"""
        with WorkingMemory._lock:
            WorkingMemory._running_summaries[session_id] = (text, time.time())


class EpisodicMemory:

    _initialized = False
    _vec_initialized = False
    _lock = threading.Lock()

    @staticmethod
    def _ensure_vec_table():
        """P1修复: 改用 BaseMemoryStore.db_conn() 上下文管理器,而非直接访问
        database._get_conn() 私有方法,统一连接管理,避免连接泄漏与扩展加载不一致。

        注: sqlite-vec 扩展需在 create virtual table 前临时加载,因此包裹在
        db_conn() 内显式 enable_load_extension 并在使用后关闭。
        """
        if EpisodicMemory._vec_initialized:
            return
        try:
            with BaseMemoryStore.db_conn() as conn:
                try:
                    import sqlite_vec
                    conn.enable_load_extension(True)
                    sqlite_vec.load(conn)
                    conn.enable_load_extension(False)
                except ImportError:
                    pass
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS episodic_memory_vec (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        query TEXT,
                        response_summary TEXT,
                        intent TEXT,
                        embedding BLOB,
                        created_at REAL NOT NULL
                    )""",
                )
                try:
                    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS vec_episodic USING vec0(episode_embedding float[768])")
                except Exception as e:
                    logger.warning(f"vec0 not available for episodic memory: {e}")
                conn.commit()
                EpisodicMemory._vec_initialized = True
        except Exception as e:
            logger.warning(f"Failed to ensure episodic_memory_vec table: {e}")

    @staticmethod
    def store_episode(user_id: str, session_id: str, query: str, response_summary: str, intent: str):
        try:
            with BaseMemoryStore.db_conn() as conn:
                if not EpisodicMemory._initialized:
                    conn.execute(
                        """CREATE TABLE IF NOT EXISTS episodic_memory (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id TEXT NOT NULL,
                            session_id TEXT NOT NULL,
                            query TEXT,
                            response_summary TEXT,
                            intent TEXT,
                            created_at REAL NOT NULL
                        )""",
                    )
                    EpisodicMemory._initialized = True
                conn.execute(
                    "INSERT INTO episodic_memory (user_id, session_id, query, response_summary, intent, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, session_id, query[:500], response_summary[:500], intent, time.time()),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to store episode: {e}")

        try:
            EpisodicMemory._ensure_vec_table()
            embedding = None
            try:
                from utils.embedding import get_embeddings
                embedding = get_embeddings(query[:500])
            except Exception as emb_err:
                logger.warning(f"Failed to compute episode embedding: {emb_err}")

            if embedding:
                with BaseMemoryStore.db_conn() as conn:
                    emb_bytes = struct.pack(f"{len(embedding)}f", *embedding)
                    cursor = conn.execute(
                        "INSERT INTO episodic_memory_vec (user_id, session_id, query, response_summary, intent, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (user_id, session_id, query[:500], response_summary[:500], intent, emb_bytes, time.time()),
                    )
                    rowid = cursor.lastrowid
                    try:
                        conn.execute(
                            "INSERT INTO vec_episodic(rowid, episode_embedding) VALUES (?, ?)",
                            (rowid, emb_bytes),
                        )
                    except Exception:
                        pass
                    conn.commit()
        except Exception as e:
            logger.warning(f"Failed to store episode vector: {e}")

    @staticmethod
    def get_similar_episodes(user_id: str, query: str, top_k: int = 3, intent: str = "") -> list[dict]:
        try:
            EpisodicMemory._ensure_vec_table()
            query_embedding = None
            try:
                from utils.embedding import get_embeddings
                query_embedding = get_embeddings(query[:500])
            except Exception as emb_err:
                logger.warning(f"Failed to compute query embedding: {emb_err}")

            if query_embedding:
                try:
                    with BaseMemoryStore.db_conn() as conn:
                        emb_bytes = struct.pack(f"{len(query_embedding)}f", *query_embedding)
                        cursor = conn.execute(
                            "SELECT rowid, distance FROM vec_episodic WHERE episode_embedding MATCH ? ORDER BY distance LIMIT ?",
                            (emb_bytes, top_k * 5),
                        )
                        vec_results = cursor.fetchall()
                        if vec_results:
                            scored = []
                            now = time.time()
                            for rowid, distance in vec_results:
                                extra_filter = "AND intent = ?" if intent else ""
                                params = [rowid, user_id] + ([intent] if intent else [])
                                cursor = conn.execute(
                                    f"SELECT query, response_summary, intent, created_at FROM episodic_memory_vec WHERE id = ? AND user_id = ? {extra_filter}",
                                    params,
                                )
                                r = cursor.fetchone()
                                if r:
                                    days_ago = (now - r[3]) / 86400 if r[3] else 0
                                    time_decay = 0.5 ** (days_ago / 30)
                                    similarity = (1 - distance) * time_decay
                                    scored.append({
                                        "query": r[0],
                                        "response_summary": r[1],
                                        "intent": r[2],
                                        "created_at": r[3],
                                        "similarity": similarity,
                                    })
                                if len(scored) >= top_k:
                                    break
                            if not scored and intent:
                                cursor = conn.execute(
                                    "SELECT rowid, distance FROM vec_episodic WHERE episode_embedding MATCH ? ORDER BY distance LIMIT ?",
                                    (emb_bytes, top_k * 5),
                                )
                                vec_results = cursor.fetchall()
                                for rowid, distance in vec_results:
                                    cursor = conn.execute(
                                        "SELECT query, response_summary, intent, created_at FROM episodic_memory_vec WHERE id = ? AND user_id = ?",
                                        (rowid, user_id),
                                    )
                                    r = cursor.fetchone()
                                    if r:
                                        days_ago = (now - r[3]) / 86400 if r[3] else 0
                                        time_decay = 0.5 ** (days_ago / 30)
                                        similarity = (1 - distance) * time_decay
                                        scored.append({
                                            "query": r[0],
                                            "response_summary": r[1],
                                            "intent": r[2],
                                            "created_at": r[3],
                                            "similarity": similarity,
                                        })
                                    if len(scored) >= top_k:
                                        break
                            if scored:
                                scored.sort(key=lambda x: x["similarity"], reverse=True)
                                return scored[:top_k]
                except Exception as e:
                    logger.warning(f"vec0 search failed, falling back to brute-force: {e}")

                try:
                    with BaseMemoryStore.db_conn() as conn:
                        if intent:
                            cursor = conn.execute(
                                "SELECT query, response_summary, intent, created_at, embedding FROM episodic_memory_vec WHERE user_id = ? AND intent = ?",
                                (user_id, intent),
                            )
                        else:
                            cursor = conn.execute(
                                "SELECT query, response_summary, intent, created_at, embedding FROM episodic_memory_vec WHERE user_id = ?",
                                (user_id,),
                            )
                        rows = cursor.fetchall()
                        if rows:
                            now = time.time()
                            scored = []
                            for r in rows:
                                try:
                                    emb = list(struct.unpack(f"{len(r[4]) // 4}f", r[4]))
                                    sim = _cosine_similarity(query_embedding, emb)
                                    days_ago = (now - r[3]) / 86400 if r[3] else 0
                                    time_decay = 0.5 ** (days_ago / 30)
                                    scored.append({
                                        "query": r[0],
                                        "response_summary": r[1],
                                        "intent": r[2],
                                        "created_at": r[3],
                                        "similarity": sim * time_decay,
                                    })
                                except struct.error:
                                    continue
                            scored.sort(key=lambda x: x["similarity"], reverse=True)
                            return scored[:top_k]
                except Exception as e:
                    logger.warning(f"Brute-force vector search failed: {e}")
        except Exception as e:
            logger.warning(f"Vector search failed, falling back to time-based: {e}")

        try:
            with BaseMemoryStore.db_conn() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS episodic_memory (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        query TEXT,
                        response_summary TEXT,
                        intent TEXT,
                        created_at REAL NOT NULL
                    )""",
                )
                cursor = conn.execute(
                    "SELECT query, response_summary, intent, created_at FROM episodic_memory WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, top_k),
                )
                rows = cursor.fetchall()
                return [
                    {"query": r[0], "response_summary": r[1], "intent": r[2], "created_at": r[3]}
                    for r in rows
                ]
        except Exception as e:
            logger.warning(f"Failed to get episodes: {e}")
            return []


class SemanticMemory(BaseMemoryStore):
    """Q1: 继承 BaseMemoryStore,消除 _get_conn / ensure_table 重复代码。

    注意:此类有两个表(user_profiles + entity_memory),用 TABLES_SQL 列表 + _migrate 钩子。
    保留 ensure_tables() 方法名作为向后兼容别名。
    """

    _table_name = "semantic_memory"

    PROFILE_TABLE_SQL = """CREATE TABLE IF NOT EXISTS user_profiles (
        user_id TEXT PRIMARY KEY,
        preferred_platforms TEXT DEFAULT '[]',
        categories TEXT DEFAULT '[]',
        budget_range TEXT DEFAULT '',
        language TEXT DEFAULT 'zh',
        interaction_count INTEGER DEFAULT 0,
        last_interaction_at REAL DEFAULT 0,
        profile_json TEXT DEFAULT '{}',
        behavior_patterns TEXT DEFAULT '{}',
        preference_evolution TEXT DEFAULT '[]',
        frequent_intents TEXT DEFAULT '[]',
        avg_session_length REAL DEFAULT 0,
        total_sessions INTEGER DEFAULT 0,
        created_at REAL NOT NULL
    )"""

    ENTITY_TABLE_SQL = """CREATE TABLE IF NOT EXISTS entity_memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        entity_name TEXT,
        summary TEXT,
        tags TEXT DEFAULT '[]',
        last_referenced_at REAL NOT NULL,
        reference_count INTEGER DEFAULT 1
    )"""

    # Q1: 基类 ensure_table() 使用的别名(指向已有 SQL 常量)
    TABLE_SQL = PROFILE_TABLE_SQL
    TABLES_SQL = [ENTITY_TABLE_SQL]

    @classmethod
    def _migrate(cls, conn):
        """Q1: 表结构迁移钩子 —— 添加新增列(幂等,列已存在则忽略)。"""
        for col, default in [
            ("behavior_patterns", "'{}'"),
            ("preference_evolution", "'[]'"),
            ("frequent_intents", "'[]'"),
            ("avg_session_length", "0"),
            ("total_sessions", "0"),
        ]:
            try:
                conn.execute(f"ALTER TABLE user_profiles ADD COLUMN {col} TEXT DEFAULT {default}")
            except Exception:
                pass

    @staticmethod
    def ensure_tables():
        """向后兼容别名:委托给基类 ensure_table(用 double-checked locking + get_connection)。"""
        SemanticMemory.ensure_table()

    @staticmethod
    def get_user_profile(user_id: str) -> dict:
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                cursor = conn.execute(
                    "SELECT preferred_platforms, categories, budget_range, language, interaction_count, profile_json, behavior_patterns, frequent_intents, avg_session_length, total_sessions FROM user_profiles WHERE user_id = ?",
                    (user_id,),
                )
                row = cursor.fetchone()
                if row:
                    profile = json.loads(row[5] or "{}")
                    profile.update({
                        "preferred_platforms": json.loads(row[0] or "[]"),
                        "categories": json.loads(row[1] or "[]"),
                        "budget_range": row[2] or "",
                        "language": row[3] or "zh",
                        "interaction_count": row[4] or 0,
                        "behavior_patterns": json.loads(row[6] or "{}"),
                        "frequent_intents": json.loads(row[7] or "[]"),
                        "avg_session_length": row[8] or 0,
                        "total_sessions": row[9] or 0,
                    })
                    return profile
                return {"language": "zh", "interaction_count": 0, "behavior_patterns": {}, "frequent_intents": [], "avg_session_length": 0, "total_sessions": 0}
        except Exception as e:
            logger.warning(f"Failed to get user profile: {e}")
            return {"language": "zh", "interaction_count": 0, "behavior_patterns": {}, "frequent_intents": [], "avg_session_length": 0, "total_sessions": 0}

    @staticmethod
    def update_from_interaction(user_id: str, user_message: str, intent: str):
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                existing = conn.execute(
                    "SELECT interaction_count, profile_json, frequent_intents, total_sessions, avg_session_length, last_interaction_at, behavior_patterns, preferred_platforms, categories, budget_range, language, preference_evolution FROM user_profiles WHERE user_id = ?",
                    (user_id,),
                ).fetchone()

                if existing:
                    count = existing[0] + 1
                    profile = json.loads(existing[1] or "{}")
                    frequent_intents = json.loads(existing[2] or "[]")
                    total_sessions = existing[3] or 0
                    avg_session_length = existing[4] or 0
                    last_interaction_at = existing[5] or 0
                    behavior_patterns = json.loads(existing[6] or "{}")
                    preferred_platforms = existing[7] or "[]"
                    categories = existing[8] or "[]"
                    budget_range = existing[9] or ""
                    language = existing[10] or "zh"
                    preference_evolution = existing[11] or "[]"
                else:
                    count = 1
                    profile = {}
                    frequent_intents = []
                    total_sessions = 1
                    avg_session_length = 0
                    last_interaction_at = 0
                    behavior_patterns = {}
                    preferred_platforms = "[]"
                    categories = "[]"
                    budget_range = ""
                    language = "zh"
                    preference_evolution = "[]"

                profile["last_intent"] = intent
                profile["last_interaction_preview"] = user_message[:100]

                intent_counts = {}
                for item in frequent_intents:
                    intent_counts[item.get("intent", "")] = item.get("count", 0)
                intent_counts[intent] = intent_counts.get(intent, 0) + 1
                frequent_intents = [
                    {"intent": k, "count": v} for k, v in sorted(intent_counts.items(), key=lambda x: x[1], reverse=True)
                ][:10]

                now = time.time()
                if existing and last_interaction_at > 0:
                    gap = now - last_interaction_at
                    if gap > 1800:
                        total_sessions += 1
                        if total_sessions > 0:
                            avg_session_length = avg_session_length * ((total_sessions - 1) / total_sessions) + min(gap, 7200) / total_sessions
                elif not existing:
                    total_sessions = 1

                lt = time.localtime()
                day_name = time.strftime("%A", lt)
                hour = lt.tm_hour
                time_key = f"{day_name}_{hour}"
                if time_key not in behavior_patterns:
                    behavior_patterns[time_key] = []
                patterns = behavior_patterns[time_key]
                pattern_entry = {"intent": intent, "preview": user_message[:50]}
                if not any(p.get("intent") == intent for p in patterns):
                    patterns.append(pattern_entry)
                    if len(patterns) > 20:
                        behavior_patterns[time_key] = patterns[-20:]

                conn.execute(
                    """INSERT OR REPLACE INTO user_profiles
                       (user_id, preferred_platforms, categories, budget_range, language,
                        interaction_count, last_interaction_at, profile_json,
                        behavior_patterns, preference_evolution, frequent_intents,
                        avg_session_length, total_sessions, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (user_id, preferred_platforms, categories, budget_range, language,
                     count, now, json.dumps(profile, ensure_ascii=False),
                     json.dumps(behavior_patterns, ensure_ascii=False),
                     preference_evolution,
                     json.dumps(frequent_intents, ensure_ascii=False),
                     avg_session_length, total_sessions, time.time()),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to update user profile: {e}")

    @staticmethod
    def get_preference_evolution(user_id: str, limit: int = 10) -> list[dict]:
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                cursor = conn.execute(
                    "SELECT preference_evolution FROM user_profiles WHERE user_id = ?",
                    (user_id,),
                )
                row = cursor.fetchone()
                if row:
                    evolution = json.loads(row[0] or "[]")
                    return evolution[-limit:]
                return []
        except Exception as e:
            logger.warning(f"Failed to get preference evolution: {e}")
            return []

    @staticmethod
    def update_preference_evolution(user_id: str, change_type: str, change_detail: str):
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                cursor = conn.execute(
                    "SELECT preference_evolution FROM user_profiles WHERE user_id = ?",
                    (user_id,),
                )
                row = cursor.fetchone()
                evolution = json.loads(row[0] or "[]") if row else []
                evolution.append({
                    "change_type": change_type,
                    "change_detail": change_detail,
                    "timestamp": time.time(),
                })
                if len(evolution) > 100:
                    evolution = evolution[-100:]
                conn.execute(
                    "UPDATE user_profiles SET preference_evolution = ? WHERE user_id = ?",
                    (json.dumps(evolution, ensure_ascii=False), user_id),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to update preference evolution: {e}")

    @staticmethod
    def remember_entity(user_id: str, entity_type: str, entity_id: str,
                        entity_name: str, summary: str = "", tags: list[str] = None):
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                existing = conn.execute(
                    "SELECT id, reference_count FROM entity_memory WHERE user_id = ? AND entity_type = ? AND entity_id = ?",
                    (user_id, entity_type, entity_id),
                ).fetchone()

                if existing:
                    conn.execute(
                        "UPDATE entity_memory SET summary = ?, last_referenced_at = ?, reference_count = ? WHERE id = ?",
                        (summary[:500], time.time(), existing[1] + 1, existing[0]),
                    )
                else:
                    conn.execute(
                        "INSERT INTO entity_memory (user_id, entity_type, entity_id, entity_name, summary, tags, last_referenced_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (user_id, entity_type, entity_id, entity_name, summary[:500], json.dumps(tags or []), time.time()),
                    )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to remember entity: {e}")

    @staticmethod
    def get_relevant_entities(user_id: str, entity_type: str = None, top_k: int = 5) -> list[dict]:
        SemanticMemory.ensure_tables()
        try:
            with SemanticMemory.db_conn() as conn:
                if entity_type:
                    cursor = conn.execute(
                        "SELECT entity_type, entity_id, entity_name, summary, reference_count FROM entity_memory WHERE user_id = ? AND entity_type = ? ORDER BY last_referenced_at DESC LIMIT ?",
                        (user_id, entity_type, top_k),
                    )
                else:
                    cursor = conn.execute(
                        "SELECT entity_type, entity_id, entity_name, summary, reference_count FROM entity_memory WHERE user_id = ? ORDER BY last_referenced_at DESC LIMIT ?",
                        (user_id, top_k),
                    )
                return [
                    {"entity_type": r[0], "entity_id": r[1], "entity_name": r[2],
                     "summary": r[3], "reference_count": r[4]}
                    for r in cursor.fetchall()
                ]
        except Exception as e:
            logger.warning(f"Failed to get entities: {e}")
            return []


class ProceduralMemory(BaseMemoryStore):
    """Q1: 继承 BaseMemoryStore,消除 _get_conn / ensure_table 重复代码。"""

    _table_name = "procedural_memory"
    TABLE_SQL = """CREATE TABLE IF NOT EXISTS procedural_memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_name TEXT NOT NULL,
        task_type TEXT NOT NULL,
        approach TEXT,
        success INTEGER DEFAULT 1,
        result_summary TEXT,
        created_at REAL NOT NULL
    )"""

    @staticmethod
    def record_approach(agent_name: str, task_type: str, approach: str,
                        success: bool = True, result_summary: str = ""):
        ProceduralMemory.ensure_table()
        # Q1: 用基类 db_conn() 替代 database._get_conn()
        try:
            with ProceduralMemory.db_conn() as conn:
                conn.execute(
                    "INSERT INTO procedural_memory (agent_name, task_type, approach, success, result_summary, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (agent_name, task_type, approach[:500], 1 if success else 0, result_summary[:500], time.time()),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to record approach: {e}")

    @staticmethod
    def get_best_approaches(agent_name: str, task_type: str = None, top_k: int = 3,
                            intent: str = None) -> list[dict]:
        """检索该 Agent / 意图的成功做法(best_approaches)。

        检索键兼容两种写入来源:
        - 显式反馈: agent_name = 真实 agent 实例名(如 day_trade_agent)
        - 隐式学习: agent_name = 意图名(如 day_trade)
        故用 (agent_name = ? OR agent_name = ?) 同时命中两者。
        """
        ProceduralMemory.ensure_table()
        try:
            with ProceduralMemory.db_conn() as conn:
                # 双键:真实 agent 名与意图名任一匹配即可
                key_a = agent_name
                key_b = intent or agent_name
                if task_type:
                    cursor = conn.execute(
                        "SELECT approach, result_summary, success FROM procedural_memory WHERE (agent_name = ? OR agent_name = ?) AND task_type = ? AND success = 1 ORDER BY created_at DESC LIMIT ?",
                        (key_a, key_b, task_type, top_k),
                    )
                else:
                    cursor = conn.execute(
                        "SELECT approach, result_summary, success, task_type FROM procedural_memory WHERE (agent_name = ? OR agent_name = ?) AND success = 1 ORDER BY created_at DESC LIMIT ?",
                        (key_a, key_b, top_k),
                    )
                return [
                    {"approach": r[0], "result_summary": r[1], "success": bool(r[2])}
                    for r in cursor.fetchall()
                ]
        except Exception as e:
            logger.warning(f"Failed to get best approaches: {e}")
            return []

    @staticmethod
    def record_feedback(session_id: str, user_id: str, agent_name: str, intent: str,
                        user_input: str, agent_summary: str, feedback_type: str,
                        comment: str = "") -> bool:
        """N1: 记录用户对 Agent 回复的反馈,并回流到 ProceduralMemory。

        Args:
            feedback_type: thumbs_up / thumbs_down / adopted / rejected
            comment: 用户可选的文字说明

        回流策略:
        - thumbs_up / adopted → ProceduralMemory.record_approach(success=True)
        - thumbs_down / rejected → ProceduralMemory.record_approach(success=False)
        """
        try:
            # Q1: 用基类 db_conn() 替代 database._get_conn()
            with ProceduralMemory.db_conn() as conn:
                # 1. 写入 agent_feedback 表
                conn.execute(
                    """INSERT INTO agent_feedback
                       (session_id, user_id, agent_name, intent, user_input, agent_summary, feedback_type, comment, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (session_id, user_id, agent_name, intent,
                     (user_input or "")[:500], (agent_summary or "")[:2000],
                     feedback_type, (comment or "")[:500], time.time()),
                )
                conn.commit()

            # 2. 回流到 ProceduralMemory(根据反馈类型决定 success)
            success = feedback_type in ("thumbs_up", "adopted")
            task_type = intent or "general"
            approach = f"[用户反馈:{feedback_type}] {agent_summary[:300]}"
            result_summary = comment if comment else f"用户{'满意' if success else '不满意'}该回复"
            ProceduralMemory.record_approach(
                agent_name=agent_name, task_type=task_type,
                approach=approach, success=success, result_summary=result_summary,
            )

            logger.info(f"[N1] Feedback recorded: agent={agent_name} type={feedback_type} success={success}")
            return True
        except Exception as e:
            logger.warning(f"[N1] Failed to record feedback: {e}")
            return False

    @staticmethod
    def get_negative_examples(agent_name: str, task_type: str = None, top_k: int = 3) -> list[dict]:
        """N1: 获取该 Agent 的负反馈案例(用户不满意的回复),用于注入 prompt 作为"反例"。

        Agent 在生成回复时可参考这些反例,避免重复犯错。
        检索键兼容两种来源(真实 agent 名 / 隐式学习用的意图名)。
        """
        try:
            # Q1: 用基类 db_conn() 替代 database._get_conn()
            with ProceduralMemory.db_conn() as conn:
                key_a = agent_name
                key_b = task_type or agent_name
                if task_type:
                    cursor = conn.execute(
                        """SELECT user_input, agent_summary, comment FROM agent_feedback
                           WHERE (agent_name = ? OR agent_name = ?) AND intent = ? AND feedback_type IN ('thumbs_down', 'rejected')
                           ORDER BY created_at DESC LIMIT ?""",
                        (key_a, key_b, task_type, top_k),
                    )
                else:
                    cursor = conn.execute(
                        """SELECT user_input, agent_summary, comment FROM agent_feedback
                           WHERE (agent_name = ? OR agent_name = ?) AND feedback_type IN ('thumbs_down', 'rejected')
                           ORDER BY created_at DESC LIMIT ?""",
                        (key_a, key_b, top_k),
                    )
                return [
                    {"user_input": r[0], "agent_summary": r[1], "comment": r[2]}
                    for r in cursor.fetchall()
                ]
        except Exception as e:
            logger.warning(f"[N1] Failed to get negative examples: {e}")
            return []

    @staticmethod
    async def aggregate_feedback_for_improvement(agent_name: str, days: int = 7) -> dict:
        """N1: 聚合指定 Agent 近 N 天的反馈,用 LLM 生成"改进建议"。

        计划中规定:"每周用 LLM 聚合反馈,生成该 Agent 的"改进建议"并更新 soul prompt"。
        本方法负责"聚合 + 生成建议"两个步骤,返回结构化结果;
        是否更新 soul prompt 由调用方(scheduler/管理员审批)决定,避免自动改写带来漂移。

        返回:
            {
                "agent_name": str,
                "window_days": int,
                "positive_count": int,
                "negative_count": int,
                "negative_samples": list[dict],
                "improvement_suggestions": str,  # LLM 给出的具体改进建议
                "generated_at": float,
            }
        """
        try:
            import time as _time
            cutoff = _time.time() - days * 86400
            # Q1: 用基类 db_conn() 替代 database._get_conn()
            with ProceduralMemory.db_conn() as conn:
                cursor = conn.execute(
                    """SELECT user_input, agent_summary, comment, feedback_type
                       FROM agent_feedback
                       WHERE agent_name = ? AND created_at >= ?
                       ORDER BY created_at DESC LIMIT 50""",
                    (agent_name, cutoff),
                )
                rows = cursor.fetchall()

            positive = sum(1 for r in rows if r[3] in ("thumbs_up", "adopted"))
            negative = sum(1 for r in rows if r[3] in ("thumbs_down", "rejected"))
            negative_samples = [
                {"user_input": r[0], "agent_summary": r[1], "comment": r[2]}
                for r in rows if r[3] in ("thumbs_down", "rejected")
            ][:10]

            if not rows:
                return {
                    "agent_name": agent_name,
                    "window_days": days,
                    "positive_count": 0,
                    "negative_count": 0,
                    "negative_samples": [],
                    "improvement_suggestions": "近期内无反馈数据,暂无改进建议。",
                    "generated_at": _time.time(),
                }

            # 构造 LLM 输入:正例简单计数,反例详细列出
            cases_text = []
            for i, s in enumerate(negative_samples, 1):
                q = (s.get("user_input") or "")[:120]
                a = (s.get("agent_summary") or "")[:200]
                c = (s.get("comment") or "").strip()
                cases_text.append(f"反例{i}: 用户问「{q}」 → Agent 回复「{a}」" + (f"(反馈: {c})" if c else ""))
            cases_block = "\n".join(cases_text) if cases_text else "(无负反馈)"

            prompt = (
                f"你是 Agent 调优专家。下面是 Agent「{agent_name}」近 {days} 天的反馈数据:\n"
                f"- 正反馈(点赞/采纳)数: {positive}\n"
                f"- 负反馈(点踩/拒绝)数: {negative}\n\n"
                f"以下是被用户标记为不满意的回复案例:\n{cases_block}\n\n"
                f"请基于这些反例,给出 3-5 条具体、可执行的改进建议,聚焦于:\n"
                f"1. 回复内容应该避免什么(语气/格式/信息缺失)\n"
                f"2. 回复内容应该补充什么(关键信息/澄清问题/下一步行动)\n"
                f"3. 是否存在系统性问题(如对某类问题处理不当)\n"
                f"用简洁的中文输出,每条建议一行,以 - 开头。"
            )

            suggestions = ""
            try:
                from utils.llm_client import get_llm_no_stream
                from langchain_core.messages import HumanMessage, SystemMessage
                from utils.llm_executor import run_llm
                llm = get_llm_no_stream()
                # P0修复: LLM 同步调用放入专用线程池
                resp = await run_llm(llm.invoke, [
                    SystemMessage(content="你是 Agent 调优专家,擅长从用户反馈中提炼可执行改进建议。"),
                    HumanMessage(content=prompt),
                ])
                suggestions = resp.content.strip()
            except Exception as llm_err:
                logger.warning(f"[N1] LLM aggregation failed: {llm_err}")
                suggestions = "(LLM 聚合失败,请查看 negative_samples 自行分析)"

            return {
                "agent_name": agent_name,
                "window_days": days,
                "positive_count": positive,
                "negative_count": negative,
                "negative_samples": negative_samples,
                "improvement_suggestions": suggestions,
                "generated_at": _time.time(),
            }
        except Exception as e:
            logger.warning(f"[N1] aggregate_feedback_for_improvement failed: {e}")
            return {
                "agent_name": agent_name,
                "window_days": days,
                "positive_count": 0,
                "negative_count": 0,
                "negative_samples": [],
                "improvement_suggestions": f"聚合失败: {e}",
                "generated_at": time.time(),
            }


@dataclass
class MemoryStats:
    working_memory_messages: int = 0
    episodic_memory_count: int = 0
    episodic_vec_count: int = 0
    user_profile_count: int = 0
    entity_memory_count: int = 0
    procedural_memory_count: int = 0
    session_handoff_count: int = 0


class MemoryConsolidator:

    @staticmethod
    def consolidate_working_to_episodic(user_id: str, session_id: str):
        try:
            summary = WorkingMemory._get_running_summary(session_id)
            if not summary:
                return 0

            history = vector_store.get_chat_history(session_id, limit=5)
            if not history:
                return 0

            last_user_msg = ""
            last_ai_msg = ""
            for h in reversed(history):
                if h["role"] == "user" and not last_user_msg:
                    last_user_msg = h["content"][:200]
                elif h["role"] == "assistant" and not last_ai_msg:
                    last_ai_msg = h["content"][:500]
                if last_user_msg and last_ai_msg:
                    break

            if not last_user_msg:
                return 0

            EpisodicMemory.store_episode(
                user_id, session_id, last_user_msg,
                last_ai_msg or summary[:500],
                "session_consolidation"
            )

            with WorkingMemory._lock:
                if session_id in WorkingMemory._running_summaries:
                    del WorkingMemory._running_summaries[session_id]

            logger.info(f"Consolidated working memory to episodic for session {session_id}")
            return 1
        except Exception as e:
            logger.warning(f"Failed to consolidate working to episodic: {e}")
            return 0

    @staticmethod
    def consolidate_episodic_to_semantic(user_id: str):
        try:
            with BaseMemoryStore.db_conn() as conn:
                cutoff = time.time() - 7 * 86400
                cursor = conn.execute(
                    "SELECT intent, COUNT(*) as cnt FROM episodic_memory WHERE user_id = ? AND created_at > ? GROUP BY intent ORDER BY cnt DESC LIMIT 10",
                    (user_id, cutoff),
                )
                intent_counts = {r[0]: r[1] for r in cursor.fetchall()}

                if not intent_counts:
                    return 0

                profile = SemanticMemory.get_user_profile(user_id)
                current_intents = profile.get("frequent_intents", [])
                # current_intents 可能是字典列表（如 [{"intent": "xxx", "count": 5}]），统一提取 intent 名称
                current_intent_names = [
                    item["intent"] if isinstance(item, dict) else item
                    for item in current_intents
                ]

                updated_intents = list(set(current_intent_names + list(intent_counts.keys())))
                updated_intents = [i for i in updated_intents if i and i != "consolidation" and i != "session_consolidation"]

                if updated_intents:
                    conn.execute(
                        "UPDATE user_profiles SET frequent_intents = ? WHERE user_id = ?",
                        (json.dumps(updated_intents[:20]), user_id),
                    )
                    conn.commit()

                logger.info(f"Consolidated episodic to semantic for user {user_id}, intents: {updated_intents[:5]}")
                return len(intent_counts)
        except Exception as e:
            logger.warning(f"Failed to consolidate episodic to semantic: {e}")
            return 0

    @staticmethod
    def consolidate_user_memories(user_id: str):
        try:
            with BaseMemoryStore.db_conn() as conn:
                cutoff = time.time() - 30 * 86400
                cursor = conn.execute(
                    "SELECT id, query, response_summary, intent, created_at FROM episodic_memory WHERE user_id = ? AND created_at < ?",
                    (user_id, cutoff),
                )
                old_episodes = cursor.fetchall()
                if not old_episodes:
                    return 0

                text_parts = []
                ids = []
                for ep in old_episodes:
                    text_parts.append(f"查询: {ep[1]}\n摘要: {ep[2]}\n意图: {ep[3]}")
                    ids.append(ep[0])

                full_text = "\n---\n".join(text_parts)
                summary = ""
                try:
                    from utils.llm_client import get_llm_no_stream
                    from langchain_core.messages import HumanMessage, SystemMessage
                    llm = get_llm_no_stream()
                    response = llm.invoke([
                        SystemMessage(content="请将以下多段对话记录压缩为简洁的摘要，保留关键信息、决策和偏好。"),
                        HumanMessage(content=full_text[:3000]),
                    ])
                    summary = response.content
                except Exception as e:
                    logger.warning(f"LLM summarization failed for consolidation: {e}")
                    summary = f"合并了{len(old_episodes)}条历史记录"

                conn.execute(
                    "INSERT INTO episodic_memory (user_id, session_id, query, response_summary, intent, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, "consolidated", "历史记忆合并", summary[:500], "consolidation", time.time()),
                )
                for ep_id in ids:
                    conn.execute("DELETE FROM episodic_memory WHERE id = ?", (ep_id,))

                try:
                    EpisodicMemory._ensure_vec_table()
                    cutoff_ts = cutoff
                    vec_cursor = conn.execute(
                        "SELECT id FROM episodic_memory_vec WHERE user_id = ? AND created_at < ?",
                        (user_id, cutoff_ts),
                    )
                    vec_ids = [r[0] for r in vec_cursor.fetchall()]
                    for vid in vec_ids:
                        conn.execute("DELETE FROM episodic_memory_vec WHERE id = ?", (vid,))
                        try:
                            conn.execute("DELETE FROM vec_episodic WHERE rowid = ?", (vid,))
                        except Exception:
                            pass
                except Exception:
                    pass

                conn.commit()
                logger.info(f"Consolidated {len(old_episodes)} old episodes for user {user_id}")
                return len(old_episodes)
        except Exception as e:
            logger.warning(f"Failed to consolidate user memories: {e}")
            return 0

    @staticmethod
    def consolidate_procedural_memories(top_n: int = 5):
        try:
            with BaseMemoryStore.db_conn() as conn:
                cursor = conn.execute(
                    "SELECT DISTINCT agent_name, task_type FROM procedural_memory",
                )
                groups = cursor.fetchall()
                archived = 0
                for agent_name, task_type in groups:
                    cursor = conn.execute(
                        "SELECT id FROM procedural_memory WHERE agent_name = ? AND task_type = ? AND success = 1 ORDER BY created_at DESC",
                        (agent_name, task_type),
                    )
                    success_ids = [r[0] for r in cursor.fetchall()]
                    if len(success_ids) > top_n:
                        keep = set(success_ids[:top_n])
                        for sid in success_ids:
                            if sid not in keep:
                                conn.execute("DELETE FROM procedural_memory WHERE id = ?", (sid,))
                                archived += 1
                conn.commit()
                logger.info(f"Consolidated procedural memories, archived {archived} entries")
                return archived
        except Exception as e:
            logger.warning(f"Failed to consolidate procedural memories: {e}")
            return 0

    @staticmethod
    def consolidate_implicit_learning(user_id: str = None) -> int:
        """隐式学习:从日常对话(无需用户显式点赞/点踩)自动提炼程序性记忆。

        解决"无人反馈常态下 best_approaches / negative_examples 为空、检索增强退化"的真缺口。
        - 成功信号(无紧随否定 + 有实质回复) → 提炼 best_approach 写入 procedural_memory
        - 不满意信号(用户紧接着表达否定) → 写入 agent_feedback + procedural_memory(success=0)

        写入用 agent_name = intent(与显式反馈用真实 agent 名并存),检索端已兼容双键。
        """
        from config.constants import (
            IMPLICIT_LEARNING_ENABLED, IMPLICIT_LEARNING_MAX_EPISODES,
            IMPLICIT_LEARNING_RECENT_DAYS, IMPLICIT_LEARNING_DEDUP,
        )
        if not IMPLICIT_LEARNING_ENABLED:
            return 0
        try:
            cutoff = time.time() - IMPLICIT_LEARNING_RECENT_DAYS * 86400
            with BaseMemoryStore.db_conn() as conn:
                if user_id:
                    cursor = conn.execute(
                        "SELECT id, user_id, session_id, query, response_summary, intent, created_at "
                        "FROM episodic_memory WHERE user_id = ? AND created_at > ? AND intent NOT IN ('consolidation', 'session_consolidation') "
                        "ORDER BY created_at DESC LIMIT ?",
                        (user_id, cutoff, IMPLICIT_LEARNING_MAX_EPISODES),
                    )
                else:
                    cursor = conn.execute(
                        "SELECT id, user_id, session_id, query, response_summary, intent, created_at "
                        "FROM episodic_memory WHERE created_at > ? AND intent NOT IN ('consolidation', 'session_consolidation') "
                        "ORDER BY created_at DESC LIMIT ?",
                        (cutoff, IMPLICIT_LEARNING_MAX_EPISODES),
                    )
                episodes = cursor.fetchall()

                learned = 0
                for ep_id, ep_user, ep_session, query, summary, intent, created in episodes:
                    if not query or not summary or len(summary) < 20:
                        continue
                    intent = intent or "general"

                    # 去重:同 intent 已有 best_approach 则跳过(控制冗余)
                    if IMPLICIT_LEARNING_DEDUP:
                        dup = conn.execute(
                            "SELECT 1 FROM procedural_memory WHERE agent_name = ? AND task_type = ? AND success = 1 LIMIT 1",
                            (intent, intent),
                        ).fetchone()
                        if dup:
                            continue

                    # 不满意信号:该 episode 之后同一 session 是否有用户否定表达
                    # (episodic_memory_vec 的 query 列即用户消息原文)
                    negative_signal = False
                    try:
                        neg_cursor = conn.execute(
                            "SELECT query FROM episodic_memory_vec WHERE session_id = ? AND created_at > ? ORDER BY created_at ASC LIMIT 5",
                            (ep_session, created),
                        )
                        for (content,) in neg_cursor.fetchall():
                            if content and any(k in content for k in ("不对", "错了", "重新", "不是", "不满意", "wrong", "incorrect", "retry")):
                                negative_signal = True
                                break
                    except Exception:
                        negative_signal = False

                    try:
                        from utils.llm_client import get_llm_no_stream
                        from langchain_core.messages import HumanMessage, SystemMessage
                        llm = get_llm_no_stream()
                        if negative_signal:
                            prompt = (
                                f"用户对该回复不满意。请提炼一条简短的反例教训(≤80字),"
                                f"说明这类问题应避免的做法。\n用户问题: {query}\n助手回复: {summary}"
                            )
                        else:
                            prompt = (
                                f"请从以下成功回复中提炼一条可复用的做法要点(≤80字),"
                                f"供未来类似问题参考。\n用户问题: {query}\n助手回复: {summary}"
                            )
                        resp = llm.invoke([
                            SystemMessage(content="你是跨境电商助手的记忆提炼器,输出简洁、可操作。"),
                            HumanMessage(content=prompt[:1500]),
                        ])
                        distilled = (resp.content or "").strip()
                    except Exception as e:
                        logger.warning(f"[ImplicitLearning] LLM distill failed: {e}")
                        continue

                    if not distilled:
                        continue

                    if negative_signal:
                        # 写入负反馈反例
                        conn.execute(
                            """INSERT INTO agent_feedback
                               (session_id, user_id, agent_name, intent, user_input, agent_summary, feedback_type, comment, created_at)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (ep_session, ep_user, intent, intent,
                             (query or "")[:500], (summary or "")[:2000],
                             "thumbs_down", distilled[:500], time.time()),
                        )
                        ProceduralMemory.record_approach(
                            agent_name=intent, task_type=intent,
                            approach=f"[隐式反例] {distilled[:300]}", success=False,
                            result_summary="用户对该类回复表达了不满意",
                        )
                    else:
                        ProceduralMemory.record_approach(
                            agent_name=intent, task_type=intent,
                            approach=f"[隐式学习] {distilled[:300]}", success=True,
                            result_summary=f"来自成功对话: {query[:100]}",
                        )
                    learned += 1

                conn.commit()
                logger.info(f"[ImplicitLearning] distilled {learned} procedural memories (user={user_id})")
                return learned
        except Exception as e:
            logger.warning(f"[ImplicitLearning] failed: {e}")
            return 0

    @staticmethod
    def cleanup_expired_memories(days: int = 90):
        try:
            with BaseMemoryStore.db_conn() as conn:
                cutoff = time.time() - days * 86400
                cursor = conn.execute(
                    "DELETE FROM entity_memory WHERE last_referenced_at < ? AND reference_count <= 1",
                    (cutoff,),
                )
                removed_entities = cursor.rowcount
                cursor = conn.execute(
                    "DELETE FROM episodic_memory WHERE created_at < ?",
                    (cutoff,),
                )
                removed_episodes = cursor.rowcount
                try:
                    vec_cursor = conn.execute(
                        "SELECT id FROM episodic_memory_vec WHERE created_at < ?",
                        (cutoff,),
                    )
                    vec_ids = [r[0] for r in vec_cursor.fetchall()]
                    conn.execute(
                        "DELETE FROM episodic_memory_vec WHERE created_at < ?",
                        (cutoff,),
                    )
                    for vid in vec_ids:
                        try:
                            conn.execute("DELETE FROM vec_episodic WHERE rowid = ?", (vid,))
                        except Exception:
                            pass
                except Exception:
                    pass
                conn.commit()
                total = removed_entities + removed_episodes
                logger.info(f"Cleaned up {total} expired memories (entities: {removed_entities}, episodes: {removed_episodes})")
                return total
        except Exception as e:
            logger.warning(f"Failed to cleanup expired memories: {e}")
            return 0


class SessionHandoff(BaseMemoryStore):
    """Q1: 继承 BaseMemoryStore,消除 _get_conn / ensure_table 重复代码。"""

    _table_name = "session_handoff"
    TABLE_SQL = """CREATE TABLE IF NOT EXISTS session_handoff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        from_session_id TEXT NOT NULL,
        to_session_id TEXT,
        context_summary TEXT,
        key_decisions TEXT DEFAULT '[]',
        pending_tasks TEXT DEFAULT '[]',
        created_at REAL NOT NULL
    )"""

    @staticmethod
    def _ensure_table():
        """向后兼容别名:委托给基类 ensure_table。"""
        SessionHandoff.ensure_table()

    @staticmethod
    def create_session_handoff(user_id: str, from_session: str, to_session: str,
                               summary: str, decisions: list[str] = None,
                               pending_tasks: list[str] = None):
        SessionHandoff.ensure_table()
        # Q1: 用基类 db_conn() 替代 database._get_conn()(符合硬约束)
        with SessionHandoff.db_conn() as conn:
            conn.execute(
                "INSERT INTO session_handoff (user_id, from_session_id, to_session_id, context_summary, key_decisions, pending_tasks, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, from_session, to_session, summary,
                 json.dumps(decisions or [], ensure_ascii=False),
                 json.dumps(pending_tasks or [], ensure_ascii=False),
                 time.time()),
            )
            conn.commit()

    @staticmethod
    def get_session_handoff(user_id: str, session_id: str) -> Optional[dict]:
        SessionHandoff.ensure_table()
        with SessionHandoff.db_conn() as conn:
            cursor = conn.execute(
                "SELECT from_session_id, to_session_id, context_summary, key_decisions, pending_tasks, created_at FROM session_handoff WHERE user_id = ? AND to_session_id = ? ORDER BY created_at DESC LIMIT 1",
                (user_id, session_id),
            )
            row = cursor.fetchone()
        if row:
            return {
                "from_session_id": row[0],
                "to_session_id": row[1],
                "context_summary": row[2],
                "key_decisions": json.loads(row[3] or "[]"),
                "pending_tasks": json.loads(row[4] or "[]"),
                "created_at": row[5],
            }
        return None


class MemoryManager:

    def __init__(self):
        SemanticMemory.ensure_tables()
        ProceduralMemory.ensure_table()
        SessionHandoff._ensure_table()

    async def get_full_context(
        self, session_id: str, user_id: str, user_message: str,
        intent: str = "", agent_name: str = ""
    ) -> dict:
        # 遗留优化①: 以下均为同步 SQLite I/O,直接在 async 方法中调用会阻塞事件循环,
        # 统一通过 _run_sync 丢到 asyncio 默认线程池执行,避免拖慢并发吞吐。
        working = await _run_sync(WorkingMemory.get_context_messages, session_id)
        episodic = await _run_sync(
            EpisodicMemory.get_similar_episodes, user_id, user_message, 3
        )
        profile = await _run_sync(SemanticMemory.get_user_profile, user_id)
        entities = await _run_sync(SemanticMemory.get_relevant_entities, user_id, 5)
        approaches = (
            await _run_sync(ProceduralMemory.get_best_approaches, agent_name, None, 3, intent)
            if agent_name else []
        )
        # N1: 拉取该 Agent 的负反馈案例,作为"反例"注入 prompt
        negative_examples = (
            await _run_sync(
                ProceduralMemory.get_negative_examples, agent_name, intent, 3
            )
            if agent_name else []
        )
        handoff = await _run_sync(SessionHandoff.get_session_handoff, user_id, session_id)
        preference_evolution = await _run_sync(
            SemanticMemory.get_preference_evolution, user_id, 5
        )
        frequent_intents = profile.get("frequent_intents", [])

        # 写操作(非致命,失败不阻塞主流程)
        try:
            await _run_sync(SemanticMemory.update_from_interaction, user_id, user_message, intent)
        except Exception as e:
            logger.warning(f"[MemoryManager] update_from_interaction failed: {e}")

        result = {
            "working_memory": working,
            "episodic_memory": episodic,
            "user_profile": profile,
            "entities": entities,
            "best_approaches": approaches,
            "negative_examples": negative_examples,
        }

        if handoff:
            result["session_handoff"] = handoff
        if preference_evolution:
            result["preference_evolution"] = preference_evolution
        if frequent_intents:
            result["frequent_intents"] = frequent_intents

        return result

    @staticmethod
    def record_session_episode(user_id: str, session_id: str, query: str,
                                response: str, intent: str):
        EpisodicMemory.store_episode(user_id, session_id, query, response, intent)

    @staticmethod
    def remember_product(user_id: str, product_id: str, product_name: str, summary: str = ""):
        SemanticMemory.remember_entity(user_id, "product", product_id, product_name, summary)

    @staticmethod
    def remember_campaign(user_id: str, campaign_id: str, campaign_name: str, summary: str = ""):
        SemanticMemory.remember_entity(user_id, "campaign", campaign_id, campaign_name, summary)

    @staticmethod
    def record_approach(agent_name: str, task_type: str, approach: str, success: bool = True, result: str = ""):
        ProceduralMemory.record_approach(agent_name, task_type, approach, success, result)

    @staticmethod
    def create_session_handoff(user_id: str, from_session: str, to_session: str,
                                summary: str, decisions: list[str] = None,
                                pending_tasks: list[str] = None):
        SessionHandoff.create_session_handoff(user_id, from_session, to_session, summary, decisions, pending_tasks)

    def consolidate(self, user_id: str = None, session_id: str = None):
        total = 0
        if user_id and session_id:
            total += MemoryConsolidator.consolidate_working_to_episodic(user_id, session_id)
        if user_id:
            total += MemoryConsolidator.consolidate_episodic_to_semantic(user_id)
            total += MemoryConsolidator.consolidate_user_memories(user_id)
            total += MemoryConsolidator.consolidate_implicit_learning(user_id)
        total += MemoryConsolidator.consolidate_procedural_memories()
        total += MemoryConsolidator.cleanup_expired_memories()
        return total

    def get_stats(self) -> MemoryStats:
        stats = MemoryStats()
        try:
            with BaseMemoryStore.db_conn() as conn:
                try:
                    row = conn.execute("SELECT COUNT(*) FROM episodic_memory").fetchone()
                    stats.episodic_memory_count = row[0] if row else 0
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT COUNT(*) FROM episodic_memory_vec").fetchone()
                    stats.episodic_vec_count = row[0] if row else 0
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT COUNT(*) FROM user_profiles").fetchone()
                    stats.user_profile_count = row[0] if row else 0
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT COUNT(*) FROM entity_memory").fetchone()
                    stats.entity_memory_count = row[0] if row else 0
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT COUNT(*) FROM procedural_memory").fetchone()
                    stats.procedural_memory_count = row[0] if row else 0
                except Exception:
                    pass
                try:
                    row = conn.execute("SELECT COUNT(*) FROM session_handoff").fetchone()
                    stats.session_handoff_count = row[0] if row else 0
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"Failed to get memory stats: {e}")
        try:
            row = vector_store._get_conn().execute("SELECT COUNT(*) FROM chat_memory").fetchone()
            stats.working_memory_messages = row[0] if row else 0
        except Exception:
            pass
        return stats


memory_manager = MemoryManager()
