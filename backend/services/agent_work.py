"""Durable business-facing agent work records."""
import json, uuid
from datetime import datetime, timezone
from models.database import DatabaseManager

VALID = {"analysis", "draft", "pending_approval", "running", "manual_required", "verification_required", "verified", "failed", "cancelled"}
class AgentWorkStore:
 def __init__(self):
  self.db=DatabaseManager(); self._schema()
 def _schema(self):
  with self.db.get_connection() as c:
   c.execute("CREATE TABLE IF NOT EXISTS agent_work (id TEXT PRIMARY KEY, session_id TEXT NOT NULL, user_id TEXT NOT NULL, agent TEXT, status TEXT NOT NULL, input TEXT NOT NULL, context_json TEXT NOT NULL, result_json TEXT, assignee TEXT, actor TEXT, manual_proof TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
   c.execute("CREATE INDEX IF NOT EXISTS idx_agent_work_session ON agent_work(session_id, updated_at)"); c.commit()
 def create(self, session_id, user_id, prompt, context=None, agent="general"):
  now=datetime.now(timezone.utc).isoformat(); item={"id":uuid.uuid4().hex,"session_id":session_id,"user_id":user_id,"agent":agent,"status":"running","input":prompt,"context_json":json.dumps(context or {},ensure_ascii=False),"created_at":now,"updated_at":now}
  with self.db.get_connection() as c: c.execute("INSERT INTO agent_work(id,session_id,user_id,agent,status,input,context_json,created_at,updated_at) VALUES(:id,:session_id,:user_id,:agent,:status,:input,:context_json,:created_at,:updated_at)",item); c.commit()
  return self.get(item["id"])
 def finish(self,id,result,status="analysis"):
  if status not in VALID: raise ValueError("invalid status")
  with self.db.get_connection() as c: c.execute("UPDATE agent_work SET status=?,result_json=?,updated_at=? WHERE id=?",(status,json.dumps(result,ensure_ascii=False),datetime.now(timezone.utc).isoformat(),id)); c.commit()
  return self.get(id)
 def update(self,id,**fields):
  status=fields.get("status");
  if status and status not in VALID: raise ValueError("invalid status")
  allowed={k:v for k,v in fields.items() if k in {"status","assignee","actor","manual_proof"} and v is not None};
  if not allowed: raise ValueError("no update")
  allowed["updated_at"]=datetime.now(timezone.utc).isoformat(); sets=','.join(f'{k}=?' for k in allowed)
  with self.db.get_connection() as c: c.execute(f"UPDATE agent_work SET {sets} WHERE id=?",(*allowed.values(),id)); c.commit()
  return self.get(id)
 def get(self,id):
  with self.db.get_connection() as c:
   cur=c.execute("SELECT * FROM agent_work WHERE id=?",(id,)); row=cur.fetchone()
   if not row:return None
   d=dict(zip([x[0] for x in cur.description],row)); d["context"]=json.loads(d.pop("context_json") or '{}'); d["result"]=json.loads(d.pop("result_json") or '{}'); return d
 def list(self,session_id):
  with self.db.get_connection() as c:
   cur=c.execute("SELECT * FROM agent_work WHERE session_id=? ORDER BY updated_at DESC LIMIT 100",(session_id,)); return [self.get(r[0]) for r in cur.fetchall()]
agent_work_store=AgentWorkStore()
