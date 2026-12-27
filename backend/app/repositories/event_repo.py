from sqlalchemy.orm import Session

from app.db.models.task_event import TaskEvent, TaskEventType


class EventRepository:
    """Data access layer for recording user-scoped task lifecycle events."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def log_event(
        self,
        *,
        user_id: int,
        task_id: int | None,
        event_type: TaskEventType,
        category_snapshot: str,
    ) -> TaskEvent:
        event = TaskEvent(
            user_id=user_id,
            task_id=task_id,
            event_type=event_type.value,
            category_snapshot=category_snapshot,
        )
        self.db.add(event)
        self.db.flush()
        return event
