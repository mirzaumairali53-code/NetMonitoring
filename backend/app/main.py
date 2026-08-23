"""NetMonitor API entrypoint.

Creates and configures the FastAPI application: CORS, security headers,
rate limiting, centralised error handling, routers and the background
heartbeat/offline monitor.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import settings
from app.exceptions import register_exception_handlers
from app.logging_config import configure_logging
from app.rate_limit import limiter
from app.routers import ALL_ROUTERS
from app.services import offline_monitor


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.LOG_LEVEL)
    logger = logging.getLogger("app.main")
    logger.info("NetMonitor %s starting (environment=%s)", __version__, settings.ENVIRONMENT)
    offline_monitor.start(app.state)
    yield
    await offline_monitor.stop()
    logger.info("NetMonitor shutdown complete")


def create_app() -> FastAPI:
    app = FastAPI(
        title="NetMonitor API",
        description=(
            "Secure Network & System Monitoring Dashboard REST API.\n\n"
            "* Dashboard users authenticate with JWT bearer tokens (`/api/auth/login`).\n"
            "* Monitoring agents authenticate with the `X-API-Key` header "
            "(never in URL parameters)."
        ),
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ---- security middleware -------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,  # never "*"
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key"],
        max_age=600,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    # ---- rate limiting (handler registered via exception handlers) -------
    app.state.limiter = limiter

    # ---- error handling --------------------------------------------------
    register_exception_handlers(app)

    # ---- routers -----------------------------------------------------------
    for router in ALL_ROUTERS:
        app.include_router(router, prefix="/api")

    frontend_dir = Path(settings.FRONTEND_DIR) if settings.FRONTEND_DIR else None
    if frontend_dir and frontend_dir.is_dir():
        # Dev mode: serve the static dashboard from this server so the UI and
        # API share one origin (production uses nginx - see docker-compose.yml).
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        async def root() -> JSONResponse:
            return JSONResponse(
                {
                    "name": "NetMonitor",
                    "version": __version__,
                    "docs": "/docs",
                    "health": "/api/health",
                }
            )

    return app


app = create_app()
