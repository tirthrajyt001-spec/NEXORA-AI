from datetime import timedelta

from fastapi.testclient import TestClient

from app.db.base import utc_now
from tests.conftest import register_and_get_headers


def test_analytics_overview_empty_and_populated_with_isolation(client: TestClient) -> None:
    ha, _ = register_and_get_headers(client, email="an_a@example.com", full_name="An Alice")
    hb, _ = register_and_get_headers(client, email="an_b@example.com", full_name="An Bob")

    # Brand new user edge case
    empty = client.get("/api/v1/analytics/overview?days=7", headers=ha)
    assert empty.status_code == 200
    assert empty.json()["summary"]["total_tasks"] == 0
    assert empty.json()["summary"]["completion_rate"] == 0.0
    assert len(empty.json()["daily_trend"]) == 7

    now = utc_now()
    t1 = client.post(
        "/api/v1/tasks",
        headers=ha,
        json={
            "title": "Finish ML lab",
            "category": "Education",
            "priority": "high",
            "estimated_minutes": 60,
            "deadline": (now + timedelta(days=1)).isoformat(),
        },
    ).json()
    client.post(
        "/api/v1/tasks",
        headers=ha,
        json={
            "title": "Overdue tax check",
            "category": "Finance",
            "priority": "critical",
            "estimated_minutes": 30,
            "deadline": (now - timedelta(days=1)).isoformat(),
        },
    )
    client.post(f"/api/v1/tasks/{t1['id']}/complete", headers=ha)

    # Bob adds a task — must NOT pollute Alice's analytics!
    client.post("/api/v1/tasks", headers=hb, json={"title": "Bob task", "category": "Health"})

    res = client.get("/api/v1/analytics/overview?days=14", headers=ha)
    assert res.status_code == 200
    body = res.json()
    summary = body["summary"]
    assert summary["total_tasks"] == 2
    assert summary["completed_tasks"] == 1
    assert summary["pending_tasks"] == 1
    assert summary["overdue_tasks"] == 1
    assert summary["completion_rate"] == 50.0
    assert summary["total_estimated_minutes_pending"] == 30
    assert summary["streak_days"] >= 1
    assert len(body["daily_trend"]) == 14
    assert len(body["upcoming_deadlines"]) == 1
    assert body["upcoming_deadlines"][0]["is_overdue"] is True
    assert all(item["category"] != "Health" for item in body["category_distribution"])
