from dataclasses import dataclass
from typing import Any

from app.dsa.hash_map import HashMap

_NO_DEADLINE_SENTINEL = float("inf")


@dataclass(frozen=True, slots=True)
class HeapEntry:
    """
    Comparable task entry stored inside BinaryMaxHeap and TopKMinHeap.

    Ordering rule (`entry_beats(a, b)`):
        1. Higher `priority_score` wins.
        2. Equal priority_score -> earlier `deadline_ts` wins (`None` treated as +inf).
        3. Equal priority & deadline -> lower `task_id` wins (deterministic FIFO stability).
    """

    task_id: int
    priority_score: float
    deadline_ts: float | None = None
    metadata: Any = None


def entry_beats(candidate: HeapEntry, other: HeapEntry) -> bool:
    """Return True if `candidate` should be ranked strictly ahead of `other`."""
    if candidate.priority_score != other.priority_score:
        return candidate.priority_score > other.priority_score

    cand_dl = _NO_DEADLINE_SENTINEL if candidate.deadline_ts is None else candidate.deadline_ts
    other_dl = _NO_DEADLINE_SENTINEL if other.deadline_ts is None else other.deadline_ts
    if cand_dl != other_dl:
        return cand_dl < other_dl

    return candidate.task_id < other.task_id


class BinaryMaxHeap:
    """
    Array-backed Binary Max-Heap with an internal HashMap position index.

    Complexity:
        - peek: O(1)
        - push / pop / update / remove: O(log n)
        - contains / get: O(1) average via HashMap
        - build_heap (Floyd's heapify): O(n)
        - ordered_snapshot(limit): O(n + k log n) non-destructive
        - Space: O(n)
    """

    def __init__(self) -> None:
        self._heap: list[HeapEntry] = []
        self._pos: HashMap[int, int] = HashMap()

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        return not self._heap

    def contains(self, task_id: int) -> bool:
        return self._pos.contains(task_id)

    def get(self, task_id: int) -> HeapEntry | None:
        idx = self._pos.get(task_id)
        if idx is None:
            return None
        return self._heap[idx]

    def peek(self) -> HeapEntry | None:
        return self._heap[0] if self._heap else None

    def clear(self) -> None:
        self._heap.clear()
        self._pos.clear()

    def _swap(self, i: int, j: int) -> None:
        if i == j:
            return
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]
        self._pos.put(self._heap[i].task_id, i)
        self._pos.put(self._heap[j].task_id, j)

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            if entry_beats(self._heap[idx], self._heap[parent]):
                self._swap(idx, parent)
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        n = len(self._heap)
        while True:
            best = idx
            left = 2 * idx + 1
            right = 2 * idx + 2

            if left < n and entry_beats(self._heap[left], self._heap[best]):
                best = left
            if right < n and entry_beats(self._heap[right], self._heap[best]):
                best = right

            if best == idx:
                break
            self._swap(idx, best)
            idx = best

    def push(self, entry: HeapEntry) -> None:
        """Insert a new entry or update existing entry with the same task_id."""
        if self._pos.contains(entry.task_id):
            self.update(entry)
            return

        idx = len(self._heap)
        self._heap.append(entry)
        self._pos.put(entry.task_id, idx)
        self._sift_up(idx)

    def pop(self) -> HeapEntry | None:
        """Remove and return the highest-priority entry, or None if empty."""
        if not self._heap:
            return None

        root = self._heap[0]
        last = self._heap.pop()
        self._pos.delete(root.task_id)

        if self._heap:
            self._heap[0] = last
            self._pos.put(last.task_id, 0)
            self._sift_down(0)
        return root

    def update(self, entry: HeapEntry) -> bool:
        """Update an existing task_id's entry in O(log n). Return False if missing."""
        idx = self._pos.get(entry.task_id)
        if idx is None:
            return False

        old_entry = self._heap[idx]
        self._heap[idx] = entry
        if entry_beats(entry, old_entry):
            self._sift_up(idx)
        else:
            self._sift_down(idx)
        return True

    def remove(self, task_id: int) -> HeapEntry | None:
        """Remove entry matching task_id in O(log n). Return removed entry or None."""
        idx = self._pos.get(task_id)
        if idx is None:
            return None

        target = self._heap[idx]
        last = self._heap.pop()
        self._pos.delete(task_id)

        if idx < len(self._heap):
            self._heap[idx] = last
            self._pos.put(last.task_id, idx)
            if entry_beats(last, target):
                self._sift_up(idx)
            else:
                self._sift_down(idx)
        return target

    def build_heap(self, entries: list[HeapEntry]) -> None:
        """Rebuild heap in O(n) using Floyd's bottom-up heapify (deduplicating task_id)."""
        deduped: HashMap[int, HeapEntry] = HashMap(initial_capacity=max(16, len(entries) * 2))
        for entry in entries:
            deduped.put(entry.task_id, entry)

        self._heap = list(deduped.values())
        self._pos.clear()
        for idx, entry in enumerate(self._heap):
            self._pos.put(entry.task_id, idx)

        for idx in range(len(self._heap) // 2 - 1, -1, -1):
            self._sift_down(idx)

    def copy(self) -> "BinaryMaxHeap":
        """Create a shallow structural copy for non-destructive ordered reads."""
        clone = BinaryMaxHeap()
        clone._heap = list(self._heap)
        for idx, entry in enumerate(clone._heap):
            clone._pos.put(entry.task_id, idx)
        return clone

    def ordered_snapshot(self, limit: int | None = None) -> list[HeapEntry]:
        """Return entries in exact priority order without mutating this heap."""
        if not self._heap or (limit is not None and limit <= 0):
            return []

        target = len(self._heap) if limit is None else min(limit, len(self._heap))
        clone = self.copy()
        result: list[HeapEntry] = []
        for _ in range(target):
            item = clone.pop()
            if item is None:
                break
            result.append(item)
        return result


class TaskPriorityQueue:
    """Domain-facing Priority Queue backed by BinaryMaxHeap for pending tasks."""

    def __init__(self) -> None:
        self._heap = BinaryMaxHeap()

    def __len__(self) -> int:
        return len(self._heap)

    def enqueue(self, entry: HeapEntry) -> None:
        self._heap.push(entry)

    def update_task(self, entry: HeapEntry) -> None:
        if not self._heap.update(entry):
            self._heap.push(entry)

    def remove_task(self, task_id: int) -> HeapEntry | None:
        return self._heap.remove(task_id)

    def rebuild(self, entries: list[HeapEntry]) -> None:
        self._heap.build_heap(entries)

    def next_important(self) -> HeapEntry | None:
        return self._heap.peek()

    def pop_next(self) -> HeapEntry | None:
        return self._heap.pop()

    def ranked_pending(self, limit: int = 50) -> list[HeapEntry]:
        return self._heap.ordered_snapshot(limit=limit)

    def clear(self) -> None:
        self._heap.clear()

    def entries(self) -> list[HeapEntry]:
        return list(self._heap._heap)
