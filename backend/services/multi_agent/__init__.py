import asyncio
import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable
from loguru import logger


class TaskStatus(str, Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_CLARIFICATION = "needs_clarification"


@dataclass
class CollaborationMessage:
    id: str
    sender: str
    receiver: str
    content: str
    task_id: str = ""
    artifacts: dict = field(default_factory=dict)
    request_action: str = ""
    timestamp: float = field(default_factory=time.time)


class SharedBlackboard:
    """共享黑板：Agent 之间共享状态和数据"""

    def __init__(self):
        self._facts: dict[str, Any] = {}
        self._artifacts: dict[str, Any] = {}
        self._decision_log: list[dict] = []
        self._context: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    async def write_fact(self, key: str, value: Any, source: str):
        async with self._lock:
            self._facts[key] = value
            self._decision_log.append({
                "action": "write_fact",
                "key": key,
                "source": source,
                "timestamp": time.time(),
            })
            logger.debug(f"[Blackboard] {source} wrote fact: {key}")

    async def write_artifact(self, key: str, value: Any, source: str):
        async with self._lock:
            self._artifacts[key] = value
            logger.debug(f"[Blackboard] {source} wrote artifact: {key}")

    async def write_context(self, key: str, value: Any):
        async with self._lock:
            self._context[key] = value

    async def read_fact(self, key: str) -> Any:
        async with self._lock:
            return self._facts.get(key)

    async def get_all_facts(self) -> dict:
        async with self._lock:
            return dict(self._facts)

    async def get_context_snapshot(self) -> dict:
        async with self._lock:
            return {
                "facts": dict(self._facts),
                "artifacts": dict(self._artifacts),
                "context": dict(self._context),
            }

    async def get_decision_log(self, limit: int = 20) -> list[dict]:
        async with self._lock:
            return self._decision_log[-limit:]