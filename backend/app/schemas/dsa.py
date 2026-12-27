from datetime import datetime

from pydantic import BaseModel

from app.schemas.task import TaskResponse


class AutocompleteSuggestion(BaseModel):
    """Single Trie + DFS autocomplete suggestion enriched via HashMap lookup."""

    task_id: int
    title: str
    matched_token: str
    score: int
    category: str
    priority: str
    status: str
    deadline: datetime | None


class AutocompleteResponse(BaseModel):
    """Response payload for Trie + DFS prefix autocomplete."""

    query: str
    count: int
    suggestions: list[AutocompleteSuggestion]


class PrioritizedTasksResponse(BaseModel):
    """Pending tasks ordered by custom BinaryMaxHeap Priority Queue."""

    algorithm: str = "BinaryMaxHeap"
    total_pending: int
    returned: int
    items: list[TaskResponse]


class NextTaskResponse(BaseModel):
    """Next single most important pending task retrieved via Heap peek()."""

    algorithm: str = "BinaryMaxHeap.peek"
    total_pending: int
    task: TaskResponse | None


class RecommendationItem(BaseModel):
    """Task recommended by fixed-capacity Top-K Min-Heap."""

    rank: int
    task: TaskResponse


class RecommendationsResponse(BaseModel):
    """Top-K best pending task recommendations."""

    algorithm: str = "TopKMinHeap"
    k: int
    total_pending: int
    items: list[RecommendationItem]


class UndoHistoryItem(BaseModel):
    """Single reversible operation sitting on the user's Undo Stack."""

    action: str
    task_id: int
    description: str


class UndoHistoryResponse(BaseModel):
    """Inspection view of the current user's Undo Stack."""

    depth: int
    max_size: int
    items: list[UndoHistoryItem]


class UndoResultResponse(BaseModel):
    """Result returned after popping the Undo Stack and restoring SQLite state."""

    undone_action: str
    task_id: int
    description: str
    restored_task: TaskResponse | None
    remaining_undo_depth: int


class UserDSAStatusResponse(BaseModel):
    """Per-user diagnostic summary of live in-memory DSA structures."""

    user_id: int
    hydrated: bool
    priority_queue_size: int
    trie_node_count: int
    trie_indexed_tasks: int
    task_hashmap: dict[str, int | float]
    undo_stack_depth: int
    undo_stack_max_size: int
