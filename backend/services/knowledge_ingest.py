import os
import re
import json
import sqlite3
import time
import urllib.request
from loguru import logger
from services.knowledge_base import KnowledgeBase, _get_kb
from models.database import database, vector_store, DatabaseManager
from utils.llm_client import get_llm_no_stream
from utils.embedding import get_embeddings

VALID_SOURCE_TYPES = {"url", "file_upload", "review_extract", "chat_extract", "api_sync"}

SCHEDULE_INTERVALS = {
    "hourly": 3600,
    "daily": 86400,
    "weekly": 604800,
    "monthly": 2592000,
}


class KnowledgeIngestor:

    def __init__(self):
        self._db = DatabaseManager()
        self._init_tables()
        self._sources = self._load_enabled_sources()

    def _get_conn(self):
        return self._db._get_conn()

    def _init_tables(self):
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                name TEXT NOT NULL,
                config TEXT DEFAULT '{}',
                last_ingested_at REAL DEFAULT 0,
                ingest_count INTEGER DEFAULT 0,
                enabled INTEGER DEFAULT 1,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ingest_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER,
                source_type TEXT,
                status TEXT DEFAULT 'pending',
                items_processed INTEGER DEFAULT 0,
                items_failed INTEGER DEFAULT 0,
                error_message TEXT,
                started_at REAL,
                completed_at REAL,
                created_at REAL NOT NULL
            );
        """)
        conn.commit()

    def _load_enabled_sources(self) -> list[dict]:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM knowledge_sources WHERE enabled = 1 ORDER BY created_at DESC")
        rows = [dict(row) for row in cur.fetchall()]
        return rows

    def add_source(self, source_type: str, name: str, config: dict = None) -> int:
        if source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"Invalid source_type: {source_type}. Must be one of {VALID_SOURCE_TYPES}")
        conn = self._get_conn()
        cur = conn.cursor()
        now = time.time()
        config_json = json.dumps(config or {})
        cur.execute(
            "INSERT INTO knowledge_sources (source_type, name, config, created_at) VALUES (?, ?, ?, ?)",
            (source_type, name, config_json, now),
        )
        source_id = cur.lastrowid
        conn.commit()
        self._sources = self._load_enabled_sources()
        logger.info(f"Added knowledge source id={source_id} type={source_type} name={name}")
        return source_id

    def remove_source(self, source_id: int):
        conn = self._get_conn()
        conn.execute("UPDATE knowledge_sources SET enabled = 0 WHERE id = ?", (source_id,))
        conn.commit()
        self._sources = self._load_enabled_sources()
        logger.info(f"Disabled knowledge source id={source_id}")

    def list_sources(self) -> list[dict]:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM knowledge_sources ORDER BY created_at DESC")
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            try:
                row["config"] = json.loads(row.get("config", "{}"))
            except (json.JSONDecodeError, TypeError):
                row["config"] = {}
        return rows

    def _create_log(self, source_id: int, source_type: str) -> int:
        conn = self._get_conn()
        cur = conn.cursor()
        now = time.time()
        cur.execute(
            "INSERT INTO ingest_log (source_id, source_type, status, started_at, created_at) VALUES (?, ?, 'running', ?, ?)",
            (source_id, source_type, now, now),
        )
        log_id = cur.lastrowid
        conn.commit()
        return log_id

    def _complete_log(self, log_id: int, status: str, items_processed: int = 0, items_failed: int = 0, error_message: str = None):
        conn = self._get_conn()
        now = time.time()
        conn.execute(
            "UPDATE ingest_log SET status = ?, items_processed = ?, items_failed = ?, error_message = ?, completed_at = ? WHERE id = ?",
            (status, items_processed, items_failed, error_message, now, log_id),
        )
        conn.commit()

    def _update_source_stats(self, source_id: int):
        conn = self._get_conn()
        now = time.time()
        conn.execute(
            "UPDATE knowledge_sources SET last_ingested_at = ?, ingest_count = ingest_count + 1 WHERE id = ?",
            (now, source_id),
        )
        conn.commit()

    def _strip_html(self, html: str) -> str:
        text = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", html, flags=re.IGNORECASE)
        text = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", text, flags=re.IGNORECASE)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</?p[^>]*>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</?div[^>]*>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</?h[1-6][^>]*>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"</?li[^>]*>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        text = re.sub(r"&quot;", '"', text)
        text = re.sub(r"&#\d+;", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def ingest_url(self, url: str, selector: str = "", category: str = "general") -> dict:
        source_id = self._find_or_create_source("url", url, {"url": url, "selector": selector})
        log_id = self._create_log(source_id, "url")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; KnowledgeIngestor/1.0)"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html = resp.read().decode("utf-8", errors="replace")

            plain_text = self._strip_html(html)

            if selector:
                pattern = re.escape(selector)
                match = re.search(pattern + r"(.*?)(?=\n\n|\Z)", plain_text, re.DOTALL)
                if match:
                    plain_text = match.group(0)

            sections = [s.strip() for s in re.split(r"\n{2,}", plain_text) if len(s.strip()) > 50]

            if not sections:
                sections = [plain_text] if len(plain_text) > 20 else []

            kb = _get_kb()
            items_added = 0
            items_failed = 0
            for idx, section in enumerate(sections):
                try:
                    title = f"URL:{url} - Section {idx + 1}"
                    if len(section) > 100:
                        title = f"URL:{url} - {section[:100].strip()}"
                    kb.add_document(title, section, category, tags=["url_ingest", url])
                    items_added += 1
                except Exception as e:
                    logger.error(f"Failed to add URL section {idx}: {e}")
                    items_failed += 1

            self._complete_log(log_id, "success" if items_added > 0 else "failed", items_added, items_failed)
            self._update_source_stats(source_id)
            return {"items_added": items_added, "source_url": url, "status": "success" if items_added > 0 else "failed"}
        except Exception as e:
            logger.error(f"URL ingest failed for {url}: {e}")
            self._complete_log(log_id, "failed", 0, 0, str(e))
            return {"items_added": 0, "source_url": url, "status": "failed", "error": str(e)}

    def ingest_file(self, file_path: str, category: str = "general") -> dict:
        source_id = self._find_or_create_source("file_upload", os.path.basename(file_path), {"file_path": file_path})
        log_id = self._create_log(source_id, "file_upload")
        try:
            ext = os.path.splitext(file_path)[1].lower()
            text_exts = {".txt", ".md", ".csv"}

            if ext in text_exts:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            else:
                content = f"File: {os.path.basename(file_path)}\nType: {ext}\nSize: {os.path.getsize(file_path)} bytes\nNote: Content extraction not supported for this file type."

            sections = [s.strip() for s in re.split(r"\n{2,}", content) if len(s.strip()) > 30]
            if not sections:
                sections = [content] if content.strip() else []

            kb = _get_kb()
            items_added = 0
            items_failed = 0
            file_name = os.path.basename(file_path)
            for idx, section in enumerate(sections):
                try:
                    title = f"File:{file_name} - Section {idx + 1}"
                    kb.add_document(title, section, category, tags=["file_ingest", file_name])
                    items_added += 1
                except Exception as e:
                    logger.error(f"Failed to add file section {idx}: {e}")
                    items_failed += 1

            self._complete_log(log_id, "success" if items_added > 0 else "failed", items_added, items_failed)
            self._update_source_stats(source_id)
            return {"items_added": items_added, "file_name": file_name, "status": "success" if items_added > 0 else "failed"}
        except Exception as e:
            logger.error(f"File ingest failed for {file_path}: {e}")
            self._complete_log(log_id, "failed", 0, 0, str(e))
            return {"items_added": 0, "file_name": os.path.basename(file_path), "status": "failed", "error": str(e)}

    def extract_from_reviews(self, platform: str = "all", min_rating: int = None) -> dict:
        source_id = self._find_or_create_source("review_extract", f"reviews_{platform}", {"platform": platform, "min_rating": min_rating})
        log_id = self._create_log(source_id, "review_extract")
        try:
            comments = vector_store.get_comments(platform=platform, limit=200)

            if min_rating is not None:
                comments = [c for c in comments if c.get("sentiment") in ("negative", "positive") or True]

            if not comments:
                self._complete_log(log_id, "success", 0, 0)
                return {"items_extracted": 0, "products_covered": 0, "status": "success"}

            grouped = {}
            for c in comments:
                p = c.get("platform", "unknown")
                grouped.setdefault(p, []).append(c)

            all_reviews_text = ""
            for p, group in grouped.items():
                all_reviews_text += f"\n\n=== Platform: {p} ({len(group)} reviews) ===\n"
                for c in group[:50]:
                    all_reviews_text += f"- [{c.get('sentiment', 'neutral')}] {c.get('content', '')[:200]}\n"

            llm = get_llm_no_stream()
            prompt = f"""Analyze the following customer reviews and extract key knowledge points. 
For each knowledge point, provide:
1. Type: pain_point / feature_insight / common_question / positive_feedback
2. Category: a short category name
3. Content: detailed description of the insight
4. Frequency: how often this theme appears (high/medium/low)

Reviews:
{all_reviews_text[:8000]}

Return a JSON array of knowledge points. Example:
[{{"type": "pain_point", "category": "shipping", "content": "...", "frequency": "high"}}]"""

            response = llm.invoke(prompt)
            response_text = response.content if hasattr(response, "content") else str(response)

            try:
                json_match = re.search(r"\[.*\]", response_text, re.DOTALL)
                if json_match:
                    knowledge_points = json.loads(json_match.group())
                else:
                    knowledge_points = []
            except json.JSONDecodeError:
                knowledge_points = []

            kb = _get_kb()
            items_extracted = 0
            products_covered = len(grouped)
            for kp in knowledge_points:
                try:
                    kp_type = kp.get("type", "insight")
                    kp_category = kp.get("category", "review_insight")
                    kp_content = kp.get("content", "")
                    kp_freq = kp.get("frequency", "medium")
                    if not kp_content:
                        continue
                    title = f"Review Insight: [{kp_type}] {kp_category}"
                    kb.add_document(
                        title,
                        kp_content,
                        category=kp_category,
                        tags=["review_extract", kp_type, kp_freq, platform],
                    )
                    items_extracted += 1
                except Exception as e:
                    logger.error(f"Failed to add review insight: {e}")

            self._complete_log(log_id, "success", items_extracted, 0)
            self._update_source_stats(source_id)
            return {"items_extracted": items_extracted, "products_covered": products_covered, "status": "success"}
        except Exception as e:
            logger.error(f"Review extract failed: {e}")
            self._complete_log(log_id, "failed", 0, 0, str(e))
            return {"items_extracted": 0, "products_covered": 0, "status": "failed", "error": str(e)}

    def extract_from_chats(self, min_frequency: int = 3) -> dict:
        source_id = self._find_or_create_source("chat_extract", "chat_faq", {"min_frequency": min_frequency})
        log_id = self._create_log(source_id, "chat_extract")
        try:
            conn = vector_store._get_conn()
            cur = conn.execute(
                "SELECT content FROM chat_memory WHERE role = 'user' ORDER BY created_at DESC LIMIT 500"
            )
            user_messages = [row[0] for row in cur.fetchall()]

            if not user_messages:
                self._complete_log(log_id, "success", 0, 0)
                return {"faqs_generated": 0, "status": "success"}

            query_groups = {}
            for msg in user_messages:
                normalized = msg.strip().lower()[:200]
                if len(normalized) < 5:
                    continue
                query_groups.setdefault(normalized, []).append(msg)

            frequent_queries = {
                k: v for k, v in query_groups.items() if len(v) >= min_frequency
            }

            if not frequent_queries:
                self._complete_log(log_id, "success", 0, 0)
                return {"faqs_generated": 0, "status": "success"}

            faq_input = ""
            for idx, (normalized, variants) in enumerate(frequent_queries.items()):
                faq_input += f"\nQ{idx + 1} (asked {len(variants)} times): {variants[0][:300]}"

            llm = get_llm_no_stream()
            prompt = f"""Based on the following frequently asked questions from customer chats, generate FAQ knowledge base entries.
For each FAQ, provide:
1. question: the most common form of the question
2. answer: a comprehensive answer that would help future customers
3. category: a short category name

Frequent questions:
{faq_input[:8000]}

Return a JSON array of FAQs. Example:
[{{"question": "...", "answer": "...", "category": "shipping"}}]"""

            response = llm.invoke(prompt)
            response_text = response.content if hasattr(response, "content") else str(response)

            try:
                json_match = re.search(r"\[.*\]", response_text, re.DOTALL)
                if json_match:
                    faqs = json.loads(json_match.group())
                else:
                    faqs = []
            except json.JSONDecodeError:
                faqs = []

            kb = _get_kb()
            faqs_generated = 0
            for faq in faqs:
                try:
                    question = faq.get("question", "")
                    answer = faq.get("answer", "")
                    faq_category = faq.get("category", "faq")
                    if not question or not answer:
                        continue
                    title = f"FAQ: {question[:100]}"
                    content = f"Q: {question}\nA: {answer}"
                    kb.add_document(
                        title,
                        content,
                        category=faq_category,
                        tags=["chat_extract", "faq"],
                    )
                    faqs_generated += 1
                except Exception as e:
                    logger.error(f"Failed to add FAQ: {e}")

            self._complete_log(log_id, "success", faqs_generated, 0)
            self._update_source_stats(source_id)
            return {"faqs_generated": faqs_generated, "status": "success"}
        except Exception as e:
            logger.error(f"Chat extract failed: {e}")
            self._complete_log(log_id, "failed", 0, 0, str(e))
            return {"faqs_generated": 0, "status": "failed", "error": str(e)}

    def run_scheduled_ingest(self) -> dict:
        results = []
        now = time.time()

        for source in self._sources:
            config = {}
            try:
                config = json.loads(source.get("config", "{}"))
            except (json.JSONDecodeError, TypeError):
                pass

            schedule = config.get("schedule", "daily")
            interval = SCHEDULE_INTERVALS.get(schedule, 86400)
            last_ingested = source.get("last_ingested_at", 0)

            if now - last_ingested < interval:
                continue

            source_type = source.get("source_type", "")
            source_id = source.get("id")
            result = {"source_id": source_id, "source_type": source_type, "name": source.get("name", "")}

            try:
                if source_type == "url":
                    url = config.get("url", "")
                    if url:
                        r = self.ingest_url(url, selector=config.get("selector", ""), category="general")
                        result.update(r)
                    else:
                        result.update({"status": "skipped", "reason": "no url configured"})
                elif source_type == "review_extract":
                    r = self.extract_from_reviews(
                        platform=config.get("platform", "all"),
                        min_rating=config.get("min_rating"),
                    )
                    result.update(r)
                elif source_type == "chat_extract":
                    r = self.extract_from_chats(min_frequency=config.get("min_frequency", 3))
                    result.update(r)
                elif source_type == "api_sync":
                    result.update({"status": "skipped", "reason": "api_sync not yet implemented"})
                elif source_type == "file_upload":
                    result.update({"status": "skipped", "reason": "file_upload requires manual trigger"})
                else:
                    result.update({"status": "skipped", "reason": f"unknown source type: {source_type}"})
            except Exception as e:
                result.update({"status": "failed", "error": str(e)})

            results.append(result)

        summary = {
            "total_sources": len(self._sources),
            "processed": len(results),
            "results": results,
        }
        logger.info(f"Scheduled ingest completed: {len(results)}/{len(self._sources)} sources processed")
        return summary

    def get_ingest_history(self, source_id: int = None, limit: int = 20) -> list[dict]:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if source_id:
            cur.execute(
                "SELECT * FROM ingest_log WHERE source_id = ? ORDER BY created_at DESC LIMIT ?",
                (source_id, limit),
            )
        else:
            cur.execute("SELECT * FROM ingest_log ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = [dict(row) for row in cur.fetchall()]
        return rows

    def _find_or_create_source(self, source_type: str, name: str, config: dict = None) -> int:
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        config_json = json.dumps(config or {})
        cur.execute(
            "SELECT id FROM knowledge_sources WHERE source_type = ? AND name = ? AND config = ? AND enabled = 1",
            (source_type, name, config_json),
        )
        row = cur.fetchone()
        if row:
            source_id = row["id"]
            return source_id
        return self.add_source(source_type, name, config)


knowledge_ingestor = KnowledgeIngestor()
