import pytest

from app.dsa.undo_stack import BoundedStack, UndoEntry


def test_bounded_stack_lifo_and_eviction() -> None:
    stack = BoundedStack(max_size=3)
    assert stack.is_empty() is True
    assert stack.pop() is None
    assert stack.peek() is None

    for i in range(1, 5):
        stack.push(UndoEntry(action="create", task_id=i, description=f"Task {i}"))

    # Capacity 3 evicts oldest (task 1)
    assert len(stack) == 3
    assert [e.task_id for e in stack.history(10)] == [4, 3, 2]
    assert stack.peek().task_id == 4

    assert stack.pop().task_id == 4
    assert stack.pop().task_id == 3
    assert stack.pop().task_id == 2
    assert stack.pop() is None

    with pytest.raises(ValueError):
        BoundedStack(max_size=0)
