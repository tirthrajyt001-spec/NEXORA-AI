from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ml.preprocessing import ALLOWED_CATEGORIES
from app.schemas.task import TaskResponse, _clean_tags


class PredictCategoryRequest(BaseModel):
    """Input payload for task category classification."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=15)
    top_k: int = Field(default=3, ge=1, le=6)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return _clean_tags(value)


class CategoryAlternative(BaseModel):
    category: str
    probability: float


class PredictCategoryResponse(BaseModel):
    """Predicted category with confidence, threshold, and low-confidence flag."""

    category: str
    confidence: float
    confidence_threshold: float
    low_confidence: bool
    model_name: str
    model_version: str
    alternatives: list[CategoryAlternative]


class MLCategoriesResponse(BaseModel):
    model_available: bool
    categories: list[str]


class MLMetricsResponse(BaseModel):
    """Raw persisted evaluation report produced by train.py."""

    report: dict[str, Any]


class CategoryFeedbackRequest(BaseModel):
    """User correction for an owned task's predicted category."""

    model_config = ConfigDict(extra="forbid")

    task_id: int = Field(ge=1)
    corrected_category: str = Field(min_length=1, max_length=60)
    predicted_category: str | None = Field(default=None, max_length=60)

    @field_validator("corrected_category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        cleaned = value.strip()
        for canonical in ALLOWED_CATEGORIES:
            if cleaned.lower() == canonical.lower():
                return canonical
        raise ValueError(
            f"Category must be one of: {', '.join(ALLOWED_CATEGORIES)}."
        )


class CategoryFeedbackResponse(BaseModel):
    id: int
    task_id: int | None
    predicted_category: str | None
    corrected_category: str
    ml_confidence: float | None
    model_version: str | None
    created_at: datetime
    updated_task: TaskResponse | None = None


class CategoryFeedbackListResponse(BaseModel):
    total: int
    items: list[CategoryFeedbackResponse]


class SimilarityRecommendationDTO(BaseModel):
    rank: int
    similarity_score: float
    priority_score: float
    normalized_urgency_score: float
    combined_score: float
    reason: str
    task: TaskResponse


class PersonalizedRecommendationsResponse(BaseModel):
    strategy: str
    quality_evaluated: bool = False
    evaluation_note: str = (
        "Recommendation quality has not been evaluated offline or with user studies."
    )
    total_pending: int
    k: int
    items: list[SimilarityRecommendationDTO]


class SimilarTasksResponse(BaseModel):
    target_task_id: int
    algorithm: str = "TFIDF_CosineSimilarity_TopKMinHeap"
    quality_evaluated: bool = False
    k: int
    items: list[SimilarityRecommendationDTO]
