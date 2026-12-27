from sqlalchemy import Select, asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.models.task import Task, TaskPriority, TaskStatus

SORT_COLUMNS = {
    "created_at": Task.created_at,
    "updated_at": Task.updated_at,
    "deadline": Task.deadline,
    "priority_score": Task.priority_score,
    "title": Task.title,
}


class TaskRepository:
    """Data access layer for Tasks — every query enforces strict user_id scoping."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id_for_user(self, *, task_id: int, user_id: int) -> Task | None:
        stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_many_by_ids_for_user(self, *, task_ids: list[int], user_id: int) -> dict[int, Task]:
        if not task_ids:
            return {}
        stmt = select(Task).where(Task.user_id == user_id, Task.id.in_(task_ids))
        tasks = self.db.execute(stmt).scalars().all()
        return {task.id: task for task in tasks}

    def list_for_user(
        self,
        *,
        user_id: int,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        category: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        filters = [Task.user_id == user_id]

        if status is not None:
            filters.append(Task.status == status.value)
        if priority is not None:
            filters.append(Task.priority == priority.value)
        if category:
            filters.append(func.lower(Task.category) == category.strip().lower())
        if search:
            term = f"%{search.strip().lower()}%"
            filters.append(
                or_(
                    func.lower(Task.title).like(term),
                    func.lower(func.coalesce(Task.description, "")).like(term),
                    func.lower(Task.tags_json).like(term),
                )
            )

        count_stmt = select(func.count(Task.id)).where(*filters)
        total = int(self.db.execute(count_stmt).scalar_one())

        column = SORT_COLUMNS.get(sort_by, Task.created_at)
        order_expr = asc(column) if sort_order == "asc" else desc(column)

        stmt: Select[tuple[Task]] = (
            select(Task)
            .where(*filters)
            .order_by(order_expr, desc(Task.id))
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.execute(stmt).scalars().all())
        return items, total

    def create(self, task: Task) -> Task:
        self.db.add(task)
        self.db.flush()
        return task

    def save(self, task: Task) -> Task:
        self.db.add(task)
        self.db.flush()
        return task

    def delete(self, task: Task) -> None:
        self.db.delete(task)
        self.db.flush()
