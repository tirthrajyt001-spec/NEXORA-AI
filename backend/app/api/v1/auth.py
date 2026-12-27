from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete

from app.api.deps import CurrentUser, DbSession, bearer_scheme
from app.core.rate_limit import (
    client_ip_from_request,
    login_rate_limiter,
    register_rate_limiter,
)
from app.core.security import decode_access_token
from app.db.models.revoked_token import RevokedToken
from app.repositories.user_repo import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    responses={
        409: {"description": "Email is already registered"},
        422: {"description": "Validation error"},
        429: {"description": "Rate limit exceeded"},
    },
)
def register(payload: RegisterRequest, request: Request, db: DbSession) -> TokenResponse:
    """Create a new user account with Argon2id password hashing and return a JWT token."""
    register_rate_limiter.check(f"register:{client_ip_from_request(request)}")
    service = AuthService(UserRepository(db))
    return service.register(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Log in and receive a JWT access token",
    responses={
        401: {"description": "Invalid email or password"},
        429: {"description": "Rate limit exceeded"},
    },
)
def login(payload: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    """Authenticate an existing user and issue a signed Bearer JWT token."""
    client_ip = client_ip_from_request(request)
    login_rate_limiter.check(f"login:{client_ip}")
    service = AuthService(UserRepository(db))
    return service.login(payload)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the current Bearer JWT access token",
    responses={
        401: {"description": "Missing or invalid Bearer token"},
    },
)
def logout(
    current_user: CurrentUser,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Response:
    """Persist the token's `jti` in SQLite `revoked_tokens` so it cannot be reused."""
    if credentials is not None:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        exp = payload.get("exp")
        if isinstance(jti, str) and isinstance(exp, (int, float)):
            now = datetime.now(timezone.utc)
            db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
            if db.get(RevokedToken, jti) is None:
                db.add(
                    RevokedToken(
                        jti=jti,
                        user_id=current_user.id,
                        expires_at=datetime.fromtimestamp(exp, tz=timezone.utc),
                    )
                )
            db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user profile",
    responses={
        401: {"description": "Missing or invalid Bearer token"},
    },
)
def get_me(current_user: CurrentUser) -> UserResponse:
    """Return the safe public profile of the currently logged-in user."""
    return UserResponse.model_validate(current_user)
