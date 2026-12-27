from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


ALLOWED_JWT_ALGORITHMS: frozenset[str] = frozenset({"HS256"})


class Settings(BaseSettings):
    """Environment-driven configuration for NEXORA AI backend."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "NEXORA AI"
    app_env: str = "development"
    app_version: str = "0.1.0"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'nexora.db').as_posix()}"

    # Document Intelligence (local free storage, strictly per-user namespaced)
    documents_dir: str = str((BACKEND_DIR / "data" / "documents").resolve())
    max_pdf_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_pdf_pages: int = 100
    max_documents_per_user: int = 25

    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Optional single-container deployment: serve built React Vite `dist/` from FastAPI.
    frontend_dist_dir: str | None = None

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 32 or cleaned.startswith("CHANGE_ME"):
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters and not a placeholder value."
            )
        return cleaned

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in ALLOWED_JWT_ALGORITHMS:
            allowed = ", ".join(sorted(ALLOWED_JWT_ALGORITHMS))
            raise ValueError(f"JWT_ALGORITHM must be one of: {allowed}.")
        return cleaned

    @field_validator("jwt_access_token_expire_minutes")
    @classmethod
    def validate_token_expiry(cls, value: int) -> int:
        if value < 5 or value > 43200:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 43200.")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url")
    @classmethod
    def resolve_relative_sqlite_url(cls, value: str) -> str:
        """Resolve relative sqlite:///./... URLs against backend/ for consistent startup."""
        prefix = "sqlite:///./"
        if value.startswith(prefix):
            relative_path = value[len(prefix) :]
            resolved = (BACKEND_DIR / relative_path).resolve()
            return f"sqlite:///{resolved.as_posix()}"
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
