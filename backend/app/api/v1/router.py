from fastapi import APIRouter

from app.api.deps import DbSession
from app.api.v1 import analytics, auth, documents, dsa, ml, search, tasks
from app.core.config import get_settings
from app.db.session import check_db_health
from app.schemas.task import HealthResponse

api_router = APIRouter()


@api_router.get(
    "/health",
    response_model=HealthResponse,
    tags=["System"],
    summary="Check API and database health",
)
def health_check(db: DbSession) -> HealthResponse:
    """Verify FastAPI service liveness and SQLite database connectivity."""
    settings = get_settings()
    db_ok = check_db_health(db)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        database_connected=db_ok,
    )


api_router.include_router(auth.router)
api_router.include_router(tasks.router)
api_router.include_router(search.router)
api_router.include_router(dsa.router)
api_router.include_router(ml.router)
api_router.include_router(analytics.router)
api_router.include_router(documents.router)
