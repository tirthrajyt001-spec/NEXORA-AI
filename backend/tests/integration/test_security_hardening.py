"""Failing-first tests for P1 Security hardening (Items 14, 15, 16, 17, 18)."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, decode_access_token
from app.db.models.user import User
from app.repositories.user_repo import UserRepository
from tests.conftest import register_and_get_headers


# ---------------------------------------------------------------------------
# Item 14: Strict JWT secret, algorithm pinning, deleted/inactive user check
# ---------------------------------------------------------------------------
def test_settings_rejects_missing_short_placeholder_and_bad_algorithm() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret_key="short")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret_key="CHANGE_ME_" + "x" * 40)

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            jwt_secret_key="a" * 48,
            jwt_algorithm="none",
        )


def test_decode_rejects_wrong_algorithm_and_deleted_or_inactive_user(client, test_db_session) -> None:
    settings = get_settings()
    forged_none = jwt.encode(
        {
            "sub": "1",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
            "type": "access",
        },
        "",
        algorithm="none",
    )
    with pytest.raises(UnauthorizedError):
        decode_access_token(forged_none)

    # Active user -> deactivated -> rejected
    headers_a, data_a = register_and_get_headers(
        client, email="inactive@example.com", full_name="Inactive User"
    )
    assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 200
    user_a = test_db_session.get(User, data_a["user"]["id"])
    user_a.is_active = False
    test_db_session.commit()
    assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 401

    # Deleted user -> token rejected
    headers_b, data_b = register_and_get_headers(
        client, email="deleted@example.com", full_name="Deleted User"
    )
    user_b = test_db_session.get(User, data_b["user"]["id"])
    test_db_session.delete(user_b)
    test_db_session.commit()
    assert client.get("/api/v1/auth/me", headers=headers_b).status_code == 401

    # Verify default expiry is shortened (<= 60 minutes)
    default_cfg = Settings(_env_file=None, jwt_secret_key="s" * 48)
    assert default_cfg.jwt_access_token_expire_minutes <= 60
    assert settings.jwt_algorithm == "HS256"


# ---------------------------------------------------------------------------
# Item 15: Free in-memory rate limiting on login & register
# ---------------------------------------------------------------------------
def test_auth_login_and_register_are_rate_limited(client) -> None:
    register_and_get_headers(client, email="rl@example.com", full_name="Rate Limit User")

    # Exceed login limit -> must eventually return 429 with Retry-After header
    statuses_login = []
    retry_after = None
    for _ in range(15):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "rl@example.com", "password": "WrongPassword1"},
        )
        statuses_login.append(res.status_code)
        if res.status_code == 429:
            retry_after = res.headers.get("Retry-After")
            break
    assert 429 in statuses_login, f"Expected 429 on login brute force, got {statuses_login}"
    assert retry_after is not None and int(retry_after) >= 1

    # Exceed register limit -> must eventually return 429 with Retry-After header
    statuses_reg = []
    for i in range(10):
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"rl_reg_{i}@example.com",
                "full_name": "Reg User",
                "password": "StrongPassword1",
            },
        )
        statuses_reg.append(res.status_code)
        if res.status_code == 429:
            break
    assert 429 in statuses_reg, f"Expected 429 on register flood, got {statuses_reg}"


# ---------------------------------------------------------------------------
# Item 16: Strict input bounds across endpoints
# ---------------------------------------------------------------------------
def test_input_bounds_enforced_across_auth_tasks_ml_search_analytics(client) -> None:
    headers, _ = register_and_get_headers(client, email="bounds@example.com", full_name="Bounds User")

    # Password too long (> 128)
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "longpw@example.com", "full_name": "Long Pw", "password": "A1" * 70},
    )
    assert r.status_code == 422

    # PredictCategoryRequest tags > 15 items and tag > 30 chars
    assert client.post(
        "/api/v1/ml/predict",
        json={"title": "Test", "tags": [f"t{i}" for i in range(16)]},
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/api/v1/ml/predict",
        json={"title": "Test", "tags": ["x" * 31]},
        headers=headers,
    ).status_code == 422

    # k, limit, days, title, description, query bounds
    assert client.get("/api/v1/tasks/prioritized?limit=201", headers=headers).status_code == 422
    assert client.get("/api/v1/tasks/recommendations?k=51", headers=headers).status_code == 422
    assert client.get("/api/v1/ml/recommendations?k=26", headers=headers).status_code == 422
    assert client.get("/api/v1/tasks/1/similar?k=26", headers=headers).status_code == 422
    assert client.get("/api/v1/search/autocomplete?q=" + "a" * 101, headers=headers).status_code == 422
    assert client.get("/api/v1/analytics/overview?days=91", headers=headers).status_code == 422
    assert client.post(
        "/api/v1/tasks",
        json={"title": "a" * 201},
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/api/v1/tasks",
        json={"title": "ok", "description": "d" * 4001},
        headers=headers,
    ).status_code == 422


# ---------------------------------------------------------------------------
# Item 17: Server-side logout revokes JWT jti immediately
# ---------------------------------------------------------------------------
def test_logout_revokes_token_server_side(client) -> None:
    headers, _ = register_and_get_headers(client, email="logout@example.com", full_name="Logout User")
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    res = client.post("/api/v1/auth/logout", headers=headers)
    assert res.status_code == 204

    # Reusing the revoked token must fail with 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.get("/api/v1/tasks", headers=headers).status_code == 401

    # Fresh login issues a new token with a distinct jti that works
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "logout@example.com", "password": "StrongPass123"},
    )
    assert login_res.status_code == 200
    new_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200


# ---------------------------------------------------------------------------
# Item 18: Exhaustive two-user isolation matrix for EVERY route
# ---------------------------------------------------------------------------
def test_two_user_isolation_matrix_all_endpoints(client) -> None:
    headers_a, _ = register_and_get_headers(client, email="iso_a@example.com", full_name="User A")
    headers_b, _ = register_and_get_headers(client, email="iso_b@example.com", full_name="User B")

    # User A creates two tasks with a shared prefix "sharedproject"
    t1 = client.post(
        "/api/v1/tasks",
        json={"title": "Sharedproject Alpha Secret", "priority": "high", "category": "Work"},
        headers=headers_a,
    ).json()
    t2 = client.post(
        "/api/v1/tasks",
        json={"title": "Sharedproject Beta Secret", "priority": "medium", "category": "Work"},
        headers=headers_a,
    ).json()

    # User B creates one task with the same prefix
    client.post(
        "/api/v1/tasks",
        json={"title": "Sharedproject Public B", "priority": "low", "category": "Personal"},
        headers=headers_b,
    )

    # Every task-id route accessed by User B against User A's task must return 404
    assert client.get(f"/api/v1/tasks/{t1['id']}", headers=headers_b).status_code == 404
    assert client.patch(
        f"/api/v1/tasks/{t1['id']}",
        json={"title": "Hacked"},
        headers=headers_b,
    ).status_code == 404
    assert client.post(f"/api/v1/tasks/{t1['id']}/complete", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/tasks/{t1['id']}/similar", headers=headers_b).status_code == 404
    assert client.post(
        "/api/v1/ml/feedback",
        json={"task_id": t1["id"], "corrected_category": "Finance"},
        headers=headers_b,
    ).status_code == 404
    assert client.delete(f"/api/v1/tasks/{t1['id']}", headers=headers_b).status_code == 404

    # User A submits feedback; User B must NOT see it
    fb = client.post(
        "/api/v1/ml/feedback",
        json={"task_id": t1["id"], "corrected_category": "Education"},
        headers=headers_a,
    )
    assert fb.status_code == 201
    assert client.get("/api/v1/ml/feedback", headers=headers_b).json()["total"] == 0

    # Shared-prefix autocomplete must only return B's own task
    ac = client.get("/api/v1/search/autocomplete?q=sharedproject", headers=headers_b).json()
    assert [s["title"] for s in ac["suggestions"]] == ["Sharedproject Public B"]

    # Prioritized, next, heap recs, ml recs must never leak A's task IDs
    a_ids = {t1["id"], t2["id"]}
    for path in (
        "/api/v1/tasks/prioritized",
        "/api/v1/tasks/recommendations",
        "/api/v1/ml/recommendations",
    ):
        body = client.get(path, headers=headers_b).json()
        for item in body["items"]:
            tid = item.get("id") or item["task"]["id"]
            assert tid not in a_ids, f"Leak in {path}: {tid}"

    next_b = client.get("/api/v1/tasks/next", headers=headers_b).json()
    assert next_b["task"]["id"] not in a_ids

    # Undo & undo history must only touch B's own stack
    hist_b = client.get("/api/v1/tasks/undo/history", headers=headers_b).json()
    assert all(entry["task_id"] not in a_ids for entry in hist_b["items"])
    undo_b = client.post("/api/v1/tasks/undo", headers=headers_b)
    assert undo_b.status_code == 200
    assert undo_b.json()["task_id"] not in a_ids
    # User A's tasks must still exist unchanged
    assert client.get(f"/api/v1/tasks/{t1['id']}", headers=headers_a).status_code == 200
    assert client.get(f"/api/v1/tasks/{t2['id']}", headers=headers_a).status_code == 200

    # Analytics & DSA status reflect only B's remaining 0 tasks
    ov_b = client.get("/api/v1/analytics/overview", headers=headers_b).json()
    assert ov_b["summary"]["total_tasks"] == 0
    dsa_b = client.get("/api/v1/dsa/status", headers=headers_b).json()
    assert dsa_b["priority_queue_size"] == 0
    assert dsa_b["trie_indexed_tasks"] == 0
