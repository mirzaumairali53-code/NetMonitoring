"""Health probe - reports application and database status."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app import __version__
from app.database import check_database_connection
from app.schemas.dashboard import HealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health (public)",
    responses={503: {"description": "Database unavailable"}},
)
async def health(response: Response) -> HealthResponse:
    db_ok = check_database_connection()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="unavailable", version=__version__)
    return HealthResponse(status="ok", database="connected", version=__version__)
