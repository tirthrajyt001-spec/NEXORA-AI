from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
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
    },
)
def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    """Create a new user account with Argon2id password hashing and return a JWT token."""
    service = AuthService(UserRepository(db))
    return service.register(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Log in and receive a JWT access token",
    responses={
        401: {"description": "Invalid email or password"},
    },
)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Authenticate an existing user and issue a signed Bearer JWT token."""
    service = AuthService(UserRepository(db))
    return service.login(payload)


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
