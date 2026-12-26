import os
import json
import sqlite3
import struct
from typing import Optional
from loguru import logger

from models.config import settings

DB_PATH = settings.vec_db_path

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
SEPARATORS = ["\n\n", "\n", "。", ".", "！", "!", "？", "?", "；", ";", " ", ""]

from services.query_rewriter import QueryRewriter
from services.semantic_chunker import SemanticChunker

_query_rewriter = QueryRewriter()
_semantic_chunker = SemanticChunker()

# P1 修复:KnowledgeBase 单例,确保全局唯一实例
_kb_instance = None


def _get_kb():
    """获取 KnowledgeBase 单例实例。

    项目硬约束:所有 KnowledgeBase 实例必须通过此函数获取,禁止直接 KnowledgeBase()。
    """
    global _kb_instance
    if _kb_instance is None:
        _kb_instance = KnowledgeBase()
    return _kb_instance


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 2)


def _recursive_split(text: str, separators: list[str], chunk_size: int) -> list[str]:
    if not text.strip():
        return []
    if len(text) <= chunk_size:
        return [text]
    if not separators:
        return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]

    separator = separators[0]
    remaining = separators[1:]

    splits = text.split(separator)
    splits = [s for s in splits if s.strip()]

    if not splits:
        return [text] if text.strip() else []

    chunks = []
    current = ""

    for split in splits:
        candidate = current + separator + split if current else split
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(split) > chunk_size:
                sub = _recursive_split(split, remaining, chunk_size)
                chunks.extend(sub)
                current = ""
            else:
                current = split

    if current:
        chunks.append(current)

    merged = []
    for chunk in chunks:
        if merged and len(chunk) < chunk_size // 3:
            merged[-1] = merged[-1] + separator + chunk
        else:
            merged.append(chunk)

    return merged


def _split_text(text: str, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    if not text.strip():
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks = _recursive_split(text, SEPARATORS, chunk_size)

    if chunk_overlap <= 0 or len(chunks) <= 1:
        return chunks

    result = []
    for i, chunk in enumerate(chunks):
        if i > 0:
            prev = chunks[i - 1]
            overlap_text = prev[-chunk_overlap:] if len(prev) > chunk_overlap else prev
            chunk = overlap_text + chunk
        result.append(chunk)

    return result


def _sanitize_fts_query(query: str) -> str:
    for ch in ['"', "'", "(", ")", "{", "}", "[", "]", ":", "^", "!", "*", "+"]:
        query = query.replace(ch, " ")
    words = [w for w in query.split() if w]
    if not words:
        return ""
    return " OR ".join(words)


def get_embeddings(text: str) -> list[float]:
    from utils.embedding import get_embeddings as _get_embeddings
    return _get_embeddings(text)


def get_embedding_dim() -> int:
    from utils.embedding import get_embedding_dim
    return get_embedding_dim()


class KnowledgeBase:

    def __init__(self, db_path: str = DB_PATH):
        # P1 修复:复用 DatabaseManager 单例连接,不再自建 sqlite3.connect
        # DatabaseManager 已加载 sqlite_vec 扩展并配置 WAL/foreign_keys/busy_timeout
        from models.database import database
        self._database = database
        self.db_path = db_path
        self._init_db()

    def _get_conn(self):
        """获取数据库连接(复用 DatabaseManager 单例,不再新建连接)。

        返回的连接已加载 sqlite_vec 扩展、配置 WAL 模式和外键约束。
        """
        return self._database._get_conn()

    def get_connection(self):
        """获取连接上下文管理器(异常时自动回滚)。

        项目硬约束:优先使用此方法而非 _get_conn(),确保事务一致性。
        """
        return self._database.get_connection()

    def _init_db(self):
        conn = self._get_conn()

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT,
                tags TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS knowledge_embeddings (
                id INTEGER PRIMARY KEY,
                doc_id INTEGER,
                embedding BLOB,
                FOREIGN KEY (doc_id) REFERENCES knowledge_docs(id)
            );
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                chunk_text TEXT NOT NULL,
                embedding BLOB,
                token_count INTEGER,
                FOREIGN KEY (doc_id) REFERENCES knowledge_docs(id)
            );
        """)

        try:
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(chunk_text)")
        except Exception as e:
            logger.warning(f"FTS5 not available: {e}")

        try:
            dim = get_embedding_dim()
            conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(chunk_embedding float[{dim}])")
        except Exception as e:
            logger.warning(f"vec0 not available for knowledge chunks: {e}")
            try:
                conn.execute("DROP TABLE IF EXISTS vec_chunks")
                dim = get_embedding_dim()
                conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(chunk_embedding float[{dim}])")
            except Exception as e2:
                logger.warning(f"vec0 recreation also failed: {e2}")

        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        self._ensure_vec_index()

    def _ensure_vec_index(self):
        conn = self._get_conn()
        cur = conn.cursor()
        try:
            dim = get_embedding_dim()
            test_vec = struct.pack(f"{dim}f", *([0.0] * dim))
            cur.execute(
                "SELECT rowid, distance FROM vec_chunks WHERE chunk_embedding MATCH ? ORDER BY distance LIMIT 1",
                (test_vec,),
            )
            cur.fetchall()
        except Exception as e:
            logger.warning(f"vec0 index check failed ({e}), rebuilding...")
            try:
                conn.execute("DROP TABLE IF EXISTS vec_chunks")
                dim = get_embedding_dim()
                conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(chunk_embedding float[{dim}])")
                cur = conn.cursor()
                cur.execute("SELECT id, embedding FROM knowledge_chunks WHERE embedding IS NOT NULL")
                rows = cur.fetchall()
                for row in rows:
                    chunk_id = row[0]
                    emb_bytes = row[1]
                    if emb_bytes and len(emb_bytes) == dim * 4:
                        try:
                            cur.execute(
                                "INSERT INTO vec_chunks(rowid, chunk_embedding) VALUES (?, ?)",
                                (chunk_id, emb_bytes),
                            )
                        except Exception:
                            pass
                conn.commit()
                logger.info(f"vec0 index rebuilt with {len(rows)} chunks")
            except Exception as e2:
                logger.warning(f"vec0 index rebuild failed: {e2}")
        finally:
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close

    def add_document(self, title: str, content: str, category: str = "general", tags: list[str] = None) -> int:
        conn = self._get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO knowledge_docs (title, content, category, tags) VALUES (?, ?, ?, ?)",
                (title, content, json.dumps(tags or [])),
            )
            doc_id = cur.lastrowid

            embedding = get_embeddings(content)
            emb_bytes = struct.pack(f"{len(embedding)}f", *embedding)
            cur.execute(
                "INSERT INTO knowledge_embeddings (id, doc_id, embedding) VALUES (?, ?, ?)",
                (doc_id, doc_id, emb_bytes),
            )

            chunks = _semantic_chunker.chunk(content, strategy="auto", chunk_size=CHUNK_SIZE)
            if chunks:
                from utils.embedding import get_embeddings_batch
                chunk_embeddings = get_embeddings_batch(chunks)
                for idx, (chunk_text, chunk_emb) in enumerate(zip(chunks, chunk_embeddings)):
                    chunk_emb_bytes = struct.pack(f"{len(chunk_emb)}f", *chunk_emb)
                    token_count = _estimate_tokens(chunk_text)
                    cur.execute(
                        "INSERT INTO knowledge_chunks (doc_id, chunk_index, chunk_text, embedding, token_count) VALUES (?, ?, ?, ?, ?)",
                        (doc_id, idx, chunk_text, chunk_emb_bytes, token_count),
                    )
                    chunk_id = cur.lastrowid
                    try:
                        cur.execute(
                            "INSERT INTO knowledge_chunks_fts (rowid, chunk_text) VALUES (?, ?)",
                            (chunk_id, chunk_text),
                        )
                    except Exception:
                        pass
                    try:
                        cur.execute(
                            "INSERT INTO vec_chunks(rowid, chunk_embedding) VALUES (?, ?)",
                            (chunk_id, chunk_emb_bytes),
                        )
                    except Exception:
                        pass

            conn.commit()
            logger.info(f"Added knowledge doc id={doc_id} title={title} chunks={len(chunks)}")
            return doc_id
        except Exception:
            conn.rollback()
            raise
        finally:
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close

    def delete_document(self, doc_id: int) -> bool:
        conn = self._get_conn()
        cur = conn.cursor()

        cur.execute("SELECT id FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
        chunk_ids = [row[0] for row in cur.fetchall()]

        for chunk_id in chunk_ids:
            try:
                cur.execute("DELETE FROM knowledge_chunks_fts WHERE rowid = ?", (chunk_id,))
            except Exception:
                pass
            try:
                cur.execute("DELETE FROM vec_chunks WHERE rowid = ?", (chunk_id,))
            except Exception:
                pass

        cur.execute("DELETE FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
        cur.execute("DELETE FROM knowledge_docs WHERE id = ?", (doc_id,))
        cur.execute("DELETE FROM knowledge_embeddings WHERE doc_id = ?", (doc_id,))
        conn.commit()
        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        return True

    def rechunk_document(self, doc_id: int) -> int:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("SELECT content FROM knowledge_docs WHERE id = ?", (doc_id,))
        row = cur.fetchone()
        if not row:
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
            return 0

        content = row["content"]

        cur.execute("SELECT id FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
        chunk_ids = [r[0] for r in cur.fetchall()]

        for chunk_id in chunk_ids:
            try:
                cur.execute("DELETE FROM knowledge_chunks_fts WHERE rowid = ?", (chunk_id,))
            except Exception:
                pass
            try:
                cur.execute("DELETE FROM vec_chunks WHERE rowid = ?", (chunk_id,))
            except Exception:
                pass

        cur.execute("DELETE FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))

        chunks = _semantic_chunker.chunk(content, strategy="auto", chunk_size=CHUNK_SIZE)
        if chunks:
            from utils.embedding import get_embeddings_batch
            chunk_embeddings = get_embeddings_batch(chunks)
            for idx, (chunk_text, chunk_emb) in enumerate(zip(chunks, chunk_embeddings)):
                chunk_emb_bytes = struct.pack(f"{len(chunk_emb)}f", *chunk_emb)
                token_count = _estimate_tokens(chunk_text)
                cur.execute(
                    "INSERT INTO knowledge_chunks (doc_id, chunk_index, chunk_text, embedding, token_count) VALUES (?, ?, ?, ?, ?)",
                    (doc_id, idx, chunk_text, chunk_emb_bytes, token_count),
                )
                chunk_id = cur.lastrowid
                try:
                    cur.execute(
                        "INSERT INTO knowledge_chunks_fts (rowid, chunk_text) VALUES (?, ?)",
                        (chunk_id, chunk_text),
                    )
                except Exception:
                    pass
                try:
                    cur.execute(
                        "INSERT INTO vec_chunks(rowid, chunk_embedding) VALUES (?, ?)",
                        (chunk_id, chunk_emb_bytes),
                    )
                except Exception:
                    pass

        conn.commit()
        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        logger.info(f"Rechunked doc id={doc_id} chunks={len(chunks)}")
        return len(chunks)

    def _bm25_search(self, query: str, top_k: int = 10) -> list[dict]:
        top_k = int(top_k)
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        fts_query = _sanitize_fts_query(query)
        if not fts_query:
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
            return []

        try:
            cur.execute(
                "SELECT rowid, rank FROM knowledge_chunks_fts WHERE chunk_text MATCH ? ORDER BY rank LIMIT ?",
                (fts_query, top_k),
            )
            fts_results = cur.fetchall()
        except Exception as e:
            logger.warning(f"BM25 search failed: {e}")
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
            return []

        results = []
        for row in fts_results:
            chunk_id = row["rowid"]
            score = -row["rank"]

            cur.execute(
                "SELECT c.doc_id, c.chunk_index, c.chunk_text, c.token_count, d.title, d.category, d.tags "
                "FROM knowledge_chunks c JOIN knowledge_docs d ON c.doc_id = d.id "
                "WHERE c.id = ?",
                (chunk_id,),
            )
            chunk_row = cur.fetchone()
            if chunk_row:
                results.append({
                    "chunk_id": chunk_id,
                    "doc_id": chunk_row["doc_id"],
                    "chunk_index": chunk_row["chunk_index"],
                    "chunk_text": chunk_row["chunk_text"],
                    "token_count": chunk_row["token_count"],
                    "title": chunk_row["title"],
                    "category": chunk_row["category"],
                    "tags": json.loads(chunk_row["tags"]) if chunk_row["tags"] else [],
                    "score": score,
                })

        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        return results

    def _vector_search_chunks(self, query: str, top_k: int = 10) -> list[dict]:
        top_k = int(top_k)
        try:
            conn = self._get_conn()
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            query_vec = get_embeddings(query)
            emb_bytes = struct.pack(f"{len(query_vec)}f", *query_vec)
            cur.execute(
                "SELECT rowid, distance FROM vec_chunks WHERE chunk_embedding MATCH ? ORDER BY distance LIMIT ?",
                (emb_bytes, top_k),
            )
            vec_results = cur.fetchall()
            if vec_results:
                distances = {r[0]: r[1] for r in vec_results}
                chunk_ids = list(distances.keys())
                doc_ids = set()
                chunk_data = {}
                for chunk_id in chunk_ids:
                    cur.execute(
                        "SELECT id, doc_id, chunk_index, chunk_text, token_count FROM knowledge_chunks WHERE id = ?",
                        (chunk_id,),
                    )
                    row = cur.fetchone()
                    if row:
                        chunk_data[chunk_id] = dict(row)
                        doc_ids.add(row["doc_id"])
                doc_metadata = {}
                for did in doc_ids:
                    cur.execute("SELECT title, category, tags FROM knowledge_docs WHERE id = ?", (did,))
                    row = cur.fetchone()
                    if row:
                        doc_metadata[did] = dict(row)
                results = []
                for chunk_id in chunk_ids:
                    if chunk_id not in chunk_data:
                        continue
                    chunk = chunk_data[chunk_id]
                    doc = doc_metadata.get(chunk["doc_id"], {})
                    results.append({
                        "chunk_id": chunk["id"],
                        "doc_id": chunk["doc_id"],
                        "chunk_index": chunk["chunk_index"],
                        "chunk_text": chunk["chunk_text"],
                        "token_count": chunk["token_count"],
                        "title": doc.get("title", ""),
                        "category": doc.get("category", ""),
                        "tags": json.loads(doc.get("tags", "[]")),
                        "score": 1 - distances[chunk_id],
                    })
                pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
                return results
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        except Exception as e:
            logger.warning(f"vec0 search failed, falling back to brute-force: {e}")

        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("SELECT id, doc_id, chunk_index, chunk_text, token_count, embedding FROM knowledge_chunks")
        chunks = cur.fetchall()

        if not chunks:
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
            return []

        doc_ids = set(chunk["doc_id"] for chunk in chunks)
        doc_metadata = {}
        for did in doc_ids:
            cur.execute("SELECT title, category, tags FROM knowledge_docs WHERE id = ?", (did,))
            row = cur.fetchone()
            if row:
                doc_metadata[did] = dict(row)

        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close

        query_vec = get_embeddings(query)
        dim = len(query_vec)

        results = []
        for chunk in chunks:
            emb_bytes = chunk["embedding"]
            if not emb_bytes:
                continue
            try:
                emb = list(struct.unpack(f"{dim}f", emb_bytes))
            except struct.error:
                continue
            dot = sum(a * b for a, b in zip(query_vec, emb))

            doc = doc_metadata.get(chunk["doc_id"], {})
            results.append({
                "chunk_id": chunk["id"],
                "doc_id": chunk["doc_id"],
                "chunk_index": chunk["chunk_index"],
                "chunk_text": chunk["chunk_text"],
                "token_count": chunk["token_count"],
                "title": doc.get("title", ""),
                "category": doc.get("category", ""),
                "tags": json.loads(doc.get("tags", "[]")),
                "score": dot,
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def _fallback_search(self, query: str, top_k: int = 5) -> list[dict]:
        top_k = int(top_k)
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, title, content, category, tags FROM knowledge_docs")
        docs = [dict(row) for row in cur.fetchall()]
        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close

        if not docs:
            return []

        query_vec = get_embeddings(query)

        results = []
        for doc in docs:
            conn2 = self._get_conn()
            cur2 = conn2.cursor()
            cur2.execute("SELECT embedding FROM knowledge_embeddings WHERE doc_id = ?", (doc["id"],))
            row = cur2.fetchone()
            pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
            if not row:
                continue
            emb_bytes = row[0]
            emb = list(struct.unpack(f"{len(query_vec)}f", emb_bytes))
            dot = sum(a * b for a, b in zip(query_vec, emb))
            results.append({"score": dot, **doc})

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def hybrid_search(self, query: str, top_k: int = 5, vector_weight: float = 0.7, bm25_weight: float = 0.3) -> list[dict]:
        top_k = int(top_k)
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM knowledge_chunks")
        has_chunks = cur.fetchone()[0] > 0
        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close

        if not has_chunks:
            return self._fallback_search(query, top_k)

        expand_k = top_k * 2
        vector_results = self._vector_search_chunks(query, expand_k)
        bm25_results = self._bm25_search(query, expand_k)

        rrf_k = 60
        rrf_scores = {}
        chunk_data = {}

        for rank, item in enumerate(vector_results):
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0) + vector_weight / (rrf_k + rank + 1)
            chunk_data[cid] = item

        for rank, item in enumerate(bm25_results):
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0) + bm25_weight / (rrf_k + rank + 1)
            if cid not in chunk_data:
                chunk_data[cid] = item

        sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

        results = []
        for cid in sorted_ids[:top_k]:
            item = chunk_data[cid]
            results.append({
                "doc_id": item["doc_id"],
                "title": item["title"],
                "category": item["category"],
                "tags": item["tags"],
                "chunk_text": item["chunk_text"],
                "chunk_index": item["chunk_index"],
                "token_count": item["token_count"],
                "score": rrf_scores[cid],
            })

        return results

    def search(self, query: str, top_k: int = 5, mode: str = "hybrid", use_crag: bool = False) -> list[dict]:
        top_k = int(top_k)
        query_type = _query_rewriter.detect_query_type(query)
        strategy = _query_rewriter.get_search_strategy(query_type)

        if mode == "hybrid" and strategy.get("mode"):
            mode = strategy["mode"]

        expanded_queries = _query_rewriter.rewrite(query, mode="expand")
        all_queries = [query] + [q for q in expanded_queries if q != query]

        all_results = []
        seen_chunk_ids = set()
        for q in all_queries:
            if mode == "bm25":
                results = self._bm25_search(q, top_k)
            elif mode == "vector":
                results = self._vector_search_chunks(q, top_k)
            else:
                results = self.hybrid_search(
                    q, top_k,
                    vector_weight=strategy.get("vector_weight", 0.7),
                    bm25_weight=strategy.get("bm25_weight", 0.3),
                )
            for r in results:
                cid = r.get("chunk_id", id(r))
                if cid not in seen_chunk_ids:
                    seen_chunk_ids.add(cid)
                    all_results.append(r)

        all_results.sort(key=lambda x: x.get("score", 0), reverse=True)

        # CRAG 聚类检索增强
        # 当结果数量多时，先聚类再生成摘要，减少上下文窗口占用
        if use_crag and len(all_results) > top_k * 2:
            all_results = self._crag_cluster_and_summarize(query, all_results, top_k)

        return all_results[:top_k]

    def _crag_cluster_and_summarize(self, query: str, results: list[dict], top_k: int) -> list[dict]:
        """
        CRAG (Clustered Retrieved Augmented Generation) 聚类检索增强

        将大量检索结果聚类后生成摘要，再整合到 LLM 推理中，
        有效解决电商场景下的上下文窗口限制问题（如大量产品评论）。
        """
        try:
            import numpy as np
            from sklearn.cluster import KMeans
        except ImportError:
            logger.debug("[CRAG] sklearn not available, skipping clustering")
            return results[:top_k]

        if len(results) < 5:
            return results[:top_k]

        # 获取每个结果的向量用于聚类
        try:
            vectors = []
            valid_results = []
            for r in results:
                text = r.get("chunk_text", "")
                if not text:
                    continue
                vec = get_embeddings(text)
                vectors.append(vec)
                valid_results.append(r)

            if len(vectors) < 3:
                return results[:top_k]

            vectors_array = np.array(vectors)

            # 确定聚类数（不超过 top_k 的 2 倍，至少 2 个）
            n_clusters = min(max(2, top_k), len(vectors) // 2)
            n_clusters = min(n_clusters, 10)  # 最多 10 个聚类

            kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
            labels = kmeans.fit_predict(vectors_array)

            # 每个聚类选代表（距中心最近的）
            clusters = {}
            for i, label in enumerate(labels):
                if label not in clusters:
                    clusters[label] = []
                clusters[label].append(i)

            # 每个聚类取评分最高的结果作为代表
            representatives = []
            for label, indices in clusters.items():
                cluster_results = [(valid_results[i], valid_results[i].get("score", 0)) for i in indices]
                cluster_results.sort(key=lambda x: x[1], reverse=True)
                best = cluster_results[0][0]
                # 添加聚类信息
                best_with_cluster = dict(best)
                best_with_cluster["cluster_size"] = len(indices)
                best_with_cluster["cluster_id"] = int(label)
                representatives.append(best_with_cluster)

            # 按评分排序
            representatives.sort(key=lambda x: x.get("score", 0), reverse=True)

            logger.info(f"[CRAG] Clustered {len(results)} results into {n_clusters} clusters")
            return representatives[:top_k]

        except Exception as e:
            logger.warning(f"[CRAG] Clustering failed: {e}, returning unclustered results")
            return results[:top_k]

    def get_all_documents(self) -> list[dict]:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, title, category, tags, created_at FROM knowledge_docs ORDER BY created_at DESC")
        docs = [dict(row) for row in cur.fetchall()]
        pass  # P1: 连接由 DatabaseManager 单例管理,不再手动 close
        return docs

    def seed_default(self):
        defaults = [
            {
                "title": "Shipping Policy",
                "content": "We offer free shipping on orders over $50. Standard shipping takes 5-10 business days. Express shipping (2-3 days) is available for an additional fee. We ship to most countries worldwide.",
                "category": "shipping",
                "tags": ["shipping", "delivery", "free shipping"],
            },
            {
                "title": "Return & Refund Policy",
                "content": "We accept returns within 30 days of delivery. Items must be unused and in original packaging. Refunds are processed within 5-7 business days after we receive the returned item. Shipping costs for returns are covered by the buyer unless the item is defective.",
                "category": "return",
                "tags": ["return", "refund", "policy"],
            },
            {
                "title": "Product Warranty",
                "content": "All products come with a 1-year manufacturer warranty covering defects in materials and workmanship. Warranty does not cover damage from misuse, accidents, or normal wear and tear. Contact support for warranty claims.",
                "category": "warranty",
                "tags": ["warranty", "guarantee", "defect"],
            },
            {
                "title": "Order Tracking",
                "content": "You can track your order using the tracking number sent to your email after shipment. Orders are typically processed within 1-2 business days. If you don't receive a tracking number within 3 days, please contact our support team.",
                "category": "order",
                "tags": ["tracking", "order status", "shipment"],
            },
        ]
        for doc in defaults:
            try:
                self.add_document(doc["title"], doc["content"], doc["category"], doc["tags"])
            except Exception:
                pass
