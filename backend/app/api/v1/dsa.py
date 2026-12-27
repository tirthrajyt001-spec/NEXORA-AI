from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.dsa import UserDSAStatusResponse
from app.services.dsa_service import dsa_registry

router = APIRouter(prefix="/dsa", tags=["Search & DSA"])


@router.get(
    "/status",
    response_model=UserDSAStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect current user's isolated DSA engine metrics",
)
def get_dsa_status(
    current_user: CurrentUser,
    db: DbSession,
) -> UserDSAStatusResponse:
    """Return live size/diagnostics for only the authenticated user's DSA structures."""
    snapshot = dsa_registry.status_snapshot(user_id=current_user.id, db=db)
    return UserDSAStatusResponse(**snapshot)
