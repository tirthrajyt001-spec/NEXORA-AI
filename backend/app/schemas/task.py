from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.task import TaskPriority, TaskStatus


def _clean_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in tags:
        tag = raw.strip().lower()
        if not tag:
            continue
        if len(tag) > 30:
            raise ValueError("Each tag must be 30 characters or fewer.")
        if tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    if len(cleaned) > 15:
        raise ValueError("A task can have at most 15 tags.")
    return cleaned


def _normalize_deadline(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class TaskCreate(BaseModel):
    """Payload to create a new user-owned task."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: TaskPriority = TaskPriority.MEDIUM
    deadline: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10080)
    category: str = Field(default="General", min_length=1, max_length=60)
    auto_classify: bool = Field(
        default=False,
        description="If true, automatically predict category using the trained ML classifier.",
    )
    status: TaskStatus = TaskStatus.TODO
    tags: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category cannot be blank.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return _clean_tags(value)

    @field_validator("deadline")
    @classmethod
    def validate_deadline(cls, value: datetime | None) -> datetime | None:
        return _normalize_deadline(value)


class TaskUpdate(BaseModel):
    """Partial update payload for an existing task."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: TaskPriority | None = None
    deadline: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10080)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    status: TaskStatus | None = None
    tags: list[str] | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category cannot be blank.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_tags(value)

    @field_validator("deadline")
    @classmethod
    def validate_deadline(cls, value: datetime | None) -> datetime | None:
        return _normalize_deadline(value)


class TaskResponse(BaseModel):
    """Serialized task returned to the owning authenticated user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    description: str | None
    category: str
    ml_confidence: float | None
    category_overridden: bool
    priority: TaskPriority
    priority_score: float
    status: TaskStatus
    estimated_minutes: int | None
    deadline: datetime | None
    tags: list[str]
    is_overdue: bool
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    """Paginated list of user-scoped tasks."""

    items: list[TaskResponse]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    """API health check payload."""

    status: str
    app_name: str
    version: str
    database_connected: bool
