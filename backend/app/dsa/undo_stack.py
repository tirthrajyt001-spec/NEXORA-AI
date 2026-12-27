from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class UndoEntry:
    """Immutable command snapshot stored on a user's Undo Stack."""

    action: str  # "create" | "update" | "complete" | "delete"
    task_id: int
    description: str
    before_state: dict[str, Any] | None = None
    after_state: dict[str, Any] | None = None


class BoundedStack:
    """
    Bounded LIFO Stack storing reversible user task operations.

    Complexity:
        - push / pop / peek: O(1)
        - Space: O(max_size)
    """

    def __init__(self, max_size: int = 50) -> None:
        if max_size < 1:
            raise ValueError("max_size must be at least 1.")
        self._max_size = max_size
        self._items: deque[UndoEntry] = deque(maxlen=max_size)

    @property
    def max_size(self) -> int:
        return self._max_size

    def __len__(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        return not self._items

    def push(self, entry: UndoEntry) -> None:
        """Push an entry onto the top of the stack (evicts oldest when full)."""
        self._items.append(entry)

    def pop(self) -> UndoEntry | None:
        """Pop and return the most recent UndoEntry, or None if stack is empty."""
        if not self._items:
            return None
        return self._items.pop()

    def peek(self) -> UndoEntry | None:
        """Inspect the top UndoEntry without removing it."""
        if not self._items:
            return None
        return self._items[-1]

    def history(self, limit: int = 10) -> list[UndoEntry]:
        """Return up to `limit` most recent entries (newest first) without popping."""
        if limit <= 0:
            return []
        result: list[UndoEntry] = []
        for entry in reversed(self._items):
            result.append(entry)
            if len(result) >= limit:
                break
        return result

    def clear(self) -> None:
        self._items.clear()
