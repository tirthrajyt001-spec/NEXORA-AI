import random

from app.dsa.priority_heap import BinaryMaxHeap, HeapEntry, TaskPriorityQueue, entry_beats


def _assert_max_heap_invariant(heap: BinaryMaxHeap) -> None:
    arr = heap._heap
    n = len(arr)
    for i in range(n):
        left = 2 * i + 1
        right = 2 * i + 2
        if left < n:
            assert not entry_beats(arr[left], arr[i]), f"Heap violated at left child {left}"
        if right < n:
            assert not entry_beats(arr[right], arr[i]), f"Heap violated at right child {right}"
        # Verify HashMap position index stays strictly synchronized
        assert heap._pos.get(arr[i].task_id) == i


def test_empty_and_single_element_heap() -> None:
    heap = BinaryMaxHeap()
    assert heap.is_empty() is True
    assert heap.peek() is None
    assert heap.pop() is None
    assert heap.remove(999) is None
    assert heap.ordered_snapshot(5) == []

    only = HeapEntry(task_id=1, priority_score=3.5, deadline_ts=100.0)
    heap.push(only)
    assert len(heap) == 1
    assert heap.peek() == only
    assert heap.pop() == only
    assert heap.is_empty() is True


def test_equal_priority_tie_breaking_by_deadline_then_task_id() -> None:
    pq = TaskPriorityQueue()
    entries = [
        HeapEntry(task_id=50, priority_score=4.0, deadline_ts=None),      # no deadline (last)
        HeapEntry(task_id=20, priority_score=4.0, deadline_ts=2000.0),    # later deadline
        HeapEntry(task_id=15, priority_score=4.0, deadline_ts=1000.0),    # same early deadline, higher id
        HeapEntry(task_id=10, priority_score=4.0, deadline_ts=1000.0),    # same early deadline, lower id -> FIRST
        HeapEntry(task_id=1, priority_score=5.0, deadline_ts=9999.0),     # highest priority -> VERY FIRST
    ]
    for e in entries:
        pq.enqueue(e)

    ordered_ids = [e.task_id for e in pq.ranked_pending(limit=10)]
    assert ordered_ids == [1, 10, 15, 20, 50]
    assert pq.next_important() is not None and pq.next_important().task_id == 1


def test_update_remove_and_duplicate_push() -> None:
    heap = BinaryMaxHeap()
    heap.push(HeapEntry(task_id=1, priority_score=2.0, deadline_ts=500.0))
    heap.push(HeapEntry(task_id=2, priority_score=4.0, deadline_ts=500.0))
    heap.push(HeapEntry(task_id=3, priority_score=3.0, deadline_ts=500.0))
    _assert_max_heap_invariant(heap)

    # Pushing duplicate task_id updates rather than duplicating
    heap.push(HeapEntry(task_id=1, priority_score=9.0, deadline_ts=500.0))
    assert len(heap) == 3
    assert heap.peek().task_id == 1
    _assert_max_heap_invariant(heap)

    # Demote task 1 below others
    assert heap.update(HeapEntry(task_id=1, priority_score=1.0, deadline_ts=500.0)) is True
    assert heap.peek().task_id == 2
    _assert_max_heap_invariant(heap)

    # Remove middle/root task
    removed = heap.remove(2)
    assert removed is not None and removed.task_id == 2
    assert len(heap) == 2
    assert heap.peek().task_id == 3
    _assert_max_heap_invariant(heap)

    # Updating non-existent task returns False
    assert heap.update(HeapEntry(task_id=999, priority_score=10.0)) is False


def test_build_heap_randomized_matches_strict_order() -> None:
    rng = random.Random(42)
    entries = [
        HeapEntry(
            task_id=i,
            priority_score=round(rng.choice([1.0, 2.0, 3.0, 4.0, 5.0]), 1),
            deadline_ts=rng.choice([None, 100.0, 200.0, 300.0, 400.0]),
        )
        for i in range(150)
    ]

    heap = BinaryMaxHeap()
    heap.build_heap(entries)
    _assert_max_heap_invariant(heap)

    snapshot = heap.ordered_snapshot()
    # Non-destructive check
    assert len(heap) == 150
    for i in range(len(snapshot) - 1):
        assert entry_beats(snapshot[i], snapshot[i + 1])
