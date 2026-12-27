from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.db.models.revoked_token import RevokedToken
from app.db.models.user import User
from app.db.session import SessionLocal
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Validate Bearer JWT and return the active authenticated User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication token is required.")

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    if isinstance(jti, str) and db.get(RevokedToken, jti) is not None:
        raise UnauthorizedError("Token has been revoked. Please log in again.")

    subject = payload.get("sub")
    if subject is None:
        raise UnauthorizedError("Invalid token subject.")

    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token subject.") from exc

    auth_service = AuthService(UserRepository(db))
    return auth_service.get_active_user(user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]
