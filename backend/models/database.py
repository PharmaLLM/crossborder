import os
import json
import uuid
import sqlite3
import struct
import threading
from contextlib import contextmanager
from datetime import datetime
from loguru import logger
from models.config import get_settings


settings = get_settings()

ALL_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    enabled BOOLEAN DEFAULT FALSE,
    status TEXT DEFAULT 'stopped',
    config TEXT DEFAULT '{}',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS platforms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    api_key TEXT,
    api_secret TEXT,
    connected BOOLEAN DEFAULT FALSE,
    config TEXT DEFAULT '{}',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trigger_history (
    trigger_name TEXT PRIMARY KEY,
    last_triggered_at DATETIME NOT NULL,
    trigger_count INTEGER DEFAULT 1,
    last_data TEXT,
    is_active BOOLEAN DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS customer_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT UNIQUE NOT NULL,
    customer_name TEXT,
    customer_email TEXT,
    platform TEXT,
    status TEXT DEFAULT 'active',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customer_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    language TEXT DEFAULT 'en',
    ai_suggested_reply TEXT,
    sent BOOLEAN DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customer_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT UNIQUE NOT NULL,
    session_id TEXT NOT NULL,
    subject TEXT,
    priority TEXT DEFAULT 'normal',
    status TEXT DEFAULT 'open',
    assigned_to TEXT DEFAULT 'ai',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME
);
CREATE TABLE IF NOT EXISTS ad_campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    platform TEXT,
    budget REAL,
    status TEXT DEFAULT 'active',
    start_date TEXT,
    end_date TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ad_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL,
    group_id TEXT UNIQUE NOT NULL,
    name TEXT,
    status TEXT DEFAULT 'active',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ad_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT NOT NULL,
    date TEXT NOT NULL,
    impressions INTEGER DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    spend REAL DEFAULT 0,
    conversions INTEGER DEFAULT 0,
    revenue REAL DEFAULT 0,
    acos REAL,
    roas REAL,
    ctr REAL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS optimization_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    action TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    reason TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS negative_keywords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT,
    keyword TEXT NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER DEFAULT 0,
    reorder_point INTEGER DEFAULT 10,
    warehouse TEXT,
    last_restocked DATETIME,
    status TEXT DEFAULT 'ok',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sales_forecast (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    forecast_date TEXT NOT NULL,
    predicted_sales INTEGER,
    confidence REAL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT UNIQUE NOT NULL,
    product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER,
    supplier TEXT,
    unit_cost REAL,
    total_cost REAL,
    status TEXT DEFAULT 'pending',
    expected_delivery TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    contact TEXT,
    email TEXT,
    rating REAL,
    lead_time_days INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    product_id TEXT,
    product_name TEXT,
    platform TEXT,
    quantity INTEGER DEFAULT 1,
    total_amount REAL,
    currency TEXT DEFAULT 'USD',
    status TEXT DEFAULT 'pending',
    shipping_address TEXT,
    tracking_number TEXT,
    order_date TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    platform TEXT,
    price REAL,
    cost REAL,
    category TEXT,
    rating REAL,
    reviews_count INTEGER,
    sales_trend TEXT,
    profit_margin REAL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS competitor_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    competitor_name TEXT,
    competitor_price REAL,
    competitor_rating REAL,
    competitor_reviews INTEGER,
    analysis_date DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trend_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    platform TEXT,
    search_volume INTEGER,
    trend_direction TEXT,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS profit_calculations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    revenue REAL,
    cost REAL,
    platform_fee REAL,
    shipping_cost REAL,
    net_profit REAL,
    profit_margin REAL,
    calculated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS content_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    platform TEXT,
    status TEXT DEFAULT 'pending',
    priority TEXT DEFAULT 'normal',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS content_scripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    platform TEXT,
    format TEXT DEFAULT 'video',
    status TEXT DEFAULT 'draft',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS content_materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER,
    material_type TEXT,
    url TEXT,
    description TEXT,
    status TEXT DEFAULT 'pending',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS content_calendar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER,
    platform TEXT,
    scheduled_at DATETIME,
    status TEXT DEFAULT 'scheduled',
    published_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS workflow_executions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    trigger TEXT,
    status TEXT DEFAULT 'pending',
    steps_json TEXT DEFAULT '[]',
    context_json TEXT DEFAULT '{}',
    error TEXT DEFAULT '',
    created_at REAL,
    started_at REAL DEFAULT 0,
    completed_at REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS event_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    source TEXT,
    data_json TEXT DEFAULT '{}',
    event_id TEXT,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS touchpoints (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    touchpoint_type TEXT NOT NULL,
    channel TEXT NOT NULL,
    campaign_id TEXT,
    timestamp TEXT NOT NULL,
    cost REAL DEFAULT 0,
    metadata TEXT
);
CREATE TABLE IF NOT EXISTS conversion_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    conversion_type TEXT NOT NULL,
    value REAL DEFAULT 0,
    timestamp TEXT NOT NULL,
    product_id TEXT,
    metadata TEXT
);
CREATE TABLE IF NOT EXISTS attribution_results (
    id TEXT PRIMARY KEY,
    model_type TEXT NOT NULL,
    channel TEXT NOT NULL,
    attributed_conversions INTEGER,
    attributed_revenue REAL,
    attribution_weight REAL,
    calculated_at TEXT NOT NULL,
    metadata TEXT
);
CREATE TABLE IF NOT EXISTS approval_requests (
    id TEXT PRIMARY KEY,
    agent TEXT NOT NULL,
    action_type TEXT NOT NULL,
    description TEXT,
    params_json TEXT DEFAULT '{}',
    risk_level TEXT DEFAULT 'low',
    status TEXT DEFAULT 'pending',
    created_at REAL,
    resolved_at REAL DEFAULT 0,
    resolved_by TEXT,
    resolution_note TEXT
);
CREATE TABLE IF NOT EXISTS scrape_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    data_type TEXT,
    record_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'success',
    details TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS scraper_tasks (
    id TEXT PRIMARY KEY,
    name TEXT,
    urls TEXT,
    data_type TEXT DEFAULT 'products',
    interval_seconds INTEGER DEFAULT 3600,
    platform TEXT,
    active INTEGER DEFAULT 1,
    last_run TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS platform_credentials (
    platform TEXT PRIMARY KEY,
    credentials TEXT,
    access_token TEXT,
    refresh_token TEXT,
    token_expires_at TEXT,
    last_sync TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    platform TEXT,
    price REAL,
    competitor_price REAL,
    source TEXT DEFAULT 'scraper',
    recorded_at TEXT DEFAULT (datetime('now'))
);

-- N1: Agent 反馈表(Continuous Learning 闭环)
-- 存储用户对 Agent 回复的反馈(点赞/点踩/采纳/拒绝),用于 ProceduralMemory 回流和 Prompt 优化
CREATE TABLE IF NOT EXISTS agent_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    user_id TEXT DEFAULT 'default_user',
    agent_name TEXT NOT NULL,
    intent TEXT,
    user_input TEXT,
    agent_summary TEXT,
    feedback_type TEXT NOT NULL,  -- thumbs_up / thumbs_down / adopted / rejected
    comment TEXT,                 -- 用户可选的文字说明
    created_at REAL NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);

-- N2: Palantir Ontology 实体关系表
-- 存储"动态发现"的实体间关系(ontology.yaml 中 kind=dynamic 的关系)
-- kind=foreign_key 的关系直接通过 SQL JOIN 查询,不写入本表
CREATE TABLE IF NOT EXISTS entity_relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,         -- 源实体类型(如 product)
    source_id TEXT NOT NULL,           -- 源实体主键值(如 product_id)
    target_type TEXT NOT NULL,         -- 目标实体类型(如 supplier)
    target_id TEXT NOT NULL,           -- 目标实体主键值
    link_type TEXT NOT NULL,           -- 关系类型(对应 ontology.yaml link_types.name)
    confidence REAL DEFAULT 1.0,       -- 关系置信度(0-1,运行时推断的关系可能 <1)
    source TEXT DEFAULT 'inferred',    -- 关系来源(manual/inferred/imported)
    metadata_json TEXT DEFAULT '{}',   -- 关系附带的元数据(如推断依据)
    created_at REAL NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);

-- ============================================================
-- v2.1.0 新增表(Skill Market + Benchmark + Agentic Landing Page)
-- ============================================================

-- M1: Skill Market 主表(已发布的 Skill:builtin + market + cloned)
CREATE TABLE IF NOT EXISTS skill_market (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    skill_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT,
    tags TEXT DEFAULT '[]',
    creator TEXT NOT NULL,
    version TEXT NOT NULL DEFAULT '1.0',
    source TEXT NOT NULL DEFAULT 'builtin',
    skill_yaml TEXT NOT NULL,
    skill_body TEXT NOT NULL,
    references_json TEXT DEFAULT '{}',
    status TEXT DEFAULT 'published',
    usage_count INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    failure_count INTEGER DEFAULT 0,
    success_rate REAL DEFAULT 1.0,
    avg_rating REAL DEFAULT 0,
    rating_count INTEGER DEFAULT 0,
    cloned_from TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- M1: Skill 版本历史(同一 skill_id 多版本)
CREATE TABLE IF NOT EXISTS skill_market_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    skill_id TEXT NOT NULL,
    version TEXT NOT NULL,
    skill_yaml TEXT NOT NULL,
    skill_body TEXT NOT NULL,
    changelog TEXT,
    created_by TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(skill_id, version)
);

-- M1: Skill 使用日志(用于 success_rate 计算)
CREATE TABLE IF NOT EXISTS skill_usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    skill_id TEXT NOT NULL,
    session_id TEXT,
    user_id TEXT,
    success INTEGER NOT NULL,
    feedback_type TEXT,
    duration_ms INTEGER,
    error_msg TEXT,
    created_at REAL NOT NULL
);

-- M2: 行业基准线(三级类目 × 地域 × 时段 × 指标)
CREATE TABLE IF NOT EXISTS industry_benchmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    category_l3 TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'global',
    time_bucket TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    p25 REAL,
    p50 REAL,
    p75 REAL,
    p90 REAL,
    sample_size INTEGER NOT NULL DEFAULT 0,
    source TEXT DEFAULT 'aggregated',
    updated_at REAL NOT NULL,
    UNIQUE(category_l3, region, time_bucket, metric_name, tenant_id)
);

-- M3: Agentic Landing Page(给 AI Agent 看的商品信息页)
CREATE TABLE IF NOT EXISTS agentic_landing_pages (
    landing_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    product_id TEXT NOT NULL,
    structured_jsonld TEXT NOT NULL,
    natural_language_tags TEXT DEFAULT '[]',
    image_descriptions TEXT DEFAULT '[]',
    target_audience TEXT,
    primary_selling_points TEXT DEFAULT '[]',
    secondary_selling_points TEXT DEFAULT '[]',
    usage_scenarios TEXT DEFAULT '[]',
    faqs TEXT DEFAULT '[]',
    version INTEGER DEFAULT 1,
    generated_by TEXT DEFAULT 'llm',
    generated_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_customer_messages_session ON customer_messages(session_id);
CREATE INDEX IF NOT EXISTS idx_customer_tickets_session ON customer_tickets(session_id);
CREATE INDEX IF NOT EXISTS idx_ad_metrics_campaign ON ad_metrics(campaign_id);
CREATE INDEX IF NOT EXISTS idx_ad_metrics_date ON ad_metrics(date);
CREATE INDEX IF NOT EXISTS idx_optimization_logs_campaign ON optimization_logs(campaign_id);
CREATE INDEX IF NOT EXISTS idx_negative_keywords_campaign ON negative_keywords(campaign_id);
CREATE INDEX IF NOT EXISTS idx_inventory_product ON inventory(product_id);
CREATE INDEX IF NOT EXISTS idx_inventory_status ON inventory(status);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_platform ON orders(platform);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_sales_forecast_product ON sales_forecast(product_id);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_product ON purchase_orders(product_id);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_status ON purchase_orders(status);
CREATE INDEX IF NOT EXISTS idx_products_platform ON products(platform);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_competitor_analysis_product ON competitor_analysis(product_id);
CREATE INDEX IF NOT EXISTS idx_trend_data_keyword ON trend_data(keyword);
CREATE INDEX IF NOT EXISTS idx_content_topics_status ON content_topics(status);
CREATE INDEX IF NOT EXISTS idx_content_scripts_topic ON content_scripts(topic_id);
CREATE INDEX IF NOT EXISTS idx_content_calendar_script ON content_calendar(script_id);
CREATE INDEX IF NOT EXISTS idx_event_history_type ON event_history(event_type);
CREATE INDEX IF NOT EXISTS idx_event_history_created ON event_history(created_at);
CREATE INDEX IF NOT EXISTS idx_touchpoints_user ON touchpoints(user_id);
CREATE INDEX IF NOT EXISTS idx_touchpoints_campaign ON touchpoints(campaign_id);
CREATE INDEX IF NOT EXISTS idx_conversion_events_user ON conversion_events(user_id);
CREATE INDEX IF NOT EXISTS idx_attribution_results_model ON attribution_results(model_type);
CREATE INDEX IF NOT EXISTS idx_approval_requests_status ON approval_requests(status);
CREATE INDEX IF NOT EXISTS idx_scrape_history_source ON scrape_history(source);
CREATE INDEX IF NOT EXISTS idx_scrape_history_created ON scrape_history(created_at);
CREATE INDEX IF NOT EXISTS idx_scraper_tasks_platform ON scraper_tasks(platform);
CREATE INDEX IF NOT EXISTS idx_price_history_product ON price_history(product_id, platform, recorded_at);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_session ON agent_feedback(session_id);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_agent ON agent_feedback(agent_name, feedback_type);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_user ON agent_feedback(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_entity_relations_source ON entity_relations(source_type, source_id);
CREATE INDEX IF NOT EXISTS idx_entity_relations_target ON entity_relations(target_type, target_id);
CREATE INDEX IF NOT EXISTS idx_entity_relations_link ON entity_relations(link_type);
CREATE INDEX IF NOT EXISTS idx_entity_relations_tenant ON entity_relations(tenant_id);

-- v2.1.0 新增索引
CREATE INDEX IF NOT EXISTS idx_skill_market_category ON skill_market(tenant_id, category);
CREATE INDEX IF NOT EXISTS idx_skill_market_name ON skill_market(tenant_id, name);
CREATE INDEX IF NOT EXISTS idx_skill_market_source ON skill_market(tenant_id, source);
CREATE INDEX IF NOT EXISTS idx_skill_usage_log_skill ON skill_usage_log(skill_id, created_at);
CREATE INDEX IF NOT EXISTS idx_benchmarks_lookup ON industry_benchmarks(tenant_id, category_l3, region, metric_name);
CREATE INDEX IF NOT EXISTS idx_landing_product ON agentic_landing_pages(tenant_id, product_id);
"""


class DatabaseManager:
    """统一数据库管理器（单例 + 线程安全 + WAL模式 + 连接生命周期管理）"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls, db_path: str = None):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, db_path: str = None):
        if self._initialized:
            # 校验 db_path 一致性，防止单例忽略后续 db_path 参数
            new_path = db_path or settings.db_path
            if new_path and self.db_path and new_path != self.db_path:
                logger.warning(f"DatabaseManager db_path mismatch: existing={self.db_path}, requested={new_path}")
            return
        self.db_path = db_path or settings.db_path
        dir_path = os.path.dirname(self.db_path)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        self._local = threading.local()
        self._conn_registry: dict = {}
        self._registry_lock = threading.Lock()
        self._init_db()
        self._initialized = True

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path)
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=5000")
            self._local.conn.execute("PRAGMA foreign_keys=ON")
            with self._registry_lock:
                self._conn_registry[threading.get_ident()] = self._local.conn
        return self._local.conn

    @contextmanager
    def get_connection(self):
        """公共连接上下文管理器：异常时回滚"""
        conn = self._get_conn()
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise

    def _init_db(self):
        conn = self._get_conn()
        conn.executescript(ALL_TABLES_SQL)
        from services.feature_schema import migrate
        migrate(conn)
        conn.executescript(INDEX_SQL)
        conn.commit()
        logger.info("DatabaseManager initialized with all tables and indexes (WAL mode)")

    def close(self):
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None

    def close_all(self):
        with self._registry_lock:
            for tid, conn in list(self._conn_registry.items()):
                try:
                    conn.close()
                except Exception:
                    pass
            self._conn_registry.clear()
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn = None

    @classmethod
    def reset(cls):
        if cls._instance is not None:
            try:
                cls._instance.close_all()
            except Exception:
                pass
            cls._instance = None


class VectorStore:
    """SQLite + sqlite-vec vector storage for comment embeddings (thread-safe)"""

    def __init__(self, db_path: str = None):
        db_path = db_path or settings.vec_db_path
        dir_path = os.path.dirname(db_path)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        self.db_path = db_path
        self._local = threading.local()
        self._init_db()

    def _get_conn(self):
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path)
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=5000")
            self._local.conn.enable_load_extension(True)
            try:
                import sqlite_vec
                sqlite_vec.load(self._local.conn)
            except ImportError:
                pass
            finally:
                # 确保扩展加载状态被关闭，避免影响后续操作
                try:
                    self._local.conn.enable_load_extension(False)
                except Exception:
                    pass
        return self._local.conn

    def _init_db(self):
        conn = self._get_conn()
        vec_loaded = False
        try:
            import sqlite_vec
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
            vec_loaded = True
            logger.info("sqlite-vec extension loaded successfully")
        except ImportError:
            logger.warning("sqlite-vec not installed, using fallback FTS search")
        except Exception as e:
            logger.warning(f"sqlite-vec load failed: {e}")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY,
                platform TEXT NOT NULL,
                author TEXT NOT NULL,
                content TEXT NOT NULL,
                language TEXT DEFAULT 'en',
                sentiment TEXT DEFAULT 'neutral',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                replied BOOLEAN DEFAULT FALSE,
                reply_draft TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS embeddings (
                id TEXT PRIMARY KEY,
                comment_id TEXT NOT NULL,
                embedding BLOB NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (comment_id) REFERENCES comments(id)
            )
        """)

        if vec_loaded:
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS vec_comments
                USING vec0(
                    embedding float[768]
                )
            """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()
        logger.info("VectorStore initialized (WAL mode)")

    def insert_comment(self, comment: dict) -> str:
        conn = self._get_conn()
        comment_id = comment.get("id", f"cmt_{uuid.uuid4().hex[:12]}")
        conn.execute(
            """INSERT OR REPLACE INTO comments
               (id, platform, author, content, language, sentiment, timestamp, replied, reply_draft)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                comment_id,
                comment.get("platform", "tiktok"),
                comment.get("author", ""),
                comment.get("content", ""),
                comment.get("language", "en"),
                comment.get("sentiment", "neutral"),
                comment.get("timestamp", datetime.utcnow().isoformat()),
                comment.get("replied", False),
                comment.get("reply_draft"),
            )
        )
        conn.commit()
        return comment_id

    def store_embedding(self, comment_id: str, embedding: list[float]):
        conn = self._get_conn()
        vec_bytes = struct.pack(f"{len(embedding)}f", *embedding)
        conn.execute(
            "INSERT OR REPLACE INTO embeddings (id, comment_id, embedding) VALUES (?, ?, ?)",
            (f"emb_{comment_id}", comment_id, vec_bytes)
        )
        conn.commit()

    def search_similar_comments(self, embedding: list[float], top_k: int = 5) -> list[dict]:
        conn = self._get_conn()
        vec_bytes = struct.pack(f"{len(embedding)}f", *embedding)
        cursor = conn.execute(
            """SELECT c.id, c.content, c.sentiment, c.platform, c.language
               FROM comments c
               JOIN embeddings e ON c.id = e.comment_id
               ORDER BY vec_distance_cosine(e.embedding, ?) ASC
               LIMIT ?""",
            (vec_bytes, top_k)
        )
        rows = cursor.fetchall()
        return [
            {"id": row[0], "content": row[1], "sentiment": row[2], "platform": row[3], "language": row[4]}
            for row in rows
        ]

    def get_comments(self, platform: str = "all", sentiment: str = "all", limit: int = 50) -> list[dict]:
        conn = self._get_conn()
        query = "SELECT * FROM comments WHERE 1=1"
        params = []

        if platform != "all":
            query += " AND platform = ?"
            params.append(platform)
        if sentiment != "all":
            query += " AND sentiment = ?"
            params.append(sentiment)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def comment_exists(self, comment_id: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute("SELECT 1 FROM comments WHERE id = ? LIMIT 1", (comment_id,))
        return cursor.fetchone() is not None

    def update_comment_reply(self, comment_id: str, reply_draft: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute(
            "UPDATE comments SET reply_draft = ? WHERE id = ?",
            (reply_draft, comment_id)
        )
        conn.commit()
        return cursor.rowcount > 0

    def mark_comment_replied(self, comment_id: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute(
            "UPDATE comments SET replied = 1 WHERE id = ?",
            (comment_id,)
        )
        conn.commit()
        return cursor.rowcount > 0

    def log_agent_action(self, agent_id: str, action: str, status: str, detail: str = None):
        conn = self._get_conn()
        conn.execute(
            "INSERT INTO agent_logs (agent_id, action, status, detail) VALUES (?, ?, ?, ?)",
            (agent_id, action, status, detail)
        )
        conn.commit()

    def get_agent_logs(self, agent: str = "all", limit: int = 50) -> list[dict]:
        conn = self._get_conn()
        query = "SELECT * FROM agent_logs WHERE 1=1"
        params = []
        if agent != "all":
            query += " AND agent_id = ?"
            params.append(agent)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def save_chat_message(self, session_id: str, role: str, content: str):
        conn = self._get_conn()
        conn.execute(
            "INSERT INTO chat_memory (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content)
        )
        conn.commit()

    def get_chat_history(self, session_id: str, limit: int = 20) -> list[dict]:
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM chat_memory WHERE session_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (session_id, limit)
        )
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        rows.reverse()
        return rows

    def close(self):
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None
        logger.info("VectorStore connection closed")

    def health_check(self) -> bool:
        """向量库连通性检查，返回 True 表示可正常访问"""
        try:
            conn = self._get_conn()
            conn.execute("SELECT 1")
            return True
        except Exception:
            return False


class Database:
    """SQLite relational database for structured data (thread-safe, WAL mode)"""

    def __init__(self, db_path: str = None):
        self._mgr = DatabaseManager(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        return self._mgr._get_conn()

    def get_connection(self):
        """委托给 DatabaseManager.get_connection"""
        return self._mgr.get_connection()

    def get_agents(self) -> list[dict]:
        conn = self._get_conn()
        cursor = conn.execute("SELECT * FROM agents")
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for row in rows:
            row["config"] = json.loads(row.get("config", "{}"))
        return rows

    def upsert_agent(self, agent: dict):
        conn = self._get_conn()
        conn.execute(
            """INSERT OR REPLACE INTO agents (id, name, description, enabled, status, config)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                agent["id"],
                agent["name"],
                agent.get("description", ""),
                agent.get("enabled", False),
                agent.get("status", "stopped"),
                json.dumps(agent.get("config", {})),
            )
        )
        conn.commit()

    def get_trigger_last_triggered(self, trigger_name: str) -> float | None:
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT last_triggered_at FROM trigger_history WHERE trigger_name = ?",
            (trigger_name,)
        )
        row = cursor.fetchone()
        if row:
            dt = datetime.fromisoformat(row[0])
            return dt.timestamp()
        return None

    def record_trigger(self, trigger_name: str, data: dict = None):
        conn = self._get_conn()
        now = datetime.utcnow().isoformat()
        data_json = json.dumps(data) if data else None
        conn.execute(
            """INSERT INTO trigger_history (trigger_name, last_triggered_at, trigger_count, last_data, is_active)
               VALUES (?, ?, 1, ?, TRUE)
               ON CONFLICT(trigger_name) DO UPDATE SET
                   last_triggered_at = excluded.last_triggered_at,
                   trigger_count = trigger_count + 1,
                   last_data = excluded.last_data,
                   is_active = TRUE""",
            (trigger_name, now, data_json)
        )
        conn.commit()

    def is_trigger_active(self, trigger_name: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT is_active FROM trigger_history WHERE trigger_name = ?",
            (trigger_name,)
        )
        row = cursor.fetchone()
        if row:
            return bool(row[0])
        return False

    def reset_trigger_active(self, trigger_name: str):
        conn = self._get_conn()
        conn.execute(
            "UPDATE trigger_history SET is_active = FALSE WHERE trigger_name = ?",
            (trigger_name,)
        )
        conn.commit()

    def close(self):
        self._mgr.close()


vector_store = VectorStore()
database = Database()
