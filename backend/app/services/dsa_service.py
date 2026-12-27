import json
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.db.models.task import Task, TaskStatus
from app.dsa import (
    BoundedStack,
    HashMap,
    HeapEntry,
    TaskPriorityQueue,
    Trie,
    UndoEntry,
    select_top_k,
)
from app.services.scoring import as_utc, compute_priority_score

PENDING_STATUSES = {TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value}


def _to_utc_ts(value: datetime | None) -> float | None:
    dt = as_utc(value)
    return dt.timestamp() if dt is not None else None


def _parse_tags(tags_json: str | None) -> list[str]:
    if not tags_json:
        return []
    try:
        parsed = json.loads(tags_json)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _to_heap_entry_from_record(record: dict[str, Any], now: datetime) -> HeapEntry:
    live_score = compute_priority_score(
        priority=record["priority"],
        deadline=record["deadline"],
        status=record["status"],
        now=now,
    )
    record["priority_score"] = live_score
    return HeapEntry(
        task_id=int(record["id"]),
        priority_score=live_score,
        deadline_ts=_to_utc_ts(record["deadline"]),
    )


def _to_cache_record(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "category": task.category,
        "priority": task.priority,
        "priority_score": float(task.priority_score),
        "status": task.status,
        "deadline": as_utc(task.deadline),
        "tags": _parse_tags(task.tags_json),
    }


def _is_pending(status_value: str) -> bool:
    return status_value in PENDING_STATUSES


def _trie_weight(priority_score: float, status_value: str) -> int:
    """Boost higher-priority pending tasks subtly in autocomplete ordering."""
    if status_value in PENDING_STATUSES:
        return max(1, int(round(priority_score))) + 2
    return 1


class UserDSAWorkspace:
    """
    Isolated per-user DSA workspace.
    No user's Trie, Heap, HashMap, or Undo Stack ever shares data with another user.

    NOTE: In-memory state requires running with a single server worker process;
    undo history is volatile and lost on server restart.
    """

    def __init__(self, user_id: int, max_undo_size: int = 50) -> None:
        self.user_id = user_id
        self.hydrated = False
        self.priority_queue = TaskPriorityQueue()
        self.trie = Trie()
        self.task_map: HashMap[int, dict[str, Any]] = HashMap()
        self.undo_stack = BoundedStack(max_size=max_undo_size)

    def hydrate_from_tasks(self, tasks: list[Task], now: datetime | None = None) -> None:
        ref_now = as_utc(now) or utc_now()
        self.priority_queue.clear()
        self.trie.clear()
        self.task_map.clear()

        pending_entries: list[HeapEntry] = []
        for task in tasks:
            record = _to_cache_record(task)
            self.task_map.put(task.id, record)
            if _is_pending(record["status"]):
                entry = _to_heap_entry_from_record(record, ref_now)
                pending_entries.append(entry)
            self.trie.insert(
                title=task.title,
                task_id=task.id,
                weight=_trie_weight(record["priority_score"], record["status"]),
                extra_tokens=record["tags"],
            )

        # Floyd's O(n) bottom-up heapify.
        self.priority_queue.rebuild(pending_entries)
        self.hydrated = True

    def refresh_heap_for_time(self, now: datetime) -> None:
        """
        Recompute time-dependent deadline urgency scores and rebuild the heap in O(n)
        so tasks crossing their deadlines immediately move up without writes or restarts.
        """
        pending_entries: list[HeapEntry] = []
        for record in self.task_map.values():
            if _is_pending(record["status"]):
                pending_entries.append(_to_heap_entry_from_record(record, now))
        self.priority_queue.rebuild(pending_entries)

    def sync_upsert(self, task: Task, now: datetime | None = None) -> None:
        ref_now = as_utc(now) or utc_now()
        record = _to_cache_record(task)
        if _is_pending(record["status"]):
            entry = _to_heap_entry_from_record(record, ref_now)
            self.priority_queue.update_task(entry)
        else:
            record["priority_score"] = 0.0
            self.priority_queue.remove_task(task.id)

        self.task_map.put(task.id, record)
        self.trie.update(
            title=task.title,
            task_id=task.id,
            weight=_trie_weight(record["priority_score"], record["status"]),
            extra_tokens=record["tags"],
        )

    def sync_delete(self, task_id: int) -> None:
        self.task_map.delete(task_id)
        self.trie.delete(task_id)
        self.priority_queue.remove_task(task_id)

    def status_snapshot(self) -> dict[str, Any]:
        trie_stats = self.trie.stats()
        return {
            "user_id": self.user_id,
            "hydrated": self.hydrated,
            "priority_queue_size": len(self.priority_queue),
            "trie_node_count": trie_stats["node_count"],
            "trie_indexed_tasks": trie_stats["indexed_tasks"],
            "task_hashmap": self.task_map.stats(),
            "undo_stack_depth": len(self.undo_stack),
            "undo_stack_max_size": self.undo_stack.max_size,
        }


class DSARegistry:
    """
    Thread-safe registry storing isolated UserDSAWorkspace instances in a HashMap.

    Every public method acquires `self._lock` and never leaks mutable workspace
    references outside the lock. Assumes single-process deployment (1 Uvicorn worker).
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._workspaces: HashMap[int, UserDSAWorkspace] = HashMap()

    def clear_all(self) -> None:
        """Reset all cached workspaces (primarily for isolated automated tests)."""
        with self._lock:
            self._workspaces.clear()

    def _get_workspace(
        self,
        user_id: int,
        db: Session,
        now: datetime | None = None,
    ) -> UserDSAWorkspace:
        workspace = self._workspaces.get(user_id)
        if workspace is None:
            workspace = UserDSAWorkspace(user_id=user_id)
            self._workspaces.put(user_id, workspace)
        if not workspace.hydrated:
            stmt = select(Task).where(Task.user_id == user_id)
            tasks = list(db.execute(stmt).scalars().all())
            workspace.hydrate_from_tasks(tasks, now=now)
        return workspace

    def sync_upsert(
        self,
        *,
        user_id: int,
        task: Task,
        db: Session,
        now: datetime | None = None,
    ) -> None:
        with self._lock:
            ws = self._get_workspace(user_id, db, now=now)
            ws.sync_upsert(task, now=now)

    def sync_upsert_and_push_undo(
        self,
        *,
        user_id: int,
        task: Task,
        undo_entry: UndoEntry,
        db: Session,
        now: datetime | None = None,
    ) -> None:
        """Atomically update Heap/Trie/HashMap and push undo snapshot under one lock."""
        with self._lock:
            ws = self._get_workspace(user_id, db, now=now)
            ws.sync_upsert(task, now=now)
            ws.undo_stack.push(undo_entry)

    def sync_delete(self, *, user_id: int, task_id: int, db: Session) -> None:
        with self._lock:
            ws = self._get_workspace(user_id, db)
            ws.sync_delete(task_id)

    def sync_delete_and_push_undo(
        self,
        *,
        user_id: int,
        task_id: int,
        undo_entry: UndoEntry,
        db: Session,
    ) -> None:
        """Atomically remove from Heap/Trie/HashMap and push undo snapshot under one lock."""
        with self._lock:
            ws = self._get_workspace(user_id, db)
            ws.sync_delete(task_id)
            ws.undo_stack.push(undo_entry)

    def pop_undo(self, *, user_id: int, db: Session) -> UndoEntry | None:
        with self._lock:
            ws = self._get_workspace(user_id, db)
            return ws.undo_stack.pop()

    def undo_history(
        self,
        *,
        user_id: int,
        limit: int,
        db: Session,
    ) -> tuple[int, int, list[UndoEntry]]:
        with self._lock:
            ws = self._get_workspace(user_id, db)
            return (
                len(ws.undo_stack),
                ws.undo_stack.max_size,
                ws.undo_stack.history(limit=limit),
            )

    def prioritized_ids(
        self,
        *,
        user_id: int,
        limit: int,
        db: Session,
        now: datetime | None = None,
    ) -> tuple[int, list[int]]:
        """Refresh time-dependent scores in O(n), then extract top `limit` from BinaryMaxHeap."""
        ref_now = as_utc(now) or utc_now()
        with self._lock:
            ws = self._get_workspace(user_id, db, now=ref_now)
            ws.refresh_heap_for_time(ref_now)
            entries = ws.priority_queue.ranked_pending(limit=limit)
            return len(ws.priority_queue), [entry.task_id for entry in entries]

    def next_task_id(
        self,
        *,
        user_id: int,
        db: Session,
        now: datetime | None = None,
    ) -> tuple[int, int | None]:
        """Refresh time-dependent scores in O(n), then peek root of BinaryMaxHeap in O(1)."""
        ref_now = as_utc(now) or utc_now()
        with self._lock:
            ws = self._get_workspace(user_id, db, now=ref_now)
            ws.refresh_heap_for_time(ref_now)
            top = ws.priority_queue.next_important()
            return len(ws.priority_queue), (top.task_id if top is not None else None)

    def top_k_ids(
        self,
        *,
        user_id: int,
        k: int,
        db: Session,
        now: datetime | None = None,
    ) -> tuple[int, list[int]]:
        """Refresh time-dependent scores in O(n), then select top-K via TopKMinHeap in O(n log k)."""
        ref_now = as_utc(now) or utc_now()
        with self._lock:
            ws = self._get_workspace(user_id, db, now=ref_now)
            ws.refresh_heap_for_time(ref_now)
            all_pending = ws.priority_queue.entries()
            selected = select_top_k(all_pending, k=k)
            return len(all_pending), [entry.task_id for entry in selected]

    def autocomplete(
        self,
        *,
        user_id: int,
        query: str,
        limit: int,
        db: Session,
    ) -> list[dict[str, Any]]:
        with self._lock:
            ws = self._get_workspace(user_id, db)
            matches = ws.trie.search_prefix(query, limit=limit)
            suggestions: list[dict[str, Any]] = []
            for match in matches:
                # O(1) average lookup via the user's HashMap (no extra SQL query per hit).
                record = ws.task_map.get(match.task_id)
                if record is None:
                    continue
                suggestions.append(
                    {
                        "task_id": match.task_id,
                        "title": record["title"],
                        "matched_token": match.matched_token,
                        "score": match.score,
                        "category": record["category"],
                        "priority": record["priority"],
                        "status": record["status"],
                        "deadline": record["deadline"],
                    }
                )
            return suggestions

    def status_snapshot(self, *, user_id: int, db: Session) -> dict[str, Any]:
        with self._lock:
            ws = self._get_workspace(user_id, db)
            return ws.status_snapshot()


# Process-wide thread-safe registry isolating each authenticated user's DSA state.
dsa_registry = DSARegistry()
