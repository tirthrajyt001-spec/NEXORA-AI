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


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _compute_streak(completed_dates: set[str], today_utc: datetime) -> int:
    """Count consecutive UTC days ending today (or yesterday) with >=1 completed task."""
    if not completed_dates:
        return 0
    cursor = today_utc.date()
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

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_overview(self, *, user_id: int, days: int = 14) -> AnalyticsOverviewResponse:
        now = utc_now()
        tasks = list(
            self.db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
        )
        events = list(
            self.db.execute(
                select(TaskEvent).where(TaskEvent.user_id == user_id)
            ).scalars().all()
        )

        # Build zero-filled daily trend window using Pandas date_range.
        end_date = now.date()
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
                        "date": (_as_utc(ev.occurred_at) or now).date().isoformat(),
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

        # Handle brand-new user with zero tasks cleanly.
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
            rows.append(
                {
                    "id": task.id,
                    "title": task.title,
                    "category": task.category,
                    "priority": task.priority,
                    "status": task.status,
                    "priority_score": float(task.priority_score),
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

        # Category distribution via Pandas groupby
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

        # Priority distribution ordered consistently
        priority_order = ["critical", "high", "medium", "low"]
        pri_grp = (
            df.groupby("priority")
            .agg(
                total=("id", "count"),
                pending=("is_pending", "sum"),
                completed=("is_completed", "sum"),
            )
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

        # Status distribution
        status_counts = df["status"].value_counts().to_dict()
        status_distribution = [
            StatusBreakdownItem(status=s.value, count=int(status_counts.get(s.value, 0)))
            for s in TaskStatus
        ]

        # Upcoming deadlines (pending tasks with deadline, nearest first, max 6)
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
                streak_days=_compute_streak(completed_dates, now),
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
