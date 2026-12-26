"""Local customer records. Saving a message is not sending it to a platform."""
import json
import hashlib
import uuid
from datetime import datetime, timezone
from models.database import DatabaseManager


def now():
    return datetime.now(timezone.utc).isoformat()


def rows(cursor):
    keys = [d[0] for d in cursor.description]
    return [dict(zip(keys, row)) for row in cursor.fetchall()]


class CustomerServiceDB:
    def __init__(self, manager=None):
        self._mgr = manager or DatabaseManager()

    def _get_conn(self):
        return self._mgr._get_conn()

    @staticmethod
    def session_view(item):
        return {**item, "id": item["session_id"], "email": item.get("customer_email") or "",
                "customer_name": item.get("customer_name") or "未命名客户", "platform": item.get("platform") or "",
                "customer_id": item.get("customer_id") or "", "order_id": item.get("order_id") or "", "market": item.get("market") or "",
                "last_message_at": item.get("last_message_at") or item["updated_at"]}

    def create_session(self, customer_name, customer_email="", platform="", customer_id="", market=""):
        session_id = f"cs_{uuid.uuid4().hex[:12]}"
        with self._mgr.get_connection() as conn:
            conn.execute("""INSERT INTO customer_sessions
                (session_id,customer_name,customer_email,platform,customer_id,market) VALUES (?,?,?,?,?,?)""",
                (session_id, customer_name, customer_email, platform, customer_id, market))
            conn.commit()
        return session_id

    def get_session(self, session_id):
        items = rows(self._get_conn().execute("SELECT * FROM customer_sessions WHERE session_id=?", (session_id,)))
        if not items:
            raise LookupError("会话不存在")
        return self.session_view(items[0])

    def get_sessions(self, status="all", limit=50):
        query = """SELECT s.*, (SELECT MAX(created_at) FROM customer_messages m
                   WHERE m.session_id=s.session_id) AS last_message_at FROM customer_sessions s"""
        args = []
        if status != "all":
            query += " WHERE s.status=?"
            args.append(status)
        query += " ORDER BY s.updated_at DESC,s.id DESC LIMIT ?"
        return [self.session_view(s) for s in rows(self._get_conn().execute(query, (*args, limit)))]

    def get_messages(self, session_id):
        self.get_session(session_id)
        return [{**m, "id": str(m["id"]), "role": "user" if m["role"] == "customer" else m["role"],
                 "delivery_status": "sent" if m["sent"] else "saved"}
                for m in rows(self._get_conn().execute(
                    "SELECT * FROM customer_messages WHERE session_id=? ORDER BY id", (session_id,)))]

    def add_message(self, session_id, role, content, language="en", ai_suggested_reply="", expected_version=None,
                    request_key=None, source_run_id=None):
        with self._mgr.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self.get_session(session_id)
            fingerprint = hashlib.sha256(json.dumps([session_id, role, content, language, source_run_id], ensure_ascii=False).encode()).hexdigest()
            if request_key:
                previous = conn.execute("SELECT fingerprint,message_id FROM customer_message_requests WHERE session_id=? AND request_key=?", (session_id, request_key)).fetchone()
                if previous:
                    if previous[0] != fingerprint:
                        raise ValueError("同一保存请求不能用于不同消息")
                    conn.commit()
                    return {"status": "saved", "message_id": str(previous[1]), "sent": False}
            if expected_version is not None:
                from services.customer_assist import build_context
                if build_context(session_id)["context_version"] != expected_version:
                    raise ValueError("会话、订单或政策已变化，请重新生成建议")
            cur = conn.execute("""INSERT INTO customer_messages
                (session_id,role,content,language,ai_suggested_reply,sent) VALUES (?,?,?,?,?,0)""",
                (session_id, role, content, language, ai_suggested_reply))
            conn.execute("UPDATE customer_sessions SET updated_at=CURRENT_TIMESTAMP WHERE session_id=?", (session_id,))
            if request_key:
                conn.execute("INSERT INTO customer_message_requests VALUES (?,?,?,?)", (session_id, request_key, fingerprint, cur.lastrowid))
            conn.commit()
        return {"status": "saved", "message_id": str(cur.lastrowid), "sent": False}

    def bind_order(self, session_id, order_id, customer_id):
        with self._mgr.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            session = self.get_session(session_id)
            orders = rows(conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)))
            if not orders:
                raise LookupError("订单不存在")
            order = orders[0]
            if not customer_id or order["customer_id"] != customer_id or (session["customer_id"] and session["customer_id"] != customer_id):
                raise ValueError("买家标识与会话或订单不匹配，不能关联")
            if session["platform"] and (order.get("platform") or "").lower() != session["platform"].lower():
                raise ValueError("会话与订单的平台不一致")
            conn.execute("UPDATE customer_sessions SET customer_id=?,order_id=?,updated_at=CURRENT_TIMESTAMP WHERE session_id=?",
                         (customer_id, order_id, session_id))
            conn.commit()
        return self.get_session(session_id)

    def create_ticket(self, session_id, subject, priority="normal", assigned_to="", handoff=None, due_at=None, source_run_id=None):
        with self._mgr.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self.get_session(session_id)
            if handoff and handoff.get("context_version"):
                from services.customer_assist import build_context
                if build_context(session_id)["context_version"] != handoff["context_version"]:
                    raise ValueError("会话、订单或政策已变化，请重新生成交接包")
            if source_run_id:
                previous = conn.execute("SELECT ticket_id,subject,assigned_to FROM customer_tickets WHERE source_run_id=?", (source_run_id,)).fetchone()
                if previous:
                    if previous[1:] != (subject, assigned_to):
                        raise ValueError("该建议已有交接工单，请在原工单中处理")
                    conn.commit()
                    return previous[0]
            ticket_id = f"TKT-{uuid.uuid4().hex[:10].upper()}"
            conn.execute("""INSERT INTO customer_tickets
                (ticket_id,session_id,subject,priority,assigned_to,handoff_json,due_at,source_run_id) VALUES (?,?,?,?,?,?,?,?)""",
                (ticket_id, session_id, subject, priority, assigned_to, json.dumps(handoff or {}, ensure_ascii=False), due_at, source_run_id))
            conn.commit()
        return ticket_id

    def resolve_ticket(self, ticket_id):
        with self._mgr.get_connection() as conn:
            cur = conn.execute("UPDATE customer_tickets SET status='resolved',resolved_at=CURRENT_TIMESTAMP WHERE ticket_id=?", (ticket_id,))
            if not cur.rowcount:
                raise LookupError("工单不存在")
            conn.commit()

    def get_tickets(self):
        return [{**t, "id": t["ticket_id"], "handoff": json.loads(t.get("handoff_json") or "{}")}
                for t in rows(self._get_conn().execute("SELECT * FROM customer_tickets ORDER BY id DESC"))]

    def get_stats(self):
        conn = self._get_conn()
        total, active = conn.execute("SELECT COUNT(*),COALESCE(SUM(status='active'),0) FROM customer_sessions").fetchone()
        total_messages, today = conn.execute("SELECT COUNT(*),COALESCE(SUM(date(created_at)=date('now')),0) FROM customer_messages").fetchone()
        tickets, resolved, open_tickets = conn.execute("SELECT COUNT(*),COALESCE(SUM(status='resolved'),0),COALESCE(SUM(status!='resolved'),0) FROM customer_tickets").fetchone()
        response = conn.execute("""SELECT AVG((julianday(m.created_at)-julianday((SELECT u.created_at
            FROM customer_messages u WHERE u.session_id=m.session_id AND u.id<m.id AND u.role IN ('user','customer')
            ORDER BY u.id DESC LIMIT 1)))*1440) FROM customer_messages m
            WHERE m.sent=1 AND m.role IN ('agent','assistant')""").fetchone()[0]
        return {"total_sessions": total, "active_sessions": active, "total_messages": total_messages,
                "today_messages": today, "avg_response_time": round(response, 2) if response is not None else None,
                "total_tickets": tickets, "resolved_tickets": resolved, "open_tickets": open_tickets,
                "window_timezone": "UTC", "delivery_capability": "local_only"}


customer_service_db = CustomerServiceDB()
