import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.base import utc_now
from app.db.models.category_feedback import CategoryFeedback
from app.db.models.task import Task, TaskPriority, TaskStatus
from app.db.models.task_event import TaskEvent, TaskEventType
from app.dsa import UndoEntry
from app.ml.classifier import ModelUnavailableError, task_classifier
from app.ml.recommender import find_similar_tasks, recommend_personalized_tasks
from app.repositories.event_repo import EventRepository
from app.repositories.task_repo import TaskRepository
from app.schemas.dsa import (
    NextTaskResponse,
    PrioritizedTasksResponse,
    RecommendationItem,
    RecommendationsResponse,
    UndoHistoryItem,
    UndoHistoryResponse,
    UndoResultResponse,
)
from app.schemas.ml import (
    PersonalizedRecommendationsResponse,
    SimilarityRecommendationDTO,
    SimilarTasksResponse,
)
from app.schemas.task import TaskCreate, TaskListResponse, TaskResponse, TaskUpdate
from app.services.dsa_service import dsa_registry
from app.services.scoring import as_utc, compute_priority_score

_COMPARABLE_FIELDS = (
    "title",
    "description",
    "category",
    "priority",
    "status",
    "estimated_minutes",
    "deadline",
    "tags_json",
)


def _snapshot_task(
    task: Task,
    *,
    linked_event_ids: list[int] | None = None,
    linked_feedback_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Capture complete DB column snapshot for safe Stack-based undo restoration."""
    return {
        "id": task.id,
        "user_id": task.user_id,
        "title": task.title,
        "description": task.description,
        "category": task.category,
        "ml_confidence": task.ml_confidence,
        "category_overridden": task.category_overridden,
        "priority": task.priority,
        "priority_score": task.priority_score,
        "status": task.status,
        "estimated_minutes": task.estimated_minutes,
        "deadline": as_utc(task.deadline),
        "tags_json": task.tags_json,
        "completed_at": as_utc(task.completed_at),
        "created_at": as_utc(task.created_at),
        "updated_at": as_utc(task.updated_at),
        "linked_event_ids": linked_event_ids or [],
        "linked_feedback_ids": linked_feedback_ids or [],
    }


def _apply_snapshot(task: Task, snapshot: dict[str, Any]) -> None:
    task.title = snapshot["title"]
    task.description = snapshot["description"]
    task.category = snapshot["category"]
    task.ml_confidence = snapshot["ml_confidence"]
    task.category_overridden = snapshot["category_overridden"]
    task.priority = snapshot["priority"]
    task.priority_score = snapshot["priority_score"]
    task.status = snapshot["status"]
    task.estimated_minutes = snapshot["estimated_minutes"]
    task.deadline = snapshot["deadline"]
    task.tags_json = snapshot["tags_json"]
    task.completed_at = snapshot["completed_at"]


def _matches_snapshot_state(task: Task, expected: dict[str, Any]) -> bool:
    """Detect whether a task was mutated outside the undo stack after snapshot."""
    for field in _COMPARABLE_FIELDS:
        actual_val = getattr(task, field)
        expected_val = expected.get(field)
        if field == "deadline":
            if as_utc(actual_val) != as_utc(expected_val):
                return False
        elif actual_val != expected_val:
            return False
    return True


def _parse_tags_json(tags_json: str | None) -> list[str]:
    try:
        tags = json.loads(tags_json) if tags_json else []
        return tags if isinstance(tags, list) else []
    except json.JSONDecodeError:
        return []


def _task_to_recommender_dict(task: Task, now: datetime) -> dict[str, Any]:
    """Single shared converter feeding TF-IDF similarity and Top-K recommendation."""
    deadline_utc = as_utc(task.deadline)
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "tags": _parse_tags_json(task.tags_json),
        "priority_score": compute_priority_score(
            priority=task.priority,
            deadline=deadline_utc,
            status=task.status,
            now=now,
        ),
        "deadline": deadline_utc,
    }


class TaskService:
    """Business logic for strictly user-isolated task CRUD, DSA sync, and undo."""

    def __init__(self, db: Session, clock: Callable[[], datetime] = utc_now) -> None:
        self.db = db
        self.clock = clock
        self.task_repo = TaskRepository(db)
        self.event_repo = EventRepository(db)

    def _now(self) -> datetime:
        return as_utc(self.clock()) or utc_now()

    def create_task(self, *, user_id: int, payload: TaskCreate) -> TaskResponse:
        now = self._now()
        completed_at = now if payload.status == TaskStatus.COMPLETED else None
        priority_score = compute_priority_score(
            priority=payload.priority,
            deadline=payload.deadline,
            status=payload.status,
            now=now,
        )

        category = payload.category
        ml_confidence: float | None = None
        if payload.auto_classify:
            try:
                prediction = task_classifier.predict(
                    title=payload.title,
                    description=payload.description,
                    tags=payload.tags,
                )
                ml_confidence = prediction.confidence
                # Only auto-fill when confidence meets the train-OOF threshold.
                if not prediction.low_confidence:
                    category = prediction.category
            except (ModelUnavailableError, ValueError):
                category = payload.category
                ml_confidence = None

        task = Task(
            user_id=user_id,
            title=payload.title,
            description=payload.description,
            category=category,
            ml_confidence=ml_confidence,
            category_overridden=False,
            priority=payload.priority.value,
            priority_score=priority_score,
            status=payload.status.value,
            estimated_minutes=payload.estimated_minutes,
            deadline=payload.deadline,
            tags_json=json.dumps(payload.tags),
            completed_at=completed_at,
        )

        self.task_repo.create(task)
        self.event_repo.log_event(
            user_id=user_id,
            task_id=task.id,
            event_type=TaskEventType.CREATED,
            category_snapshot=task.category,
        )
        self.db.commit()
        self.db.refresh(task)

        # Atomic DSA update + undo snapshot under one registry lock after SQLite commit.
        dsa_registry.sync_upsert_and_push_undo(
            user_id=user_id,
            task=task,
            undo_entry=UndoEntry(
                action="create",
                task_id=task.id,
                description=f"Created task '{task.title}'",
                before_state=None,
                after_state=_snapshot_task(task),
            ),
            db=self.db,
            now=now,
        )
        return self._to_response(task, now=now)

    def list_tasks(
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
    ) -> TaskListResponse:
        now = self._now()
        tasks, total = self.task_repo.list_for_user(
            user_id=user_id,
            status=status,
            priority=priority,
            category=category,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        return TaskListResponse(
            items=[self._to_response(task, now=now) for task in tasks],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_task(self, *, user_id: int, task_id: int) -> TaskResponse:
        task = self._get_owned_task(user_id=user_id, task_id=task_id)
        return self._to_response(task, now=self._now())

    def update_task(
        self,
        *,
        user_id: int,
        task_id: int,
        payload: TaskUpdate,
        undo_action: str = "update",
    ) -> TaskResponse:
        now = self._now()
        task = self._get_owned_task(user_id=user_id, task_id=task_id)
        before_snapshot = _snapshot_task(task)
        fields = payload.model_fields_set
        previous_status = TaskStatus(task.status)

        if "title" in fields and payload.title is not None:
            task.title = payload.title
        if "description" in fields:
            task.description = payload.description
        if "category" in fields and payload.category is not None:
            task.category = payload.category
            task.category_overridden = True
        if "priority" in fields and payload.priority is not None:
            task.priority = payload.priority.value
        if "estimated_minutes" in fields:
            task.estimated_minutes = payload.estimated_minutes
        if "deadline" in fields:
            task.deadline = payload.deadline
        if "tags" in fields and payload.tags is not None:
            task.tags_json = json.dumps(payload.tags)

        event_type = TaskEventType.UPDATED
        if "status" in fields and payload.status is not None:
            new_status = payload.status
            task.status = new_status.value
            if new_status == TaskStatus.COMPLETED and previous_status != TaskStatus.COMPLETED:
                task.completed_at = now
                event_type = TaskEventType.COMPLETED
            elif new_status != TaskStatus.COMPLETED and previous_status == TaskStatus.COMPLETED:
                task.completed_at = None
                event_type = TaskEventType.REOPENED
            elif new_status != previous_status:
                event_type = TaskEventType.STATUS_CHANGED

        task.priority_score = compute_priority_score(
            priority=TaskPriority(task.priority),
            deadline=task.deadline,
            status=TaskStatus(task.status),
            now=now,
        )

        self.task_repo.save(task)
        self.event_repo.log_event(
            user_id=user_id,
            task_id=task.id,
            event_type=event_type,
            category_snapshot=task.category,
        )
        self.db.commit()
        self.db.refresh(task)

        label = "Completed" if undo_action == "complete" else "Updated"
        dsa_registry.sync_upsert_and_push_undo(
            user_id=user_id,
            task=task,
            undo_entry=UndoEntry(
                action=undo_action,
                task_id=task.id,
                description=f"{label} task '{before_snapshot['title']}'",
                before_state=before_snapshot,
                after_state=_snapshot_task(task),
            ),
            db=self.db,
            now=now,
        )
        return self._to_response(task, now=now)

    def complete_task(self, *, user_id: int, task_id: int) -> TaskResponse:
        return self.update_task(
            user_id=user_id,
            task_id=task_id,
            payload=TaskUpdate(status=TaskStatus.COMPLETED),
            undo_action="complete",
        )

    def delete_task(self, *, user_id: int, task_id: int) -> None:
        task = self._get_owned_task(user_id=user_id, task_id=task_id)

        # Capture linked event & feedback IDs so delete-undo can re-link them cleanly.
        linked_event_ids = list(
            self.db.execute(
                select(TaskEvent.id).where(
                    TaskEvent.user_id == user_id,
                    TaskEvent.task_id == task_id,
                )
            )
            .scalars()
            .all()
        )
        linked_feedback_ids = list(
            self.db.execute(
                select(CategoryFeedback.id).where(
                    CategoryFeedback.user_id == user_id,
                    CategoryFeedback.task_id == task_id,
                )
            )
            .scalars()
            .all()
        )
        before_snapshot = _snapshot_task(
            task,
            linked_event_ids=linked_event_ids,
            linked_feedback_ids=linked_feedback_ids,
        )
        category_snapshot = task.category

        self.event_repo.log_event(
            user_id=user_id,
            task_id=None,
            event_type=TaskEventType.DELETED,
            category_snapshot=category_snapshot,
        )
        self.task_repo.delete(task)
        self.db.commit()

        dsa_registry.sync_delete_and_push_undo(
            user_id=user_id,
            task_id=task_id,
            undo_entry=UndoEntry(
                action="delete",
                task_id=task_id,
                description=f"Deleted task '{before_snapshot['title']}'",
                before_state=before_snapshot,
                after_state=None,
            ),
            db=self.db,
        )

    # ------------------------------------------------------------------
    # DSA-powered endpoints (live-rescored Heap, Top-K Heap, Stack Undo)
    # ------------------------------------------------------------------

    def get_prioritized_tasks(self, *, user_id: int, limit: int = 20) -> PrioritizedTasksResponse:
        now = self._now()
        total_pending, ordered_ids = dsa_registry.prioritized_ids(
            user_id=user_id,
            limit=limit,
            db=self.db,
            now=now,
        )
        tasks_by_id = self.task_repo.get_many_by_ids_for_user(task_ids=ordered_ids, user_id=user_id)
        items = [
            self._to_response(tasks_by_id[tid], now=now)
            for tid in ordered_ids
            if tid in tasks_by_id
        ]
        return PrioritizedTasksResponse(
            total_pending=total_pending,
            returned=len(items),
            items=items,
        )

    def get_next_task(self, *, user_id: int) -> NextTaskResponse:
        now = self._now()
        total_pending, top_id = dsa_registry.next_task_id(
            user_id=user_id,
            db=self.db,
            now=now,
        )
        top_task: TaskResponse | None = None
        if top_id is not None:
            record = self.task_repo.get_by_id_for_user(task_id=top_id, user_id=user_id)
            if record is not None:
                top_task = self._to_response(record, now=now)
        return NextTaskResponse(total_pending=total_pending, task=top_task)

    def get_recommendations(self, *, user_id: int, k: int = 5) -> RecommendationsResponse:
        now = self._now()
        total_pending, top_ids = dsa_registry.top_k_ids(
            user_id=user_id,
            k=k,
            db=self.db,
            now=now,
        )
        tasks_by_id = self.task_repo.get_many_by_ids_for_user(task_ids=top_ids, user_id=user_id)
        items = [
            RecommendationItem(rank=rank, task=self._to_response(tasks_by_id[tid], now=now))
            for rank, tid in enumerate(top_ids, start=1)
            if tid in tasks_by_id
        ]
        return RecommendationsResponse(
            k=k,
            total_pending=total_pending,
            items=items,
        )

    def get_undo_history(self, *, user_id: int, limit: int = 10) -> UndoHistoryResponse:
        depth, max_size, entries = dsa_registry.undo_history(
            user_id=user_id,
            limit=limit,
            db=self.db,
        )
        return UndoHistoryResponse(
            depth=depth,
            max_size=max_size,
            items=[
                UndoHistoryItem(
                    action=entry.action,
                    task_id=entry.task_id,
                    description=entry.description,
                )
                for entry in entries
            ],
        )

    def undo_last_action(self, *, user_id: int) -> UndoResultResponse:
        now = self._now()
        entry = dsa_registry.pop_undo(user_id=user_id, db=self.db)
        if entry is None:
            raise NotFoundError("No task operations available to undo.")

        restored_response: TaskResponse | None = None

        if entry.action == "create":
            task = self.task_repo.get_by_id_for_user(task_id=entry.task_id, user_id=user_id)
            if task is None:
                raise ConflictError("Task created by that operation no longer exists.")
            self.event_repo.log_event(
                user_id=user_id,
                task_id=None,
                event_type=TaskEventType.UNDONE,
                category_snapshot=task.category,
            )
            self.task_repo.delete(task)
            self.db.commit()
            dsa_registry.sync_delete(user_id=user_id, task_id=entry.task_id, db=self.db)

        elif entry.action in ("update", "complete"):
            if entry.before_state is None or entry.after_state is None:
                raise ConflictError("Undo snapshot is incomplete.")
            task = self.task_repo.get_by_id_for_user(task_id=entry.task_id, user_id=user_id)
            if task is None:
                raise ConflictError("Cannot undo update because the task no longer exists.")
            if not _matches_snapshot_state(task, entry.after_state):
                raise ConflictError(
                    "Cannot undo because this task was modified after the recorded action."
                )
            _apply_snapshot(task, entry.before_state)
            task.priority_score = compute_priority_score(
                priority=task.priority,
                deadline=task.deadline,
                status=task.status,
                now=now,
            )
            self.task_repo.save(task)
            self.event_repo.log_event(
                user_id=user_id,
                task_id=task.id,
                event_type=TaskEventType.UNDONE,
                category_snapshot=task.category,
            )
            self.db.commit()
            self.db.refresh(task)
            dsa_registry.sync_upsert(user_id=user_id, task=task, db=self.db, now=now)
            restored_response = self._to_response(task, now=now)

        elif entry.action == "delete":
            if entry.before_state is None:
                raise ConflictError("Undo snapshot is missing deleted task state.")
            snap = entry.before_state
            # Guard against SQLite INTEGER PRIMARY KEY reuse after deletion.
            desired_id: int | None = snap["id"]
            if desired_id is not None and self.db.get(Task, desired_id) is not None:
                desired_id = None

            restored_kwargs: dict[str, Any] = {
                "user_id": user_id,
                "title": snap["title"],
                "description": snap["description"],
                "category": snap["category"],
                "ml_confidence": snap["ml_confidence"],
                "category_overridden": snap["category_overridden"],
                "priority": snap["priority"],
                "priority_score": compute_priority_score(
                    priority=snap["priority"],
                    deadline=snap["deadline"],
                    status=snap["status"],
                    now=now,
                ),
                "status": snap["status"],
                "estimated_minutes": snap["estimated_minutes"],
                "deadline": snap["deadline"],
                "tags_json": snap["tags_json"],
                "completed_at": snap["completed_at"],
                "created_at": snap["created_at"] or now,
                "updated_at": now,
            }
            if desired_id is not None:
                restored_kwargs["id"] = desired_id

            restored = Task(**restored_kwargs)
            self.task_repo.create(restored)

            # Re-link prior events and ML feedback rows that became NULL via ON DELETE SET NULL.
            event_ids = snap.get("linked_event_ids") or []
            if event_ids:
                for ev in self.db.execute(
                    select(TaskEvent).where(
                        TaskEvent.user_id == user_id,
                        TaskEvent.id.in_(event_ids),
                    )
                ).scalars():
                    ev.task_id = restored.id

            feedback_ids = snap.get("linked_feedback_ids") or []
            if feedback_ids:
                for fb in self.db.execute(
                    select(CategoryFeedback).where(
                        CategoryFeedback.user_id == user_id,
                        CategoryFeedback.id.in_(feedback_ids),
                    )
                ).scalars():
                    fb.task_id = restored.id

            self.event_repo.log_event(
                user_id=user_id,
                task_id=restored.id,
                event_type=TaskEventType.UNDONE,
                category_snapshot=restored.category,
            )
            self.db.commit()
            self.db.refresh(restored)
            dsa_registry.sync_upsert(user_id=user_id, task=restored, db=self.db, now=now)
            restored_response = self._to_response(restored, now=now)

        remaining, _, _ = dsa_registry.undo_history(user_id=user_id, limit=0, db=self.db)
        return UndoResultResponse(
            undone_action=entry.action,
            task_id=restored_response.id if restored_response else entry.task_id,
            description=entry.description,
            restored_task=restored_response,
            remaining_undo_depth=remaining,
        )

    # ------------------------------------------------------------------
    # ML-powered recommendations (TF-IDF + Cosine Similarity + Top-K Heap)
    # ------------------------------------------------------------------

    def get_similar_tasks(
        self,
        *,
        user_id: int,
        task_id: int,
        k: int = 5,
    ) -> SimilarTasksResponse:
        now = self._now()
        target = self._get_owned_task(user_id=user_id, task_id=task_id)
        all_tasks, _ = self.task_repo.list_for_user(user_id=user_id, limit=500, offset=0)

        tasks_by_id = {task.id: task for task in all_tasks}
        recs = find_similar_tasks(
            target_task=_task_to_recommender_dict(target, now),
            candidate_tasks=[_task_to_recommender_dict(t, now) for t in all_tasks],
            k=k,
        )
        items = [
            SimilarityRecommendationDTO(
                rank=rank,
                similarity_score=rec.similarity_score,
                priority_score=rec.priority_score,
                normalized_urgency_score=rec.normalized_urgency_score,
                combined_score=rec.combined_score,
                reason=rec.reason,
                task=self._to_response(tasks_by_id[rec.task_id], now=now),
            )
            for rank, rec in enumerate(recs, start=1)
            if rec.task_id in tasks_by_id
        ]
        return SimilarTasksResponse(target_task_id=task_id, k=k, items=items)

    def get_personalized_recommendations(
        self,
        *,
        user_id: int,
        k: int = 5,
    ) -> PersonalizedRecommendationsResponse:
        now = self._now()
        all_tasks, _ = self.task_repo.list_for_user(user_id=user_id, limit=500, offset=0)
        pending = [
            t for t in all_tasks if t.status in (TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value)
        ]
        profile = [
            t
            for t in all_tasks
            if t.status in (TaskStatus.IN_PROGRESS.value, TaskStatus.COMPLETED.value)
        ]

        tasks_by_id = {task.id: task for task in pending}
        strategy, recs = recommend_personalized_tasks(
            pending_tasks=[_task_to_recommender_dict(t, now) for t in pending],
            profile_tasks=[_task_to_recommender_dict(t, now) for t in profile],
            k=k,
        )
        items = [
            SimilarityRecommendationDTO(
                rank=rank,
                similarity_score=rec.similarity_score,
                priority_score=rec.priority_score,
                normalized_urgency_score=rec.normalized_urgency_score,
                combined_score=rec.combined_score,
                reason=rec.reason,
                task=self._to_response(tasks_by_id[rec.task_id], now=now),
            )
            for rank, rec in enumerate(recs, start=1)
            if rec.task_id in tasks_by_id
        ]
        return PersonalizedRecommendationsResponse(
            strategy=strategy,
            total_pending=len(pending),
            k=k,
            items=items,
        )

    def _get_owned_task(self, *, user_id: int, task_id: int) -> Task:
        task = self.task_repo.get_by_id_for_user(task_id=task_id, user_id=user_id)
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    @staticmethod
    def _to_response(task: Task, *, now: datetime | None = None) -> TaskResponse:
        ref_now = as_utc(now) or utc_now()
        tags = _parse_tags_json(task.tags_json)
        deadline_utc = as_utc(task.deadline)
        status_enum = TaskStatus(task.status)
        is_overdue = (
            deadline_utc is not None
            and status_enum not in (TaskStatus.COMPLETED, TaskStatus.ARCHIVED)
            and deadline_utc < ref_now
        )
        live_score = compute_priority_score(
            priority=task.priority,
            deadline=deadline_utc,
            status=status_enum,
            now=ref_now,
        )

        return TaskResponse(
            id=task.id,
            user_id=task.user_id,
            title=task.title,
            description=task.description,
            category=task.category,
            ml_confidence=task.ml_confidence,
            category_overridden=task.category_overridden,
            priority=TaskPriority(task.priority),
            priority_score=live_score,
            status=status_enum,
            estimated_minutes=task.estimated_minutes,
            deadline=deadline_utc,
            tags=tags,
            is_overdue=is_overdue,
            completed_at=as_utc(task.completed_at),
            created_at=as_utc(task.created_at) or ref_now,
            updated_at=as_utc(task.updated_at) or ref_now,
        )
