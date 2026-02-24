from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional


@dataclass
class TaskInstance:
    instance_id: str          # unique per day, e.g. "water:2026-02-23"
    base_id: str              # e.g. "water"
    title: str
    start_dt: datetime
    deadline_dt: datetime
    done: bool = False
    done_at: Optional[datetime] = None


class TaskStore:
    """
    Minimal store. Replace with SQLite for persistence.
    """
    def __init__(self) -> None:
        self._tasks: Dict[str, TaskInstance] = {}

    def upsert(self, t: TaskInstance) -> None:
        self._tasks[t.instance_id] = t

    def get(self, instance_id: str) -> Optional[TaskInstance]:
        return self._tasks.get(instance_id)

    def mark_done(self, instance_id: str, when: datetime) -> bool:
        t = self._tasks.get(instance_id)
        if not t:
            return False
        t.done = True
        t.done_at = when
        return True
