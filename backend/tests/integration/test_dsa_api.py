from datetime import timedelta

from fastapi.testclient import TestClient

from app.db.base import utc_now
from app.services.dsa_service import dsa_registry
from tests.conftest import register_and_get_headers


def test_priority_queue_tie_breaking_next_and_recommendations(client: TestClient) -> None:
    headers, _ = register_and_get_headers(
        client,
        email="heapuser@example.com",
        full_name="Heap User",
    )

    now = utc_now()
    # Two HIGH tasks both within 24h -> identical priority_score (5.0), earlier deadline MUST win!
    later_task = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Later High Task",
            "priority": "high",
            "deadline": (now + timedelta(hours=20)).isoformat(),
        },
    ).json()
    sooner_task = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Sooner High Task",
            "priority": "high",
            "deadline": (now + timedelta(hours=4)).isoformat(),
        },
    ).json()
    # Low priority task
    low_task = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Low Future Task",
            "priority": "low",
            "deadline": (now + timedelta(days=20)).isoformat(),
        },
    ).json()
    # Completed critical task should NOT appear in pending queue/recommendations
    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Already Done Critical",
            "priority": "critical",
            "status": "completed",
        },
    )

    # Confirm exact tie on priority_score
    assert later_task["priority_score"] == sooner_task["priority_score"]

    # Heap peek /next returns sooner_task first
    nxt = client.get("/api/v1/tasks/next", headers=headers)
    assert nxt.status_code == 200
    assert nxt.json()["total_pending"] == 3
    assert nxt.json()["task"]["id"] == sooner_task["id"]

    # Full prioritized list
    prioritized = client.get("/api/v1/tasks/prioritized?limit=10", headers=headers)
    assert prioritized.status_code == 200
    ids = [item["id"] for item in prioritized.json()["items"]]
    assert ids == [sooner_task["id"], later_task["id"], low_task["id"]]

    # Top-K recommendations (k=2)
    recs = client.get("/api/v1/tasks/recommendations?k=2", headers=headers)
    assert recs.status_code == 200
    assert recs.json()["algorithm"] == "TopKMinHeap"
    assert [item["task"]["id"] for item in recs.json()["items"]] == [
        sooner_task["id"],
        later_task["id"],
    ]

    # Completing sooner_task removes it from pending queue immediately
    client.post(f"/api/v1/tasks/{sooner_task['id']}/complete", headers=headers)
    nxt_after = client.get("/api/v1/tasks/next", headers=headers)
    assert nxt_after.json()["total_pending"] == 2
    assert nxt_after.json()["task"]["id"] == later_task["id"]


def test_trie_autocomplete_and_lazy_rehydration(client: TestClient) -> None:
    headers, _ = register_and_get_headers(
        client,
        email="trieuser@example.com",
        full_name="Trie User",
    )

    t1 = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Data Structures Revision", "tags": ["dsa", "viva"]},
    ).json()
    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Database Indexing Notes", "tags": ["sql"]},
    )

    res = client.get("/api/v1/search/autocomplete?q=dat", headers=headers)
    assert res.status_code == 200
    assert res.json()["count"] == 2

    # Simulate server restart by wiping in-memory registry -> lazy DB hydration must restore Trie!
    dsa_registry.clear_all()
    res_after_restart = client.get("/api/v1/search/autocomplete?q=viv", headers=headers)
    assert res_after_restart.status_code == 200
    assert res_after_restart.json()["count"] == 1
    assert res_after_restart.json()["suggestions"][0]["task_id"] == t1["id"]

    # Deleting task removes it from Trie immediately
    client.delete(f"/api/v1/tasks/{t1['id']}", headers=headers)
    res_deleted = client.get("/api/v1/search/autocomplete?q=viv", headers=headers)
    assert res_deleted.json()["count"] == 0


def test_stack_undo_restores_real_sqlite_state(client: TestClient) -> None:
    headers, _ = register_and_get_headers(
        client,
        email="undouser@example.com",
        full_name="Undo User",
    )

    # Empty undo returns 404 cleanly
    assert client.post("/api/v1/tasks/undo", headers=headers).status_code == 404

    created = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Original Title", "priority": "medium", "category": "Study"},
    ).json()
    tid = created["id"]

    client.patch(f"/api/v1/tasks/{tid}", headers=headers, json={"title": "Edited Title"})
    client.post(f"/api/v1/tasks/{tid}/complete", headers=headers)
    client.delete(f"/api/v1/tasks/{tid}", headers=headers)
    assert client.get(f"/api/v1/tasks/{tid}", headers=headers).status_code == 404

    # History shows 4 operations newest first
    hist = client.get("/api/v1/tasks/undo/history", headers=headers).json()
    assert hist["depth"] == 4
    assert [i["action"] for i in hist["items"]] == ["delete", "complete", "update", "create"]

    # 1. Undo delete -> restores completed task in SQLite & Trie
    u1 = client.post("/api/v1/tasks/undo", headers=headers)
    assert u1.status_code == 200
    assert u1.json()["undone_action"] == "delete"
    assert u1.json()["restored_task"]["status"] == "completed"
    assert client.get(f"/api/v1/tasks/{tid}", headers=headers).status_code == 200

    # 2. Undo complete -> restores pending status & puts task back in Heap!
    u2 = client.post("/api/v1/tasks/undo", headers=headers)
    assert u2.status_code == 200
    assert u2.json()["undone_action"] == "complete"
    assert u2.json()["restored_task"]["status"] == "todo"
    assert u2.json()["restored_task"]["completed_at"] is None
    assert client.get("/api/v1/tasks/next", headers=headers).json()["total_pending"] == 1

    # 3. Undo update -> restores original title
    u3 = client.post("/api/v1/tasks/undo", headers=headers)
    assert u3.status_code == 200
    assert u3.json()["restored_task"]["title"] == "Original Title"

    # 4. Undo create -> deletes task cleanly
    u4 = client.post("/api/v1/tasks/undo", headers=headers)
    assert u4.status_code == 200
    assert u4.json()["undone_action"] == "create"
    assert u4.json()["remaining_undo_depth"] == 0
    assert client.get(f"/api/v1/tasks/{tid}", headers=headers).status_code == 404


def test_dsa_endpoints_strict_per_user_isolation(client: TestClient) -> None:
    ha, user_a = register_and_get_headers(client, email="dsa_a@example.com", full_name="User A")
    hb, user_b = register_and_get_headers(client, email="dsa_b@example.com", full_name="User B")

    client.post(
        "/api/v1/tasks",
        headers=ha,
        json={"title": "Confidential Alpha Plan", "priority": "critical"},
    )
    bob_task = client.post(
        "/api/v1/tasks",
        headers=hb,
        json={"title": "Public Beta Task", "priority": "low"},
    ).json()

    # Trie autocomplete for Bob must NEVER return Alice's task
    bob_search = client.get("/api/v1/search/autocomplete?q=conf", headers=hb).json()
    assert bob_search["count"] == 0

    # Heap /next, /prioritized, /recommendations for Bob see ONLY Bob's task
    assert client.get("/api/v1/tasks/next", headers=hb).json()["task"]["id"] == bob_task["id"]
    assert client.get("/api/v1/tasks/prioritized", headers=hb).json()["total_pending"] == 1
    assert client.get("/api/v1/tasks/recommendations?k=5", headers=hb).json()["total_pending"] == 1

    # Bob's undo pops Bob's task ONLY — Alice's task and stack remain untouched
    bob_undo = client.post("/api/v1/tasks/undo", headers=hb)
    assert bob_undo.status_code == 200
    assert bob_undo.json()["task_id"] == bob_task["id"]

    status_a = client.get("/api/v1/dsa/status", headers=ha).json()
    status_b = client.get("/api/v1/dsa/status", headers=hb).json()
    assert status_a["user_id"] == user_a["user"]["id"]
    assert status_a["priority_queue_size"] == 1
    assert status_a["undo_stack_depth"] == 1
    assert status_b["user_id"] == user_b["user"]["id"]
    assert status_b["priority_queue_size"] == 0
    assert status_b["undo_stack_depth"] == 0
