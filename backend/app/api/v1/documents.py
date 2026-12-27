from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.document import (
    DocumentChunksListResponse,
    DocumentListResponse,
    DocumentProviderInfo,
    DocumentProvidersResponse,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
)
from app.services.doc_providers import list_answer_providers
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Document Intelligence"])


@router.get(
    "/providers",
    response_model=DocumentProvidersResponse,
    status_code=status.HTTP_200_OK,
    summary="List document retrieval / future LLM providers",
)
def get_document_providers() -> DocumentProvidersResponse:
    """Expose active extractive retrieval mode and future generative LLM provider stubs."""
    providers = list_answer_providers()
    return DocumentProvidersResponse(
        default_provider="extractive",
        providers=[
            DocumentProviderInfo(
                id=p.provider_id,
                name=p.display_name,
                mode=p.mode,  # type: ignore[arg-type]
                generative_ai=p.generative_ai,
                available=p.is_available(),
                description=p.description,
            )
            for p in providers
        ],
    )


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload, validate, extract, and chunk a PDF document",
    responses={
        409: {"description": "Per-user document quota exceeded"},
        413: {"description": "PDF file too large"},
        422: {"description": "Invalid, encrypted, corrupt, or image-only PDF"},
    },
)
async def upload_document(
    current_user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(..., description="PDF document (max 10 MB, max 100 pages)"),
) -> DocumentResponse:
    """Safely validate and ingest a PDF into the authenticated user's isolated index."""
    return await DocumentService(db).upload_pdf(user_id=current_user.id, file=file)


@router.get(
    "",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List current user's uploaded documents",
)
def list_documents(
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentListResponse:
    """Return metadata for PDFs belonging strictly to the authenticated user."""
    return DocumentService(db).list_documents(user_id=current_user.id)


@router.post(
    "/search",
    response_model=DocumentSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve top-K relevant PDF passages via TF-IDF cosine similarity",
    responses={
        404: {"description": "Filtered document not found"},
        503: {"description": "Requested provider is unavailable"},
    },
)
def search_documents(
    payload: DocumentSearchRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentSearchResponse:
    """Perform free, offline extractive passage retrieval over the user's PDFs."""
    return DocumentService(db).search_documents(user_id=current_user.id, payload=payload)


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get metadata for a single document",
    responses={404: {"description": "Document not found"}},
)
def get_document(
    document_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentResponse:
    return DocumentService(db).get_document(user_id=current_user.id, document_id=document_id)


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunksListResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect extracted page-referenced text chunks for a document",
    responses={404: {"description": "Document not found"}},
)
def get_document_chunks(
    document_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentChunksListResponse:
    return DocumentService(db).get_document_chunks(
        user_id=current_user.id,
        document_id=document_id,
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document, its chunks, and its stored PDF file",
    responses={404: {"description": "Document not found"}},
)
def delete_document(
    document_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    DocumentService(db).delete_document(user_id=current_user.id, document_id=document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
