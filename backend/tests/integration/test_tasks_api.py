from datetime import timedelta

from fastapi.testclient import TestClient

from app.db.base import utc_now
from tests.conftest import register_and_get_headers


def test_full_task_crud_and_completion_lifecycle(client: TestClient) -> None:
    headers, _ = register_and_get_headers(
        client,
        email="student@example.com",
        full_name="Student One",
    )

    deadline = (utc_now() + timedelta(hours=12)).isoformat()
    created = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "  Revise Binary Heaps  ",
            "description": "Practice heapify and top-k extraction.",
            "priority": "high",
            "deadline": deadline,
            "estimated_minutes": 90,
            "category": "Study",
            "status": "todo",
            "tags": ["DSA", "dsa", " Exam "],
        },
    )
    assert created.status_code == 201
    task = created.json()
    task_id = task["id"]
    assert task["title"] == "Revise Binary Heaps"
    assert task["tags"] == ["dsa", "exam"]
    assert task["priority"] == "high"
    assert task["status"] == "todo"
    assert task["completed_at"] is None
    assert task["priority_score"] > 3.0

    # List & filter
    listed = client.get("/api/v1/tasks?category=study&priority=high", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Partial update
    updated = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"title": "Master Binary Max-Heap", "status": "in_progress"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Master Binary Max-Heap"
    assert updated.json()["status"] == "in_progress"

    # Complete endpoint
    completed = client.post(f"/api/v1/tasks/{task_id}/complete", headers=headers)
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None
    assert completed.json()["priority_score"] == 0.0

    # Reopening clears completed_at
    reopened = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"status": "todo"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["completed_at"] is None

    # Delete
    deleted = client.delete(f"/api/v1/tasks/{task_id}", headers=headers)
    assert deleted.status_code == 204

    missing = client.get(f"/api/v1/tasks/{task_id}", headers=headers)
    assert missing.status_code == 404


def test_task_validation_and_overdue_flag(client: TestClient) -> None:
    headers, _ = register_and_get_headers(
        client,
        email="validator@example.com",
        full_name="Validator User",
    )

    blank_title = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "   "},
    )
    bad_priority = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Task", "priority": "urgent_invalid"},
    )
    extra_field = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Task", "unexpected_field": 123},
    )
    assert blank_title.status_code == 422
    assert bad_priority.status_code == 422
    assert extra_field.status_code == 422

    # Overdue task detection
    past_deadline = (utc_now() - timedelta(days=1)).isoformat()
    overdue = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Submit Lab Report", "deadline": past_deadline, "priority": "critical"},
    )
    assert overdue.status_code == 201
    assert overdue.json()["is_overdue"] is True
