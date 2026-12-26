import hashlib
import struct
import time
from typing import Optional

from loguru import logger

from utils.embedding import get_embeddings
from models.database import database
from config.constants import (
    CACHEABLE_INTENTS, CACHE_ENHANCE_STEP, CACHE_USE_TIME_WINDOW,
)


INTENT_TTL_MAP = {
    "factual": 7200,
    "policy": 7200,
    "analytical": 1800,
    "creative": 0,
}

# 缓存键是否带时间窗。关闭后仅以 (intent, step, prompt) 命中,最大化热点命中率。
_USE_TIME_WINDOW = CACHE_USE_TIME_WINDOW

_CACHE_TABLE_SQL = """CREATE TABLE IF NOT EXISTS llm_response_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_hash TEXT NOT NULL,
    query_text TEXT NOT NULL,
    query_embedding BLOB NOT NULL,
    response_text TEXT NOT NULL,
    intent TEXT DEFAULT '',
    model_name TEXT DEFAULT '',
    step TEXT DEFAULT 'agent_exec',
    token_count INTEGER DEFAULT 0,
    similarity_threshold REAL NOT NULL,
    hit_count INTEGER DEFAULT 0,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
)"""

_CACHE_INDEX_SQL = "CREATE INDEX IF NOT EXISTS idx_llm_cache_query_hash ON llm_response_cache(query_hash)"
_CACHE_ADD_STEP_SQL = "ALTER TABLE llm_response_cache ADD COLUMN step TEXT DEFAULT 'agent_exec'"


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class LLMResponseCache:

    _initialized = False

    def __init__(self, similarity_threshold: float = 0.95, default_ttl: int = 3600):
        self.similarity_threshold = similarity_threshold
        self.default_ttl = default_ttl
        self._store_count = 0
        self._ensure_table()

    def _ensure_table(self):
        if LLMResponseCache._initialized:
            return
        try:
            conn = database._get_conn()
            conn.execute(_CACHE_TABLE_SQL)
            conn.execute(_CACHE_INDEX_SQL)
            # 兼容旧表:若不存在 step 列则补上
            try:
                conn.execute(_CACHE_ADD_STEP_SQL)
            except Exception:
                pass
            conn.commit()
            LLMResponseCache._initialized = True
            logger.info("LLM response cache table initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize LLM cache table: {e}")

    @staticmethod
    def _compute_hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _compute_embedding(text: str) -> list[float]:
        return get_embeddings(text[:500])

    def _resolve_ttl(self, intent: str, ttl: int = None) -> int:
        if ttl is not None:
            return ttl
        for key, val in INTENT_TTL_MAP.items():
            if key in intent.lower():
                return val
        return self.default_ttl

    def lookup(self, query: str, intent: str = "", model_name: str = "", step: str = "agent_exec") -> Optional[str]:
        try:
            query_embedding = self._compute_embedding(query)
            conn = database._get_conn()
            if intent and model_name:
                cursor = conn.execute(
                    "SELECT id, query_embedding, response_text, similarity_threshold, expires_at FROM llm_response_cache WHERE intent = ? AND model_name = ? AND step = ?",
                    (intent, model_name, step),
                )
            elif intent:
                cursor = conn.execute(
                    "SELECT id, query_embedding, response_text, similarity_threshold, expires_at FROM llm_response_cache WHERE intent = ? AND step = ?",
                    (intent, step),
                )
            elif model_name:
                cursor = conn.execute(
                    "SELECT id, query_embedding, response_text, similarity_threshold, expires_at FROM llm_response_cache WHERE model_name = ? AND step = ?",
                    (model_name, step),
                )
            else:
                cursor = conn.execute(
                    "SELECT id, query_embedding, response_text, similarity_threshold, expires_at FROM llm_response_cache WHERE step = ?",
                    (step,),
                )
            rows = cursor.fetchall()
            now = time.time()
            best_match = None
            best_sim = 0.0
            best_id = None
            for row in rows:
                row_id, emb_blob, response_text, sim_threshold, expires_at = row
                if expires_at > 0 and now >= expires_at:
                    continue
                try:
                    emb = list(struct.unpack(f"{len(query_embedding)}f", emb_blob))
                except struct.error:
                    continue
                sim = _cosine_similarity(query_embedding, emb)
                threshold = sim_threshold if sim_threshold else self.similarity_threshold
                if sim >= threshold and sim > best_sim:
                    best_sim = sim
                    best_match = response_text
                    best_id = row_id
            if best_match is not None and best_id is not None:
                conn.execute(
                    "UPDATE llm_response_cache SET hit_count = hit_count + 1 WHERE id = ?",
                    (best_id,),
                )
                conn.commit()
                logger.debug(f"LLM cache hit (similarity={best_sim:.4f})")
                return best_match
            return None
        except Exception as e:
            logger.warning(f"LLM cache lookup failed: {e}")
            return None

    def store(self, query: str, response: str, intent: str = "", model_name: str = "",
              token_count: int = 0, ttl: int = None, step: str = "agent_exec"):
        resolved_ttl = self._resolve_ttl(intent, ttl)
        if resolved_ttl == 0:
            return
        try:
            query_hash = self._compute_hash(query)
            query_embedding = self._compute_embedding(query)
            emb_bytes = struct.pack(f"{len(query_embedding)}f", *query_embedding)
            now = time.time()
            expires_at = now + resolved_ttl
            conn = database._get_conn()
            conn.execute(
                """INSERT INTO llm_response_cache
                   (query_hash, query_text, query_embedding, response_text, intent, model_name, step,
                    token_count, similarity_threshold, hit_count, created_at, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
                (query_hash, query[:1000], emb_bytes, response, intent, model_name, step,
                 token_count, self.similarity_threshold, now, expires_at),
            )
            conn.commit()
            logger.debug(f"LLM cache stored (intent={intent}, ttl={resolved_ttl})")
            self._store_count += 1
            if self._store_count % 100 == 0:
                self.cleanup_expired()
        except Exception as e:
            logger.warning(f"LLM cache store failed: {e}")

    def invalidate(self, query_hash: str = None, intent: str = None):
        try:
            conn = database._get_conn()
            if query_hash:
                conn.execute("DELETE FROM llm_response_cache WHERE query_hash = ?", (query_hash,))
            elif intent:
                conn.execute("DELETE FROM llm_response_cache WHERE intent = ?", (intent,))
            else:
                conn.execute("DELETE FROM llm_response_cache")
            conn.commit()
        except Exception as e:
            logger.warning(f"LLM cache invalidation failed: {e}")

    def cleanup_expired(self):
        try:
            conn = database._get_conn()
            now = time.time()
            cursor = conn.execute("DELETE FROM llm_response_cache WHERE expires_at > 0 AND expires_at <= ?", (now,))
            removed = cursor.rowcount
            conn.commit()
            if removed > 0:
                logger.info(f"LLM cache cleaned up {removed} expired entries")
            return removed
        except Exception as e:
            logger.warning(f"LLM cache cleanup failed: {e}")
            return 0

    def get_stats(self) -> dict:
        try:
            conn = database._get_conn()
            cursor = conn.execute("SELECT COUNT(*) FROM llm_response_cache")
            total = cursor.fetchone()[0]
            cursor = conn.execute("SELECT SUM(hit_count) FROM llm_response_cache")
            total_hits = cursor.fetchone()[0] or 0
            cursor = conn.execute("SELECT COUNT(*) FROM llm_response_cache WHERE hit_count > 0")
            hit_entries = cursor.fetchone()[0]
            cursor = conn.execute("SELECT intent, COUNT(*) FROM llm_response_cache GROUP BY intent")
            by_intent = {row[0] or "default": row[1] for row in cursor.fetchall()}
            now = time.time()
            cursor = conn.execute(
                "SELECT query_embedding FROM llm_response_cache WHERE expires_at = 0 OR expires_at > ?",
                (now,),
            )
            rows = cursor.fetchall()
            avg_sim = 0.0
            if len(rows) > 1:
                embeddings = []
                for row in rows:
                    try:
                        emb = list(struct.unpack("768f", row[0]))
                        embeddings.append(emb)
                    except struct.error:
                        continue
                if len(embeddings) > 1:
                    from itertools import combinations
                    pairs = list(combinations(embeddings, min(len(embeddings), 50)))
                    sims = [_cosine_similarity(a, b) for a, b in pairs[:100]]
                    avg_sim = sum(sims) / len(sims) if sims else 0.0
            return {
                "total_entries": total,
                "total_hits": total_hits,
                "hit_rate": total_hits / max(total, 1),
                "avg_similarity": round(avg_sim, 4),
                "entries_by_intent": by_intent,
            }
        except Exception as e:
            logger.warning(f"LLM cache get_stats failed: {e}")
            return {
                "total_entries": 0,
                "total_hits": 0,
                "hit_rate": 0.0,
                "avg_similarity": 0.0,
                "entries_by_intent": {},
            }


def cached_llm_call(query: str, llm_func, intent: str = "", model_name: str = "",
                    step: str = "agent_exec", **kwargs) -> str:
    """带缓存的 LLM 调用。

    - step == "agent_exec": 仅当 intent 在 CACHEABLE_INTENTS 白名单内才缓存
    - step == "enhance": 受 CACHE_ENHANCE_STEP 开关控制
    - CACHE_USE_TIME_WINDOW=False 时,缓存 key 不含时间窗,最大化热点命中率
    """
    # 决定是否缓存
    if step == "enhance":
        cacheable = CACHE_ENHANCE_STEP
    else:
        cacheable = intent in CACHEABLE_INTENTS

    if not cacheable:
        return llm_func(query, **kwargs)

    # 时间窗关闭:用超长 TTL 表示"永不过期(内容时效不敏感)",仅按 (intent, step, prompt) 命中
    resolved_ttl = None
    if not _USE_TIME_WINDOW:
        resolved_ttl = 0  # _resolve_ttl 返回 0 → store 直接跳过,但 lookup 仍命中
        # 注:ttl=0 会让 store 不写;改为用默认长 TTL 保证写入
        resolved_ttl = 86400 * 30  # 30 天

    cached = llm_cache.lookup(query, intent=intent, model_name=model_name, step=step)
    if cached is not None:
        return cached
    result = llm_func(query, **kwargs)
    llm_cache.store(query, result, intent=intent, model_name=model_name, ttl=resolved_ttl, step=step)
    return result


llm_cache = LLMResponseCache()
