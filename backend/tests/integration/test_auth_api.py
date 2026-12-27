from fastapi.testclient import TestClient


def test_health_and_swagger_docs(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "NEXORA AI" in docs.text

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/tasks" in paths


def test_security_headers_present(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_register_login_and_me_flow(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "  Aarav@Example.COM ",
            "full_name": "Aarav Sharma",
            "password": "Password123",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["user"]["email"] == "aarav@example.com"
    assert "password_hash" not in reg_data["user"]
    assert "password" not in reg_data["user"]

    # Duplicate email (case-insensitive) should fail with 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "aarav@example.com",
            "full_name": "Duplicate User",
            "password": "Password123",
        },
    )
    assert dup.status_code == 409

    # Valid login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "aarav@example.com", "password": "Password123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    # Protected /me endpoint
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "aarav@example.com"


def test_login_invalid_credentials_uniform_error(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "priya@example.com",
            "full_name": "Priya Verma",
            "password": "Password123",
        },
    )

    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "priya@example.com", "password": "WrongPassword1"},
    )
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword1"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json()["detail"] == unknown_email.json()["detail"]


def test_auth_validation_rejects_bad_inputs(client: TestClient) -> None:
    bad_email = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "full_name": "Test", "password": "Password123"},
    )
    weak_pw = client.post(
        "/api/v1/auth/register",
        json={"email": "ok@example.com", "full_name": "Test", "password": "onlyletters"},
    )
    short_pw = client.post(
        "/api/v1/auth/register",
        json={"email": "ok@example.com", "full_name": "Test", "password": "Ab1"},
    )
    no_token = client.get("/api/v1/auth/me")
    bad_token = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})

    assert bad_email.status_code == 422
    assert weak_pw.status_code == 422
    assert short_pw.status_code == 422
    assert no_token.status_code == 401
    assert bad_token.status_code == 401
