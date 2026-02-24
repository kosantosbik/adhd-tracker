from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import List, Tuple

import pytz


@dataclass(frozen=True)
class TaskTemplate:
    base_id: str
    title: str
    start_t: time
    deadline_t: time


def _parse_hhmm(s: str) -> time:
    hh, mm = s.split(":")
    return time(hour=int(hh), minute=int(mm))


def load_daily_tasks(file_path: str, day: date) -> Tuple[pytz.BaseTzInfo, List[TaskTemplate]]:
    """
    Reads tasks.json and returns task templates for a given day.
    Called at midnight to create/schedule today's tasks.
    """
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    tz = pytz.timezone(raw.get("timezone", "UTC"))

    templates: List[TaskTemplate] = []
    for item in raw.get("daily", []):
        templates.append(
            TaskTemplate(
                base_id=str(item["id"]),
                title=str(item["title"]),
                start_t=_parse_hhmm(item["start"]),
                deadline_t=_parse_hhmm(item["deadline"]),
            )
        )
    return tz, templates


def instantiate_for_day(tz: pytz.BaseTzInfo, day: date, tpl: TaskTemplate) -> Tuple[str, datetime, datetime]:
    """
    Returns (instance_id, start_dt, deadline_dt) timezone-aware.
    """
    start_naive = datetime.combine(day, tpl.start_t)
    deadline_naive = datetime.combine(day, tpl.deadline_t)

    start_dt = tz.localize(start_naive)
    deadline_dt = tz.localize(deadline_naive)

    # If someone sets deadline earlier than start (cross-midnight), push deadline to next day:
    if deadline_dt <= start_dt:
        deadline_dt = tz.localize(datetime.combine(day, tpl.deadline_t))  # same day
        deadline_dt = deadline_dt.replace(day=deadline_dt.day)  # no-op; keep explicit
        # Better: add 1 day (safe):
        from datetime import timedelta
        deadline_dt = deadline_dt + timedelta(days=1)

    instance_id = f"{tpl.base_id}:{day.isoformat()}"
    return instance_id, start_dt, deadline_dt
