from datetime import timedelta

import pytest

from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.base import utc_now
from app.db.models.task import TaskPriority, TaskStatus
from app.services.task_service import compute_priority_score


def test_password_hash_is_salted_and_verifies() -> None:
    plain = "SecurePassword99"
    hash_one = hash_password(plain)
    hash_two = hash_password(plain)

    assert hash_one != plain
    assert hash_one != hash_two  # Argon2id uses random per-password salt
    assert hash_one.startswith("$argon2id$")
    assert verify_password(plain, hash_one) is True
    assert verify_password("WrongPassword99", hash_one) is False


def test_jwt_create_and_decode_round_trip() -> None:
    token = create_access_token(subject="42")
    payload = decode_access_token(token)
    assert payload["sub"] == "42"
    assert payload["type"] == "access"


def test_jwt_tampered_token_raises_unauthorized() -> None:
    token = create_access_token(subject="42")
    tampered = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    with pytest.raises(UnauthorizedError):
        decode_access_token(tampered)


def test_priority_score_ordering_and_terminal_states() -> None:
    now = utc_now()
    overdue_critical = compute_priority_score(
        TaskPriority.CRITICAL,
        now - timedelta(hours=5),
        TaskStatus.TODO,
    )
    future_low = compute_priority_score(
        TaskPriority.LOW,
        now + timedelta(days=30),
        TaskStatus.TODO,
    )
    completed = compute_priority_score(
        TaskPriority.CRITICAL,
        now - timedelta(hours=5),
        TaskStatus.COMPLETED,
    )
    archived = compute_priority_score(
        TaskPriority.HIGH,
        now + timedelta(hours=2),
        TaskStatus.ARCHIVED,
    )

    assert overdue_critical > future_low
    assert completed == 0.0
    assert archived == 0.0
