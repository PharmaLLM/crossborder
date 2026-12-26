import time
from datetime import datetime, timedelta
from loguru import logger
from models.database import DatabaseManager, vector_store


class DataCleanupService:

    def __init__(self):
        self._db = DatabaseManager()

    def cleanup(self, retention_days: int = 90):
        cutoff_iso = (datetime.utcnow() - timedelta(days=retention_days)).isoformat()
        cutoff_ts = (datetime.utcnow() - timedelta(days=retention_days)).timestamp()
        agent_logs_deleted = 0
        events_deleted = 0

        # agent_logs 表位于 VectorStore 数据库中
        try:
            vec_conn = vector_store._get_conn()
            cursor = vec_conn.execute("DELETE FROM agent_logs WHERE created_at < ?", (cutoff_iso,))
            agent_logs_deleted = cursor.rowcount
            vec_conn.commit()
        except Exception as e:
            logger.warning(f"Failed to cleanup agent_logs in vector_store: {e}")

        # event_history 表位于主数据库
        try:
            conn = self._db._get_conn()
            cursor = conn.execute("DELETE FROM event_history WHERE created_at < ?", (cutoff_ts,))
            events_deleted = cursor.rowcount
            conn.commit()
        except Exception as e:
            logger.warning(f"Failed to cleanup event_history: {e}")

        logger.info(f"Data cleanup completed: {agent_logs_deleted} agent_logs, {events_deleted} events removed (>{retention_days}d old)")
        return {"agent_logs_deleted": agent_logs_deleted, "events_deleted": events_deleted, "retention_days": retention_days}


data_cleanup = DataCleanupService()
