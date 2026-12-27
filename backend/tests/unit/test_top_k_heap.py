import random

import pytest

from app.dsa.priority_heap import BinaryMaxHeap, HeapEntry
from app.dsa.top_k_heap import TopKMinHeap, select_top_k


def test_top_k_edge_cases() -> None:
    entries = [
        HeapEntry(task_id=1, priority_score=2.0, deadline_ts=100.0),
        HeapEntry(task_id=2, priority_score=5.0, deadline_ts=200.0),
    ]
    assert select_top_k([], 5) == []
    assert select_top_k(entries, 0) == []
    assert [e.task_id for e in select_top_k(entries, 10)] == [2, 1]

    with pytest.raises(ValueError):
        TopKMinHeap(k=-1)


def test_top_k_matches_full_max_heap_order_with_ties() -> None:
    rng = random.Random(7)
    entries = [
        HeapEntry(
            task_id=i,
            priority_score=rng.choice([1.0, 2.5, 4.0, 4.0, 6.0]),
            deadline_ts=rng.choice([None, 50.0, 100.0, 150.0]),
        )
        for i in range(250)
    ]

    full_heap = BinaryMaxHeap()
    full_heap.build_heap(entries)

    for k in (1, 3, 5, 20, 250):
        expected = [e.task_id for e in full_heap.ordered_snapshot(limit=k)]
        actual = [e.task_id for e in select_top_k(entries, k=k)]
        assert actual == expected
