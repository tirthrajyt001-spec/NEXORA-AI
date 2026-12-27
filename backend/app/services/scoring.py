"""Single shared heuristic priority scoring function for NEXORA AI.

Formula (exact match to code & docs):
    If status in {completed, archived}: score = 0.0
    Else:
        score = PRIORITY_BASE_SCORE[priority]   # low=1.0, medium=2.0, high=3.0, critical=4.0
              + deadline_urgency_bonus          # overdue=+3.0, <=24h=+2.0, <=72h=+1.25, <=168h=+0.5, else=0.0
              + status_modifier                 # in_progress=+0.5, todo=0.0

NOTE: `estimated_minutes` is tracked for analytics only (not weighted here).
Graph-based blocked penalties are NOT implemented.
"""

from datetime import datetime, timezone

from app.db.base import utc_now
from app.db.models.task import PRIORITY_BASE_SCORE, TaskPriority, TaskStatus


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite may return naive datetimes; normalize them back to timezone-aware UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def compute_priority_score(
    priority: TaskPriority | str,
    deadline: datetime | None,
    status: TaskStatus | str,
    now: datetime | None = None,
) -> float:
    """Compute a deterministic heuristic urgency score at timestamp `now` (UTC)."""
    status_enum = status if isinstance(status, TaskStatus) else TaskStatus(status)
    if status_enum in (TaskStatus.COMPLETED, TaskStatus.ARCHIVED):
        return 0.0

    priority_enum = priority if isinstance(priority, TaskPriority) else TaskPriority(priority)
    score = PRIORITY_BASE_SCORE.get(priority_enum, 2.0)

    if deadline is not None:
        ref_now = as_utc(now) or utc_now()
        hours_remaining = (as_utc(deadline) - ref_now).total_seconds() / 3600.0
        if hours_remaining < 0:
            score += 3.0
        elif hours_remaining <= 24:
            score += 2.0
        elif hours_remaining <= 72:
            score += 1.25
        elif hours_remaining <= 168:
            score += 0.5

    if status_enum == TaskStatus.IN_PROGRESS:
        score += 0.5

    return round(score, 2)
