"""Document Intelligence service: secure PDF upload, PyPDF extraction, chunking,
and per-user extractive TF-IDF cosine similarity retrieval using TopKMinHeap.

Zero paid APIs, zero external network calls, strict per-user isolation.
"""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import unicodedata
from uuid import uuid4

from fastapi import UploadFile, status
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import FeatureUnion
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.db.models.document import Document, DocumentChunk
from app.dsa.priority_heap import HeapEntry
from app.dsa.top_k_heap import select_top_k
from app.ml.preprocessing import MULTILINGUAL_TOKEN_PATTERN
from app.repositories.document_repo import DocumentRepository
from app.schemas.document import (
    DocumentChunkResponse,
    DocumentChunksListResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
    RetrievedPassageDTO,
)
from app.services.doc_providers import (
    ProviderUnavailableError,
    RetrievedPassage,
    get_answer_provider,
)

logger = get_logger(__name__)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MULTISPACE_RE = re.compile(r"\s+")
_ALLOWED_UPLOAD_MIMES = frozenset(
    {
        "",
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
    }
)
_READ_CHUNK_BYTES = 64 * 1024  # 64 KiB streaming read chunks
_PDF_MAGIC_PREFIX = b"%PDF-"


@dataclass(frozen=True)
class ChunkDraft:
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    text: str


def sanitize_pdf_filename(raw_filename: str | None) -> str:
    """Strip path traversal, control chars, and enforce a safe `.pdf` display name."""
    if not raw_filename:
        raise AppException(
            detail="A PDF filename is required.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_DOCUMENT",
        )
    # Strip both POSIX and Windows directory components defensively.
    name = PurePosixPath(raw_filename).name
    name = PureWindowsPath(name).name
    name = _CONTROL_CHARS_RE.sub("", name).strip()
    name = _MULTISPACE_RE.sub(" ", name)
    if not name or not name.lower().endswith(".pdf"):
        raise AppException(
            detail="Only PDF files (.pdf) are accepted.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_FILE_TYPE",
        )
    if len(name) > 180:
        stem = name[:-4][:176].rstrip()
        name = f"{stem}.pdf"
    return name


def normalize_page_text(text: str) -> str:
    """Normalize extracted PDF text with Unicode NFC while preserving Devanagari matras."""
    cleaned = unicodedata.normalize("NFC", text or "")
    cleaned = cleaned.replace("\x00", " ")
    cleaned = _MULTISPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def extract_pdf_pages(raw_bytes: bytes, *, max_pages: int) -> list[tuple[int, str]]:
    """Extract normalized text per page using PyPDF; reject corrupt/encrypted/empty PDFs."""
    try:
        reader = PdfReader(BytesIO(raw_bytes))
    except (PdfReadError, ValueError, TypeError, OSError) as exc:
        raise AppException(
            detail="The uploaded file could not be parsed as a valid PDF.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="CORRUPT_PDF",
        ) from exc

    if reader.is_encrypted:
        raise AppException(
            detail="Password-protected or encrypted PDFs are not supported.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ENCRYPTED_PDF",
        )

    page_count = len(reader.pages)
    if page_count == 0:
        raise AppException(
            detail="The uploaded PDF contains zero pages.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="EMPTY_PDF",
        )
    if page_count > max_pages:
        raise AppException(
            detail=f"PDF exceeds the maximum allowed limit of {max_pages} pages.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="PDF_TOO_MANY_PAGES",
        )

    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:  # pypdf can raise varied errors on malformed page streams
            logger.warning("Failed to extract text from PDF page %s: %s", idx, exc)
            raw_text = ""
        normalized = normalize_page_text(raw_text)
        pages.append((idx, normalized))

    if not any(text for _, text in pages):
        raise AppException(
            detail=(
                "No extractable text was found in this PDF. "
                "Scanned or image-only PDFs require OCR, which is not included in this build."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="NO_EXTRACTABLE_TEXT",
        )
    return pages


def chunk_pages(
    pages: list[tuple[int, str]],
    *,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> list[ChunkDraft]:
    """Split each page into overlapping, word-boundary-aware chunks preserving page_number."""
    if chunk_size < 100 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("Require chunk_size >= 100 and 0 <= chunk_overlap < chunk_size.")

    drafts: list[ChunkDraft] = []
    global_idx = 0

    for page_number, text in pages:
        if not text:
            continue
        length = len(text)
        start = 0
        while start < length:
            raw_end = min(start + chunk_size, length)
            end = raw_end
            if raw_end < length:
                # Snap backward to nearest whitespace so words aren't split mid-token.
                boundary = text.rfind(" ", start + chunk_size // 2, raw_end)
                if boundary > start:
                    end = boundary
            snippet = text[start:end].strip()
            if snippet:
                drafts.append(
                    ChunkDraft(
                        page_number=page_number,
                        chunk_index=global_idx,
                        char_start=start,
                        char_end=end,
                        text=snippet,
                    )
                )
                global_idx += 1
            if end >= length:
                break
            next_start = max(end - chunk_overlap, start + 1)
            # Snap overlap start forward to a clean word boundary when practical.
            if next_start < end:
                space_after = text.find(" ", next_start, end)
                if space_after != -1 and space_after + 1 < end:
                    next_start = space_after + 1
            start = next_start

    return drafts


def _build_search_vectorizer() -> FeatureUnion:
    """Unicode & Devanagari-safe TF-IDF vectorizer (zero external model downloads)."""
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    token_pattern=MULTILINGUAL_TOKEN_PATTERN,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=1,
                    stop_words="english",
                    max_features=20000,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=1,
                    max_features=25000,
                ),
            ),
        ]
    )


def _resolve_safe_storage_path(base_dir: Path, storage_key: str) -> Path:
    resolved_base = base_dir.resolve()
    target = (resolved_base / storage_key).resolve()
    if not target.is_relative_to(resolved_base):
        raise AppException(
            detail="Invalid document storage path.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_STORAGE_PATH",
        )
    return target


class DocumentService:
    """Orchestrates validated PDF ingestion, isolated storage, search, and deletion."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DocumentRepository(db)
        self.settings = get_settings()

    @property
    def _base_dir(self) -> Path:
        return Path(self.settings.documents_dir)

    async def upload_pdf(self, *, user_id: int, file: UploadFile) -> DocumentResponse:
        filename = sanitize_pdf_filename(file.filename)

        content_type = (file.content_type or "").split(";")[0].strip().lower()
        if content_type not in _ALLOWED_UPLOAD_MIMES:
            raise AppException(
                detail=f"Unsupported content type '{content_type}'. Only PDF files are accepted.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="INVALID_MIME_TYPE",
            )

        existing_count = self.repo.count_for_user(user_id)
        if existing_count >= self.settings.max_documents_per_user:
            raise ConflictError(
                f"Document limit reached ({self.settings.max_documents_per_user} PDFs per account). "
                "Delete an existing document before uploading a new one."
            )

        # Stream upload in bounded chunks to prevent memory exhaustion DoS.
        max_bytes = self.settings.max_pdf_size_bytes
        buffer = bytearray()
        while True:
            chunk = await file.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            buffer.extend(chunk)
            if len(buffer) > max_bytes:
                raise AppException(
                    detail=f"PDF exceeds the maximum allowed file size of {max_bytes // (1024 * 1024)} MB.",
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    error_code="FILE_TOO_LARGE",
                )

        raw_bytes = bytes(buffer)
        if not raw_bytes:
            raise AppException(
                detail="The uploaded PDF file is empty.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="EMPTY_FILE",
            )
        if not raw_bytes.lstrip().startswith(_PDF_MAGIC_PREFIX):
            raise AppException(
                detail="File header does not match a valid PDF document (%PDF-).",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="INVALID_PDF_HEADER",
            )

        pages = extract_pdf_pages(raw_bytes, max_pages=self.settings.max_pdf_pages)
        drafts = chunk_pages(pages)
        if not drafts:
            raise AppException(
                detail="Could not create searchable text chunks from this PDF.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="NO_EXTRACTABLE_TEXT",
            )

        storage_key = f"user_{user_id}/{uuid4().hex}.pdf"
        target_path = _resolve_safe_storage_path(self._base_dir, storage_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(raw_bytes)

        doc = Document(
            user_id=user_id,
            filename=filename,
            storage_key=storage_key,
            file_size_bytes=len(raw_bytes),
            page_count=len(pages),
            chunk_count=len(drafts),
            sha256_hash=hashlib.sha256(raw_bytes).hexdigest(),
        )
        chunk_rows = [
            DocumentChunk(
                user_id=user_id,
                page_number=d.page_number,
                chunk_index=d.chunk_index,
                char_start=d.char_start,
                char_end=d.char_end,
                text=d.text,
            )
            for d in drafts
        ]

        try:
            saved = self.repo.create_with_chunks(doc, chunk_rows)
        except Exception:
            # Never leave orphan files behind if DB commit fails.
            target_path.unlink(missing_ok=True)
            raise

        return DocumentResponse.model_validate(saved)

    def list_documents(self, *, user_id: int) -> DocumentListResponse:
        docs = self.repo.list_for_user(user_id)
        return DocumentListResponse(
            total=len(docs),
            max_documents_per_user=self.settings.max_documents_per_user,
            items=[DocumentResponse.model_validate(d) for d in docs],
        )

    def get_document(self, *, user_id: int, document_id: int) -> DocumentResponse:
        doc = self.repo.get_for_user(user_id, document_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        return DocumentResponse.model_validate(doc)

    def get_document_chunks(
        self,
        *,
        user_id: int,
        document_id: int,
    ) -> DocumentChunksListResponse:
        doc = self.repo.get_for_user(user_id, document_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        rows = self.repo.list_chunks_for_user(user_id, document_id=document_id)
        return DocumentChunksListResponse(
            document_id=doc.id,
            filename=doc.filename,
            total_chunks=len(rows),
            items=[
                DocumentChunkResponse(
                    id=chunk.id,
                    document_id=chunk.document_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    text=chunk.text,
                )
                for chunk, _ in rows
            ],
        )

    def delete_document(self, *, user_id: int, document_id: int) -> None:
        doc = self.repo.get_for_user(user_id, document_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        storage_key = doc.storage_key
        self.repo.delete(doc)
        try:
            target_path = _resolve_safe_storage_path(self._base_dir, storage_key)
            target_path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Failed to remove deleted PDF file %s: %s", storage_key, exc)

    def search_documents(
        self,
        *,
        user_id: int,
        payload: DocumentSearchRequest,
    ) -> DocumentSearchResponse:
        # Fail cleanly if caller requests an unavailable provider (e.g. Ollama stub).
        try:
            provider = get_answer_provider(payload.provider)
        except ProviderUnavailableError as exc:
            raise AppException(
                detail=str(exc),
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="PROVIDER_UNAVAILABLE",
            ) from exc

        if not provider.is_available():
            raise AppException(
                detail=(
                    f"Provider '{provider.provider_id}' is not enabled in this build. "
                    "Use provider='extractive' for free offline passage retrieval."
                ),
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="PROVIDER_UNAVAILABLE",
            )

        if payload.document_id is not None:
            doc = self.repo.get_for_user(user_id, payload.document_id)
            if doc is None:
                raise NotFoundError("Document not found.")

        rows = self.repo.list_chunks_for_user(user_id, document_id=payload.document_id)
        if not rows:
            empty_res = provider.build_response(payload.query, [])
            return DocumentSearchResponse(
                query=payload.query,
                mode=empty_res.mode,  # type: ignore[arg-type]
                generative_ai_used=empty_res.generative_ai_used,
                provider_name=empty_res.provider_name,
                disclaimer=empty_res.disclaimer,
                answer=empty_res.answer,
                total_chunks_searched=0,
                returned=0,
                passages=[],
            )

        corpus = [normalize_page_text(chunk.text) for chunk, _ in rows]
        norm_query = normalize_page_text(payload.query)

        vectorizer = _build_search_vectorizer()
        try:
            tfidf_matrix = vectorizer.fit_transform(corpus)
            query_vec = vectorizer.transform([norm_query])
        except ValueError:
            # Handle degenerate stopword-only queries cleanly.
            scores = [0.0] * len(rows)
        else:
            scores = cosine_similarity(query_vec, tfidf_matrix)[0].tolist()

        # Rank strictly positive similarity hits using custom pure-Python TopKMinHeap.
        candidates = [
            HeapEntry(task_id=idx, priority_score=round(float(score), 6), deadline_ts=None)
            for idx, score in enumerate(scores)
            if score > 0.0
        ]
        top_entries = select_top_k(candidates, k=payload.k)

        passages: list[RetrievedPassage] = []
        for rank, entry in enumerate(top_entries, start=1):
            chunk, filename = rows[entry.task_id]
            passages.append(
                RetrievedPassage(
                    rank=rank,
                    document_id=chunk.document_id,
                    filename=filename,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    similarity_score=round(entry.priority_score, 4),
                    text=chunk.text,
                )
            )

        provider_res = provider.build_response(payload.query, passages)
        return DocumentSearchResponse(
            query=payload.query,
            mode=provider_res.mode,  # type: ignore[arg-type]
            generative_ai_used=provider_res.generative_ai_used,
            provider_name=provider_res.provider_name,
            disclaimer=provider_res.disclaimer,
            answer=provider_res.answer,
            total_chunks_searched=len(rows),
            returned=len(provider_res.passages),
            passages=[
                RetrievedPassageDTO(
                    rank=p.rank,
                    document_id=p.document_id,
                    filename=p.filename,
                    page_number=p.page_number,
                    chunk_index=p.chunk_index,
                    char_start=p.char_start,
                    char_end=p.char_end,
                    similarity_score=p.similarity_score,
                    text=p.text,
                )
                for p in provider_res.passages
            ],
        )
