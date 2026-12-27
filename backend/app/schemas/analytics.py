from datetime import datetime

from pydantic import BaseModel


class AnalyticsSummary(BaseModel):
    total_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    completed_tasks: int
    archived_tasks: int
    overdue_tasks: int
    completion_rate: float
    avg_priority_score: float
    total_estimated_minutes_pending: int
    streak_days: int


class CategoryBreakdownItem(BaseModel):
    category: str
    total: int
    pending: int
    completed: int


class PriorityBreakdownItem(BaseModel):
    priority: str
    total: int
    pending: int
    completed: int


class StatusBreakdownItem(BaseModel):
    status: str
    count: int


class DailyTrendPoint(BaseModel):
    date: str
    created: int
    completed: int


class UpcomingDeadlineItem(BaseModel):
    id: int
    title: str
    category: str
    priority: str
    status: str
    priority_score: float
    deadline: datetime
    is_overdue: bool


class AnalyticsOverviewResponse(BaseModel):
    days: int
    summary: AnalyticsSummary
    category_distribution: list[CategoryBreakdownItem]
    priority_distribution: list[PriorityBreakdownItem]
    status_distribution: list[StatusBreakdownItem]
    daily_trend: list[DailyTrendPoint]
    upcoming_deadlines: list[UpcomingDeadlineItem]
