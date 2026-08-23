"""API routers package."""

from app.routers.alerts import router as alerts_router
from app.routers.audit import router as audit_router
from app.routers.auth import router as auth_router
from app.routers.dashboard import router as dashboard_router
from app.routers.device_metrics import router as device_metrics_router
from app.routers.devices import router as devices_router
from app.routers.health import router as health_router
from app.routers.metrics import router as metrics_router
from app.routers.users import router as users_router

ALL_ROUTERS = (
    auth_router,
    users_router,
    devices_router,
    metrics_router,
    device_metrics_router,
    alerts_router,
    audit_router,
    dashboard_router,
    health_router,
)
