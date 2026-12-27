from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_strict_user_data_isolation(client: TestClient) -> None:
    headers_a, user_a = register_and_get_headers(
        client,
        email="alice@example.com",
        full_name="Alice",
    )
    headers_b, user_b = register_and_get_headers(
        client,
        email="bob@example.com",
        full_name="Bob",
    )
    assert user_a["user"]["id"] != user_b["user"]["id"]

    # Alice creates a private task
    created = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={
            "title": "Alice Secret Placement Notes",
            "description": "Private interview prep",
            "priority": "critical",
            "category": "Personal",
        },
    )
    assert created.status_code == 201
    alice_task_id = created.json()["id"]

    # Bob creates his own task
    bob_created = client.post(
        "/api/v1/tasks",
        headers=headers_b,
        json={"title": "Bob Homework", "category": "Study"},
    )
    assert bob_created.status_code == 201

    # Bob cannot see Alice's task in list or search
    bob_list = client.get("/api/v1/tasks", headers=headers_b)
    assert bob_list.status_code == 200
    assert bob_list.json()["total"] == 1
    assert bob_list.json()["items"][0]["title"] == "Bob Homework"

    bob_search = client.get("/api/v1/tasks?search=Alice", headers=headers_b)
    assert bob_search.status_code == 200
    assert bob_search.json()["total"] == 0

    # Bob cannot read, update, complete, or delete Alice's task (404 prevents IDOR leakage)
    assert client.get(f"/api/v1/tasks/{alice_task_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/tasks/{alice_task_id}",
            headers=headers_b,
            json={"title": "Hacked!"},
        ).status_code
        == 404
    )
    assert (
        client.post(f"/api/v1/tasks/{alice_task_id}/complete", headers=headers_b).status_code == 404
    )
    assert client.delete(f"/api/v1/tasks/{alice_task_id}", headers=headers_b).status_code == 404

    # Alice's task remains completely untouched
    alice_check = client.get(f"/api/v1/tasks/{alice_task_id}", headers=headers_a)
    assert alice_check.status_code == 200
    assert alice_check.json()["title"] == "Alice Secret Placement Notes"
    assert alice_check.json()["status"] == "todo"


def test_unauthenticated_cannot_access_tasks(client: TestClient) -> None:
    assert client.get("/api/v1/tasks").status_code == 401
    assert client.post("/api/v1/tasks", json={"title": "No Auth"}).status_code == 401
    assert client.get("/api/v1/tasks/1").status_code == 401
    assert client.patch("/api/v1/tasks/1", json={"title": "Hack"}).status_code == 401
    assert client.delete("/api/v1/tasks/1").status_code == 401
