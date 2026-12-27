from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.rate_limit import reset_auth_rate_limiters
from app.db.base import Base
from app.db.session import build_engine
from app.main import create_app
from app.services.dsa_service import dsa_registry


@pytest.fixture()
def test_db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Create a fresh isolated SQLite database and clean DSA cache for every test."""
    dsa_registry.clear_all()
    reset_auth_rate_limiters()
    db_file = tmp_path / "test_nexora.db"
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    import app.db.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        dsa_registry.clear_all()
        reset_auth_rate_limiters()
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(test_db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test database."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        try:
            yield test_db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register_and_get_headers(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    password: str = "StrongPass123",
) -> tuple[dict[str, str], dict]:
    """Helper to register a user and return (Authorization headers, response JSON)."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return headers, data
