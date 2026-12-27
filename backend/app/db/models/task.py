import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.task_event import TaskEvent
    from app.db.models.user import User


class TaskPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskStatus(str, enum.Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"


PRIORITY_BASE_SCORE: dict[TaskPriority, float] = {
    TaskPriority.LOW: 1.0,
    TaskPriority.MEDIUM: 2.0,
    TaskPriority.HIGH: 3.0,
    TaskPriority.CRITICAL: 4.0,
}


class Task(TimestampMixin, Base):
    """User-owned task record structured for CRUD, ML classification, and DSA scoring."""

    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_status_deadline", "user_id", "status", "deadline"),
        Index("ix_tasks_user_category", "user_id", "category"),
        Index("ix_tasks_user_priority", "user_id", "priority"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, default=None, nullable=True)

    # Category supports manual values now and TF-IDF + Naive Bayes predictions in Day 2.
    category: Mapped[str] = mapped_column(String(60), default="General", nullable=False)
    ml_confidence: Mapped[float | None] = mapped_column(Float, default=None, nullable=True)
    category_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    priority: Mapped[str] = mapped_column(
        String(20),
        default=TaskPriority.MEDIUM.value,
        nullable=False,
    )
    priority_score: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        default=TaskStatus.TODO.value,
        nullable=False,
    )
    estimated_minutes: Mapped[int | None] = mapped_column(Integer, default=None, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
    )
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
    )

    owner: Mapped["User"] = relationship(back_populates="tasks")
    events: Mapped[list["TaskEvent"]] = relationship(back_populates="task")
