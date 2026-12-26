"""SQLite task queue with fenced leases, ordered events and immutable inputs."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager


TERMINAL = {"completed", "failed", "cancelled", "verification_required"}


class LeaseLost(RuntimeError):
    pass


def dumps(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)


class RunStore:
    def __init__(self, db_path=None):
        if db_path is None:
            from models.database import DatabaseManager
            db_path = DatabaseManager().db_path
        self.db_path = db_path
        with self.connection() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                    owner TEXT NOT NULL, session_id TEXT NOT NULL, mode TEXT NOT NULL,
                    prompt TEXT NOT NULL, context_json TEXT NOT NULL, budget_json TEXT NOT NULL,
                    status TEXT NOT NULL, checkpoint_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT NOT NULL DEFAULT '{}', error TEXT NOT NULL DEFAULT '',
                    lease_owner TEXT, lease_until REAL, cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL,
                    version TEXT NOT NULL DEFAULT 'runtime-v1'
                );
                CREATE INDEX IF NOT EXISTS idx_agent_runs_queue ON agent_runs(status, lease_until, created_at);
                CREATE INDEX IF NOT EXISTS idx_agent_runs_owner ON agent_runs(owner, created_at);
                CREATE TABLE IF NOT EXISTS run_events (
                    run_id TEXT NOT NULL, seq INTEGER NOT NULL, payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL, PRIMARY KEY(run_id, seq)
                );
                CREATE TABLE IF NOT EXISTS run_artifacts (
                    id TEXT PRIMARY KEY, run_id TEXT NOT NULL, kind TEXT NOT NULL,
                    content_json TEXT NOT NULL, created_at REAL NOT NULL
                );
            """)
            if "event_key" not in {row[1] for row in c.execute("PRAGMA table_info(run_events)")}:
                c.execute("ALTER TABLE run_events ADD COLUMN event_key TEXT")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_run_event_keys ON run_events(run_id,event_key) WHERE event_key IS NOT NULL")

    @contextmanager
    def connection(self):
        c = sqlite3.connect(self.db_path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA busy_timeout=10000")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def _decode(self, row):
        if row is None:
            return None
        item = dict(row)
        for name in ("context", "budget", "checkpoint", "result"):
            item[name] = json.loads(item.pop(name + "_json"))
        return item

    def _event(self, c, run_id, kind, data, event_key=None):
        if event_key is not None:
            previous = c.execute("SELECT seq FROM run_events WHERE run_id=? AND event_key=?", (run_id, event_key)).fetchone()
            if previous:
                return previous[0]
        seq = c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM run_events WHERE run_id=?", (run_id,)).fetchone()[0]
        c.execute("INSERT INTO run_events(run_id,seq,payload_json,created_at,event_key) VALUES (?,?,?,?,?)",
                  (run_id, seq, dumps({"type": kind, **data}), time.time(), event_key))
        return seq

    def create(self, *, owner, session_id, prompt, context=None, mode="chat", request_key, budget=None):
        if mode not in {"chat", "replenishment", "customer_assist", "product_selection"}:
            raise ValueError("unsupported run mode")
        payload = {"owner": owner, "session_id": session_id, "prompt": prompt,
                   "context": context or {}, "mode": mode, "budget": budget or {}}
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        key = hashlib.sha256(dumps([owner, request_key]).encode()).hexdigest()
        now = time.time()
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM agent_runs WHERE request_key=?", (key,)).fetchone()
            if row:
                if row["fingerprint"] != fingerprint:
                    raise ValueError("同一请求编号不能用于不同任务")
                return self._decode(row)
            run_id = uuid.uuid4().hex
            c.execute("""INSERT INTO agent_runs
                (id,request_key,fingerprint,owner,session_id,mode,prompt,context_json,budget_json,status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,'queued',?,?)""",
                (run_id, key, fingerprint, owner, session_id, mode, prompt, dumps(context or {}), dumps(budget or {}), now, now))
            self._event(c, run_id, "run", {"run_id": run_id, "status": "queued"})
            return self._decode(c.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone())

    def get(self, run_id, owner=None):
        with self.connection() as c:
            row = c.execute("SELECT * FROM agent_runs WHERE id=?" + (" AND owner=?" if owner is not None else ""),
                            (run_id, owner) if owner is not None else (run_id,)).fetchone()
            return self._decode(row)

    @staticmethod
    def _filters(owner, status=None, search="", session_id=None, mode=None):
        clauses, args = ["owner=?"], [owner]
        if status:
            clauses.append("status=?")
            args.append(status)
        if search:
            clauses.append("(instr(lower(prompt),lower(?))>0 OR instr(lower(id),lower(?))>0)")
            args.extend([search, search])
        if session_id is not None:
            clauses.append("session_id=?")
            args.append(session_id)
        if mode is not None:
            clauses.append("mode=?")
            args.append(mode)
        return " AND ".join(clauses), args

    def list(self, owner, limit=50, offset=0, status=None, search="", session_id=None, mode=None):
        where, args = self._filters(owner, status, search, session_id, mode)
        with self.connection() as c:
            return [self._decode(row) for row in c.execute(
                f"SELECT * FROM agent_runs WHERE {where} ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
                (*args, limit, offset))]

    def count(self, owner, status=None, search="", session_id=None, mode=None):
        where, args = self._filters(owner, status, search, session_id, mode)
        with self.connection() as c:
            return c.execute(f"SELECT count(*) FROM agent_runs WHERE {where}", args).fetchone()[0]

    def claim(self, lease_seconds=120):
        now = time.time()
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("""SELECT * FROM agent_runs WHERE version='runtime-v1' AND
                (status='queued' OR (status='running' AND lease_until<?)) ORDER BY created_at LIMIT 1""", (now,)).fetchone()
            if not row:
                return None
            owner = uuid.uuid4().hex
            run = self._decode(row)
            if run["checkpoint"].get("write_started") and run["status"] == "running":
                # No replay of an in-flight mutation, even if a previous worker died.
                c.execute("UPDATE agent_runs SET status='verification_required',lease_owner=NULL,lease_until=NULL,error=?,updated_at=? WHERE id=?",
                          ("写操作进程中断，请核验执行回执", now, run["id"]))
                self._event(c, run["id"], "error", {"content": "写操作结果需要核验", "status": "verification_required"})
                return None
            if run["cancel_requested"]:
                c.execute("UPDATE agent_runs SET status='cancelled',lease_owner=NULL,lease_until=NULL,updated_at=? WHERE id=?", (now, run["id"]))
                self._event(c, run["id"], "cancelled", {"run_id": run["id"]})
                return None
            c.execute("UPDATE agent_runs SET status='running',lease_owner=?,lease_until=?,updated_at=? WHERE id=?",
                      (owner, now + lease_seconds, now, run["id"]))
            self._event(c, run["id"], "progress", {"content": "正在执行任务", "recovered": run["status"] == "running"})
            return self._decode(c.execute("SELECT * FROM agent_runs WHERE id=?", (run["id"],)).fetchone())

    def _check_lease(self, c, run_id, lease):
        row = c.execute("SELECT * FROM agent_runs WHERE id=? AND lease_owner=? AND status='running' AND lease_until>?",
                        (run_id, lease, time.time())).fetchone()
        if not row:
            raise LeaseLost("任务执行租约已失效")
        return row

    def heartbeat(self, run_id, lease, seconds=120):
        with self.connection() as c:
            updated = c.execute("UPDATE agent_runs SET lease_until=? WHERE id=? AND lease_owner=? AND status='running' AND lease_until>?",
                                (time.time() + seconds, run_id, lease, time.time()))
            if updated.rowcount != 1:
                raise LeaseLost("任务执行租约已失效")

    def checkpoint(self, run_id, lease, data):
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = self._check_lease(c, run_id, lease)
            existing = json.loads(row["checkpoint_json"])
            # Handler checkpoints cannot discard the runtime's cumulative budget ledger.
            data = {**data}
            for field in ("runtime_usage", "provenance"):
                if field in existing:
                    data[field] = existing[field]
            c.execute("UPDATE agent_runs SET checkpoint_json=?,updated_at=? WHERE id=?", (dumps(data), time.time(), run_id))

    def usage(self, run_id, lease, session):
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = self._check_lease(c, run_id, lease)
            data = json.loads(row["checkpoint_json"])
            data["runtime_usage"] = {"calls": session.calls, "tool_calls": session.tool_calls, "tokens": session.tokens}
            data["provenance"] = session.provenance
            c.execute("UPDATE agent_runs SET checkpoint_json=?,updated_at=? WHERE id=?", (dumps(data), time.time(), run_id))

    def emit(self, run_id, kind, data, lease=None, event_key=None):
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if lease:
                self._check_lease(c, run_id, lease)
            return self._event(c, run_id, kind, data, event_key)

    def finish(self, run_id, lease, status, result=None, error=""):
        if status not in TERMINAL | {"waiting_approval"}:
            raise ValueError("invalid final status")
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = self._check_lease(c, run_id, lease)
            if row["cancel_requested"] and not json.loads(row["checkpoint_json"]).get("write_started"):
                status = "cancelled"
            c.execute("UPDATE agent_runs SET status=?,result_json=?,error=?,lease_owner=NULL,lease_until=NULL,updated_at=? WHERE id=?",
                      (status, dumps(result or {}), error, time.time(), run_id))
            kind = "done" if status == "completed" else "error" if status in {"failed", "verification_required"} else status
            self._event(c, run_id, kind, {"run_id": run_id, "status": status,
                                        "full_text": (result or {}).get("summary", ""), "content": error})

    def cancel(self, run_id, owner):
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM agent_runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
            if row is None:
                raise KeyError(run_id)
            if row["status"] in TERMINAL:
                return self._decode(row)
            status = "cancelled" if row["status"] != "running" else "running"
            c.execute("UPDATE agent_runs SET cancel_requested=1,status=?,updated_at=? WHERE id=?", (status, time.time(), run_id))
            self._event(c, run_id, "progress" if status == "running" else "cancelled",
                        {"content": "取消已请求，已发出的操作仍需核验", "run_id": run_id})
        return self.get(run_id, owner)

    def approve(self, run_id, owner, approved=True):
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM agent_runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
            if row is None:
                raise KeyError(run_id)
            if row["status"] != "waiting_approval":
                raise ValueError("任务当前不在等待审批状态")
            data = json.loads(row["checkpoint_json"])
            data["approved"] = approved
            c.execute("UPDATE agent_runs SET status=?,checkpoint_json=?,updated_at=? WHERE id=?",
                      ("queued" if approved else "cancelled", dumps(data), time.time(), run_id))
            self._event(c, run_id, "progress" if approved else "cancelled",
                        {"content": "已批准，等待执行和核验" if approved else "已拒绝", "run_id": run_id})
        return self.get(run_id, owner)

    def events(self, run_id, after=0, limit=200):
        with self.connection() as c:
            return [{**json.loads(row["payload_json"]), "seq": row["seq"], "created_at": row["created_at"]} for row in c.execute(
                "SELECT seq,payload_json,created_at FROM run_events WHERE run_id=? AND seq>? ORDER BY seq LIMIT ?", (run_id, after, limit))]

    def artifact(self, run_id, kind, content, lease=None):
        artifact_id = uuid.uuid4().hex
        with self.connection() as c:
            if lease:
                self._check_lease(c, run_id, lease)
            c.execute("INSERT INTO run_artifacts VALUES (?,?,?,?,?)", (artifact_id, run_id, kind, dumps(content), time.time()))
        return artifact_id

    def artifacts(self, run_id):
        with self.connection() as c:
            return [{"id": row["id"], "kind": row["kind"], "created_at": row["created_at"]} for row in c.execute(
                "SELECT id,kind,created_at FROM run_artifacts WHERE run_id=? ORDER BY created_at", (run_id,))]

    def read_artifact(self, run_id, artifact_id):
        with self.connection() as c:
            row = c.execute("SELECT content_json FROM run_artifacts WHERE run_id=? AND id=?", (run_id, artifact_id)).fetchone()
            return json.loads(row[0]) if row else None
