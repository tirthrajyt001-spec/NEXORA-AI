from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.analytics import AnalyticsOverviewResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Get real productivity analytics aggregated via Pandas and NumPy",
)
def get_analytics_overview(
    current_user: CurrentUser,
    db: DbSession,
    days: int = Query(default=14, ge=7, le=90),
    tz_offset_minutes: int = Query(
        default=0,
        ge=-720,
        le=840,
        description="Client UTC offset in minutes (e.g. 330 for IST UTC+05:30).",
    ),
) -> AnalyticsOverviewResponse:
    """Return KPI counts, category/priority/status breakdowns, daily trends, and upcoming deadlines."""
    return AnalyticsService(db).get_overview(
        user_id=current_user.id,
        days=days,
        tz_offset_minutes=tz_offset_minutes,
    )
