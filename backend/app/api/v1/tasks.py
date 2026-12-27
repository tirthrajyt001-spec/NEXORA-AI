from typing import Literal

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.db.models.task import TaskPriority, TaskStatus
from app.schemas.dsa import (
    NextTaskResponse,
    PrioritizedTasksResponse,
    RecommendationsResponse,
    UndoHistoryResponse,
    UndoResultResponse,
)
from app.schemas.ml import SimilarTasksResponse
from app.schemas.task import TaskCreate, TaskListResponse, TaskResponse, TaskUpdate
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new task",
)
def create_task(
    payload: TaskCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskResponse:
    """Create a task belonging exclusively to the authenticated user."""
    return TaskService(db).create_task(user_id=current_user.id, payload=payload)


@router.get(
    "",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
    summary="List current user's tasks",
)
def list_tasks(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    category: str | None = Query(default=None, max_length=60),
    search: str | None = Query(default=None, max_length=120),
    sort_by: Literal["created_at", "updated_at", "deadline", "priority_score", "title"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> TaskListResponse:
    """Return paginated, filterable tasks scoped strictly to the authenticated user."""
    return TaskService(db).list_tasks(
        user_id=current_user.id,
        status=status_filter,
        priority=priority,
        category=category,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/prioritized",
    response_model=PrioritizedTasksResponse,
    status_code=status.HTTP_200_OK,
    summary="Rank pending tasks using Binary Max-Heap Priority Queue",
    tags=["Search & DSA"],
)
def get_prioritized_tasks(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=200),
) -> PrioritizedTasksResponse:
    """Return pending user tasks ordered by priority score, earlier deadline, then task ID."""
    return TaskService(db).get_prioritized_tasks(user_id=current_user.id, limit=limit)


@router.get(
    "/next",
    response_model=NextTaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Get next most important pending task (Heap peek O(1))",
    tags=["Search & DSA"],
)
def get_next_task(
    current_user: CurrentUser,
    db: DbSession,
) -> NextTaskResponse:
    """Retrieve the highest-priority pending task in O(1) via BinaryMaxHeap peek()."""
    return TaskService(db).get_next_task(user_id=current_user.id)


@router.get(
    "/recommendations",
    response_model=RecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get top-K recommended tasks using Top-K Min-Heap",
    tags=["Search & DSA"],
)
def get_task_recommendations(
    current_user: CurrentUser,
    db: DbSession,
    k: int = Query(default=5, ge=1, le=50),
) -> RecommendationsResponse:
    """Select the top-K best pending tasks in O(n log k) time and O(k) space."""
    return TaskService(db).get_recommendations(user_id=current_user.id, k=k)


@router.get(
    "/undo/history",
    response_model=UndoHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect recent reversible operations on the Undo Stack",
    tags=["Search & DSA"],
)
def get_undo_history(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=10, ge=1, le=50),
) -> UndoHistoryResponse:
    """Peek recent undoable task operations without popping the stack."""
    return TaskService(db).get_undo_history(user_id=current_user.id, limit=limit)


@router.post(
    "/undo",
    response_model=UndoResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Undo last task operation and restore SQLite database state",
    tags=["Search & DSA"],
    responses={404: {"description": "No operations available to undo"}},
)
def undo_last_task_operation(
    current_user: CurrentUser,
    db: DbSession,
) -> UndoResultResponse:
    """Pop the user's BoundedStack and restore the previous database and DSA state."""
    return TaskService(db).undo_last_action(user_id=current_user.id)


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single task by ID",
    responses={404: {"description": "Task not found"}},
)
def get_task(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskResponse:
    """Fetch a single task owned by the authenticated user."""
    return TaskService(db).get_task(user_id=current_user.id, task_id=task_id)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a task",
    responses={404: {"description": "Task not found"}},
)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskResponse:
    """Partially update a task owned by the authenticated user."""
    return TaskService(db).update_task(
        user_id=current_user.id,
        task_id=task_id,
        payload=payload,
    )


@router.post(
    "/{task_id}/complete",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark a task as completed",
    responses={404: {"description": "Task not found"}},
)
def complete_task(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskResponse:
    """Mark the specified user-owned task as completed and timestamp completion."""
    return TaskService(db).complete_task(user_id=current_user.id, task_id=task_id)


@router.get(
    "/{task_id}/similar",
    response_model=SimilarTasksResponse,
    status_code=status.HTTP_200_OK,
    summary="Find similar user tasks via TF-IDF Cosine Similarity + Top-K Heap",
    tags=["AI & Machine Learning"],
    responses={404: {"description": "Task not found"}},
)
def get_similar_tasks(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
    k: int = Query(default=5, ge=1, le=25),
) -> SimilarTasksResponse:
    """Return top-K most similar tasks belonging exclusively to the authenticated user."""
    return TaskService(db).get_similar_tasks(user_id=current_user.id, task_id=task_id, k=k)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task",
    responses={404: {"description": "Task not found"}},
)
def delete_task(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    """Delete a task owned by the authenticated user."""
    TaskService(db).delete_task(user_id=current_user.id, task_id=task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
