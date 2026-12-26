"""Additive, idempotent migrations for customer assistance and selection."""

SQL = """
CREATE TABLE IF NOT EXISTS customer_message_requests (
    session_id TEXT NOT NULL, request_key TEXT NOT NULL, fingerprint TEXT NOT NULL, message_id INTEGER NOT NULL,
    PRIMARY KEY(session_id,request_key), FOREIGN KEY(message_id) REFERENCES customer_messages(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS customer_policies (
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT '', market TEXT NOT NULL DEFAULT '', language TEXT NOT NULL,
    version TEXT NOT NULL, source TEXT NOT NULL, effective_from TEXT NOT NULL,
    effective_until TEXT, status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_assist_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, session_id TEXT NOT NULL,
    kind TEXT NOT NULL, edited_reply TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '',
    context_version TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(run_id, kind)
);
CREATE TABLE IF NOT EXISTS selection_candidates (
    id TEXT PRIMARY KEY, payload_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS selection_trials (
    id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, snapshot_json TEXT NOT NULL,
    plan_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL,
    UNIQUE(candidate_id, status)
);
CREATE INDEX IF NOT EXISTS idx_customer_policies_scope ON customer_policies(platform,market,language,status);
"""


def migrate(conn):
    for table, columns in {
        "customer_sessions": {"customer_id": "TEXT DEFAULT ''", "order_id": "TEXT DEFAULT ''", "market": "TEXT DEFAULT ''"},
        "customer_tickets": {"handoff_json": "TEXT DEFAULT '{}'", "due_at": "TEXT", "source_run_id": "TEXT"},
        "products": {"currency": "TEXT", "market": "TEXT DEFAULT ''", "source": "TEXT DEFAULT ''"},
    }.items():
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    conn.executescript(SQL)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ticket_run ON customer_tickets(source_run_id) WHERE source_run_id IS NOT NULL")
