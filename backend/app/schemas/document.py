from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentResponse(BaseModel):
    """Public metadata for an uploaded PDF (never exposes filesystem path or storage_key)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    filename: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    sha256_hash: str
    created_at: datetime


class DocumentListResponse(BaseModel):
    total: int
    max_documents_per_user: int
    items: list[DocumentResponse]


class DocumentChunkResponse(BaseModel):
    id: int
    document_id: int
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    text: str


class DocumentChunksListResponse(BaseModel):
    document_id: int
    filename: str
    total_chunks: int
    items: list[DocumentChunkResponse]


class DocumentSearchRequest(BaseModel):
    """Request for extractive cosine similarity passage retrieval over user PDFs."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=300)
    k: int = Field(default=5, ge=1, le=20)
    document_id: int | None = Field(default=None, ge=1)
    provider: Literal["extractive", "ollama"] = Field(default="extractive")

    @field_validator("query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Search query cannot be blank.")
        return cleaned


class RetrievedPassageDTO(BaseModel):
    rank: int
    document_id: int
    filename: str
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    similarity_score: float
    text: str


class DocumentSearchResponse(BaseModel):
    """Response clearly distinguishing extractive retrieval from generative AI QA."""

    query: str
    mode: Literal["extractive_retrieval", "generative_qa"]
    generative_ai_used: bool
    provider_name: str
    disclaimer: str
    answer: str | None = None
    total_chunks_searched: int
    returned: int
    passages: list[RetrievedPassageDTO]


class DocumentProviderInfo(BaseModel):
    id: str
    name: str
    mode: Literal["extractive_retrieval", "generative_qa"]
    generative_ai: bool
    available: bool
    description: str


class DocumentProvidersResponse(BaseModel):
    default_provider: str
    providers: list[DocumentProviderInfo]
