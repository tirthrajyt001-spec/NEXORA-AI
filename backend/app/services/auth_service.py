from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse


class AuthService:
    """Handles user registration, authentication, and JWT token issuance."""

    def __init__(self, user_repo: UserRepository) -> None:
        self.user_repo = user_repo

    def register(self, payload: RegisterRequest) -> TokenResponse:
        existing = self.user_repo.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        password_hash = hash_password(payload.password)
        user = self.user_repo.create(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=password_hash,
        )
        return self._build_token_response(user)

    def login(self, payload: LoginRequest) -> TokenResponse:
        user = self.user_repo.get_by_email(payload.email)
        # Uniform error message prevents account enumeration.
        if user is None or not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise UnauthorizedError("This account is inactive.")

        return self._build_token_response(user)

    def get_active_user(self, user_id: int) -> User:
        user = self.user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Authenticated user no longer exists or is inactive.")
        return user

    @staticmethod
    def _build_token_response(user: User) -> TokenResponse:
        settings = get_settings()
        token = create_access_token(subject=str(user.id))
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=settings.jwt_access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )
