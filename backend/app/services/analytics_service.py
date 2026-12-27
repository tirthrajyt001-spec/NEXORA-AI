from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.db.models.task import Task, TaskStatus
from app.db.models.task_event import TaskEvent, TaskEventType
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnalyticsSummary,
    CategoryBreakdownItem,
    DailyTrendPoint,
    PriorityBreakdownItem,
    StatusBreakdownItem,
    UpcomingDeadlineItem,
)
from app.services.task_service import compute_priority_score


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _to_local_date_str(value: datetime, tz: timezone) -> str:
    return (_as_utc(value) or value).astimezone(tz).date().isoformat()


def _compute_streak(completed_dates: set[str], today_local: datetime) -> int:
    """Count consecutive local days ending today (or yesterday) with >=1 completed task."""
    if not completed_dates:
        return 0
    cursor = today_local.date()
    if cursor.isoformat() not in completed_dates:
        cursor = cursor - timedelta(days=1)
        if cursor.isoformat() not in completed_dates:
            return 0
    streak = 0
    while cursor.isoformat() in completed_dates:
        streak += 1
        cursor = cursor - timedelta(days=1)
    return streak


class AnalyticsService:
    """Server-side productivity analytics powered by Pandas and NumPy (strictly user-scoped)."""

    def __init__(self, db: Session, clock: Callable[[], datetime] = utc_now) -> None:
        self.db = db
        self.clock = clock

    def get_overview(
        self,
        *,
        user_id: int,
        days: int = 14,
        tz_offset_minutes: int = 0,
    ) -> AnalyticsOverviewResponse:
        now = _as_utc(self.clock()) or utc_now()
        user_tz = timezone(timedelta(minutes=tz_offset_minutes))
        now_local = now.astimezone(user_tz)

        tasks = list(
            self.db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
        )
        events = list(
            self.db.execute(
                select(TaskEvent).where(TaskEvent.user_id == user_id)
            ).scalars().all()
        )

        # Build zero-filled daily trend window in the caller's timezone (e.g. IST +330).
        end_date = now_local.date()
        start_date = end_date - timedelta(days=days - 1)
        date_index = pd.date_range(start=start_date, end=end_date, freq="D").strftime("%Y-%m-%d")
        trend_df = pd.DataFrame(
            {"date": date_index, "created": 0, "completed": 0}
        ).set_index("date")

        completed_dates: set[str] = set()
        if events:
            ev_df = pd.DataFrame(
                [
                    {
                        "event_type": ev.event_type,
                        "date": _to_local_date_str(ev.occurred_at or now, user_tz),
                    }
                    for ev in events
                ]
            )
            created_counts = (
                ev_df[ev_df["event_type"] == TaskEventType.CREATED.value]
                .groupby("date")
                .size()
            )
            completed_events = ev_df[ev_df["event_type"] == TaskEventType.COMPLETED.value]
            completed_counts = completed_events.groupby("date").size()
            completed_dates.update(completed_events["date"].tolist())

            for dt, count in created_counts.items():
                if dt in trend_df.index:
                    trend_df.loc[dt, "created"] = int(count)
            for dt, count in completed_counts.items():
                if dt in trend_df.index:
                    trend_df.loc[dt, "completed"] = int(count)

        if not tasks:
            return AnalyticsOverviewResponse(
                days=days,
                summary=AnalyticsSummary(
                    total_tasks=0,
                    pending_tasks=0,
                    in_progress_tasks=0,
                    completed_tasks=0,
                    archived_tasks=0,
                    overdue_tasks=0,
                    completion_rate=0.0,
                    avg_priority_score=0.0,
                    total_estimated_minutes_pending=0,
                    streak_days=0,
                ),
                category_distribution=[],
                priority_distribution=[],
                status_distribution=[
                    StatusBreakdownItem(status=s.value, count=0) for s in TaskStatus
                ],
                daily_trend=[
                    DailyTrendPoint(
                        date=str(dt),
                        created=int(row["created"]),
                        completed=int(row["completed"]),
                    )
                    for dt, row in trend_df.iterrows()
                ],
                upcoming_deadlines=[],
            )

        rows = []
        for task in tasks:
            deadline_utc = _as_utc(task.deadline)
            is_pending = task.status in (TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value)
            is_overdue = bool(is_pending and deadline_utc is not None and deadline_utc < now)
            live_score = compute_priority_score(
                priority=task.priority,
                deadline=deadline_utc,
                status=task.status,
                now=now,
            )
            rows.append(
                {
                    "id": task.id,
                    "title": task.title,
                    "category": task.category,
                    "priority": task.priority,
                    "status": task.status,
                    "priority_score": live_score,
                    "estimated_minutes": int(task.estimated_minutes or 0),
                    "deadline": deadline_utc,
                    "is_pending": is_pending,
                    "is_completed": task.status == TaskStatus.COMPLETED.value,
                    "is_overdue": is_overdue,
                }
            )
        df = pd.DataFrame(rows)

        total_tasks = int(len(df))
        pending_tasks = int(df["is_pending"].sum())
        in_progress_tasks = int((df["status"] == TaskStatus.IN_PROGRESS.value).sum())
        completed_tasks = int(df["is_completed"].sum())
        archived_tasks = int((df["status"] == TaskStatus.ARCHIVED.value).sum())
        overdue_tasks = int(df["is_overdue"].sum())

        denom = max(1, total_tasks - archived_tasks)
        completion_rate = round(float((completed_tasks / denom) * 100.0), 1)

        pending_scores = df.loc[df["is_pending"], "priority_score"].to_numpy(dtype=float)
        avg_priority = round(float(np.mean(pending_scores)), 2) if pending_scores.size else 0.0
        est_minutes_pending = int(df.loc[df["is_pending"], "estimated_minutes"].sum())

        cat_grp = (
            df.groupby("category")
            .agg(
                total=("id", "count"),
                pending=("is_pending", "sum"),
                completed=("is_completed", "sum"),
            )
            .sort_values("total", ascending=False)
            .reset_index()
        )
        category_distribution = [
            CategoryBreakdownItem(
                category=str(r["category"]),
                total=int(r["total"]),
                pending=int(r["pending"]),
                completed=int(r["completed"]),
            )
            for _, r in cat_grp.iterrows()
        ]

        priority_order = ["critical", "high", "medium", "low"]
        pri_grp = df.groupby("priority").agg(
            total=("id", "count"),
            pending=("is_pending", "sum"),
            completed=("is_completed", "sum"),
        )
        priority_distribution = [
            PriorityBreakdownItem(
                priority=pri,
                total=int(pri_grp.loc[pri, "total"]) if pri in pri_grp.index else 0,
                pending=int(pri_grp.loc[pri, "pending"]) if pri in pri_grp.index else 0,
                completed=int(pri_grp.loc[pri, "completed"]) if pri in pri_grp.index else 0,
            )
            for pri in priority_order
        ]

        status_counts = df["status"].value_counts().to_dict()
        status_distribution = [
            StatusBreakdownItem(status=s.value, count=int(status_counts.get(s.value, 0)))
            for s in TaskStatus
        ]

        upcoming_candidates = [r for r in rows if r["is_pending"] and r["deadline"] is not None]
        upcoming_candidates.sort(key=lambda r: (r["deadline"], -r["priority_score"], r["id"]))
        upcoming_deadlines = [
            UpcomingDeadlineItem(
                id=r["id"],
                title=r["title"],
                category=r["category"],
                priority=r["priority"],
                status=r["status"],
                priority_score=r["priority_score"],
                deadline=r["deadline"],
                is_overdue=r["is_overdue"],
            )
            for r in upcoming_candidates[:6]
        ]

        return AnalyticsOverviewResponse(
            days=days,
            summary=AnalyticsSummary(
                total_tasks=total_tasks,
                pending_tasks=pending_tasks,
                in_progress_tasks=in_progress_tasks,
                completed_tasks=completed_tasks,
                archived_tasks=archived_tasks,
                overdue_tasks=overdue_tasks,
                completion_rate=completion_rate,
                avg_priority_score=avg_priority,
                total_estimated_minutes_pending=est_minutes_pending,
                streak_days=_compute_streak(completed_dates, now_local),
            ),
            category_distribution=category_distribution,
            priority_distribution=priority_distribution,
            status_distribution=status_distribution,
            daily_trend=[
                DailyTrendPoint(
                    date=str(dt),
                    created=int(row["created"]),
                    completed=int(row["completed"]),
                )
                for dt, row in trend_df.iterrows()
            ],
            upcoming_deadlines=upcoming_deadlines,
        )
