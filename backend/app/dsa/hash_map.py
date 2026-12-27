from collections.abc import Iterator
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")

_SENTINEL = object()


class HashMap(Generic[K, V]):
    """
    Generic HashMap implemented with separate chaining and dynamic resizing.

    Complexity:
        - put / get / delete / contains: O(1) average, O(n) worst-case (collision chain)
        - resize (when load factor > max_load_factor): O(n) occasional, O(1) amortized
        - Space: O(capacity + n)
    """

    def __init__(self, initial_capacity: int = 16, max_load_factor: float = 0.75) -> None:
        if initial_capacity < 4:
            raise ValueError("initial_capacity must be at least 4.")
        if not (0.25 <= max_load_factor <= 0.95):
            raise ValueError("max_load_factor must be between 0.25 and 0.95.")

        self._capacity = initial_capacity
        self._max_load_factor = max_load_factor
        self._buckets: list[list[list[object]]] = [[] for _ in range(self._capacity)]
        self._size = 0
        self._resize_count = 0

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def load_factor(self) -> float:
        return round(self._size / self._capacity, 4)

    @property
    def resize_count(self) -> int:
        return self._resize_count

    def _bucket_index(self, key: K) -> int:
        return (hash(key) & 0x7FFFFFFF) % self._capacity

    def _resize(self, new_capacity: int) -> None:
        old_buckets = self._buckets
        self._capacity = new_capacity
        self._buckets = [[] for _ in range(self._capacity)]
        self._resize_count += 1

        for bucket in old_buckets:
            for pair in bucket:
                idx = self._bucket_index(pair[0])  # type: ignore[arg-type]
                self._buckets[idx].append(pair)

    def put(self, key: K, value: V) -> None:
        """Insert or update a key-value pair."""
        if (self._size + 1) / self._capacity > self._max_load_factor:
            self._resize(self._capacity * 2)

        idx = self._bucket_index(key)
        bucket = self._buckets[idx]
        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return

        bucket.append([key, value])
        self._size += 1

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve value for key, or default if absent."""
        idx = self._bucket_index(key)
        for pair in self._buckets[idx]:
            if pair[0] == key:
                return pair[1]  # type: ignore[return-value]
        return default

    def delete(self, key: K) -> bool:
        """Remove key if present. Return True if removed, else False."""
        idx = self._bucket_index(key)
        bucket = self._buckets[idx]
        for pos, pair in enumerate(bucket):
            if pair[0] == key:
                bucket.pop(pos)
                self._size -= 1
                return True
        return False

    def pop(self, key: K, default: object = _SENTINEL) -> V:
        """Remove key and return its value, or raise KeyError if absent and no default."""
        idx = self._bucket_index(key)
        bucket = self._buckets[idx]
        for pos, pair in enumerate(bucket):
            if pair[0] == key:
                value = pair[1]
                bucket.pop(pos)
                self._size -= 1
                return value  # type: ignore[return-value]
        if default is not _SENTINEL:
            return default  # type: ignore[return-value]
        raise KeyError(key)

    def contains(self, key: K) -> bool:
        idx = self._bucket_index(key)
        return any(pair[0] == key for pair in self._buckets[idx])

    def clear(self) -> None:
        self._buckets = [[] for _ in range(self._capacity)]
        self._size = 0

    def keys(self) -> Iterator[K]:
        for bucket in self._buckets:
            for pair in bucket:
                yield pair[0]  # type: ignore[misc]

    def values(self) -> Iterator[V]:
        for bucket in self._buckets:
            for pair in bucket:
                yield pair[1]  # type: ignore[misc]

    def items(self) -> Iterator[tuple[K, V]]:
        for bucket in self._buckets:
            for pair in bucket:
                yield pair[0], pair[1]  # type: ignore[misc]

    def stats(self) -> dict[str, int | float]:
        """Return diagnostic metrics useful for inspecting bucket distribution."""
        non_empty = sum(1 for bucket in self._buckets if bucket)
        max_chain = max((len(bucket) for bucket in self._buckets), default=0)
        return {
            "size": self._size,
            "capacity": self._capacity,
            "load_factor": self.load_factor,
            "non_empty_buckets": non_empty,
            "max_chain_length": max_chain,
            "resize_count": self._resize_count,
        }

    def __len__(self) -> int:
        return self._size

    def __contains__(self, key: object) -> bool:
        return self.contains(key)  # type: ignore[arg-type]

    def __getitem__(self, key: K) -> V:
        idx = self._bucket_index(key)
        for pair in self._buckets[idx]:
            if pair[0] == key:
                return pair[1]  # type: ignore[return-value]
        raise KeyError(key)

    def __setitem__(self, key: K, value: V) -> None:
        self.put(key, value)
