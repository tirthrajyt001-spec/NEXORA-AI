from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.dsa import AutocompleteResponse, AutocompleteSuggestion
from app.services.dsa_service import dsa_registry

router = APIRouter(prefix="/search", tags=["Search & DSA"])


@router.get(
    "/autocomplete",
    response_model=AutocompleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Prefix autocomplete using Trie, DFS, and HashMap",
)
def autocomplete(
    current_user: CurrentUser,
    db: DbSession,
    q: str = Query(..., min_length=1, max_length=100, description="Prefix to search"),
    limit: int = Query(default=10, ge=1, le=25),
) -> AutocompleteResponse:
    """
    Search only the authenticated user's tasks using:
    1. Prefix Trie traversal to locate the prefix subtree.
    2. Iterative DFS to collect matching task tokens.
    3. Per-user HashMap lookup to enrich task metadata in O(1) average time.
    """
    raw = dsa_registry.autocomplete(
        user_id=current_user.id,
        query=q,
        limit=limit,
        db=db,
    )
    suggestions = [AutocompleteSuggestion(**item) for item in raw]
    return AutocompleteResponse(
        query=q,
        count=len(suggestions),
        suggestions=suggestions,
    )
