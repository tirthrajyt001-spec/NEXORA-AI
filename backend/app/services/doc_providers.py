"""Modular answer-provider interface for Document Intelligence.

Separates today's zero-cost **extractive passage retrieval** (TF-IDF + cosine
similarity + TopKMinHeap, zero external AI APIs) from optional future
**generative QA** providers such as a local Ollama server.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedPassage:
    """Single source-cited chunk retrieved by cosine similarity."""

    rank: int
    document_id: int
    filename: str
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    similarity_score: float
    text: str


@dataclass(frozen=True)
class ProviderResult:
    """Standardized output returned by any DocumentAnswerProvider."""

    mode: str  # "extractive_retrieval" | "generative_qa"
    generative_ai_used: bool
    provider_name: str
    disclaimer: str
    answer: str | None
    passages: list[RetrievedPassage]


class ProviderUnavailableError(RuntimeError):
    """Raised when a requested provider (e.g. Ollama) is not configured/available."""


class DocumentAnswerProvider(ABC):
    """Extension seam for plugging in extractive search or local/remote LLMs."""

    provider_id: str
    display_name: str
    mode: str
    generative_ai: bool
    description: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this provider can serve requests in the current environment."""

    @abstractmethod
    def build_response(
        self,
        query: str,
        passages: list[RetrievedPassage],
    ) -> ProviderResult:
        """Return retrieved passages (and optionally a synthesized answer)."""


class ExtractivePassageProvider(DocumentAnswerProvider):
    """Default zero-cost provider returning exact matching PDF passages with citations."""

    provider_id = "extractive"
    display_name = "Local TF-IDF Extractive Retrieval"
    mode = "extractive_retrieval"
    generative_ai = False
    description = (
        "Free, offline lexical/subword TF-IDF + cosine similarity retrieval. "
        "Returns exact document passages with page citations; does NOT generate or paraphrase answers."
    )

    def is_available(self) -> bool:
        return True

    def build_response(
        self,
        query: str,
        passages: list[RetrievedPassage],
    ) -> ProviderResult:
        del query  # Extractive mode never synthesizes new prose.
        return ProviderResult(
            mode=self.mode,
            generative_ai_used=False,
            provider_name=self.provider_id,
            disclaimer=(
                "Extractive document search only (no generative AI or external API used). "
                "Showing verbatim text passages ranked by TF-IDF cosine similarity."
            ),
            answer=None,
            passages=passages,
        )


class OllamaProviderStub(DocumentAnswerProvider):
    """Future integration placeholder for local Ollama RAG synthesis.

    Makes ZERO network calls and returns unavailable until explicitly wired
    to a running Ollama instance by a developer.
    """

    provider_id = "ollama"
    display_name = "Ollama Local LLM (Future Integration)"
    mode = "generative_qa"
    generative_ai = True
    description = (
        "Modular stub for future local LLM answer synthesis (e.g., Ollama qwen2.5:3b / llama3.2:3b) "
        "grounded on retrieved passages. Not enabled in this build."
    )

    def is_available(self) -> bool:
        return False

    def build_response(
        self,
        query: str,
        passages: list[RetrievedPassage],
    ) -> ProviderResult:
        raise ProviderUnavailableError(
            "Ollama generative QA provider is not enabled in this build. "
            "Use provider='extractive' for free offline passage retrieval."
        )


_PROVIDERS: dict[str, DocumentAnswerProvider] = {
    "extractive": ExtractivePassageProvider(),
    "ollama": OllamaProviderStub(),
}


def get_answer_provider(provider_id: str = "extractive") -> DocumentAnswerProvider:
    provider = _PROVIDERS.get(provider_id)
    if provider is None:
        raise ProviderUnavailableError(f"Unknown document provider: '{provider_id}'.")
    return provider


def list_answer_providers() -> list[DocumentAnswerProvider]:
    return list(_PROVIDERS.values())
