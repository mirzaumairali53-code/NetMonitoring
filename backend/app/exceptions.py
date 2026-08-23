"""Centralised exception handling -> consistent JSON error envelopes.

Client-facing responses never include stack traces or internals; the technical
detail is logged server-side instead.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

from app.utils import new_request_id

logger = logging.getLogger("app.errors")


def _envelope(detail: str, request_id: str) -> dict:
    return {"detail": detail, "request_id": request_id}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        rid = new_request_id()
        if exc.status_code >= 500:
            logger.error("HTTPException %s: %s [%s]", exc.status_code, exc.detail, rid)
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(str(exc.detail), rid),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        rid = new_request_id()
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "body"
        message = f"Validation failed for '{field}': {first.get('msg', 'invalid value')}"
        logger.info("422 validation error on %s%s [%s]", request.url.path, message, rid)
        return JSONResponse(status_code=422, content=_envelope(message, rid))

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        rid = new_request_id()
        logger.warning("Rate limit exceeded on %s from %s [%s]",
                       request.url.path, request.client.host if request.client else "?", rid)
        return JSONResponse(
            status_code=429,
            content=_envelope("Too many requests. Please slow down and try again later.", rid),
            headers={"Retry-After": "60"},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_handler(request: Request, exc: IntegrityError) -> JSONResponse:
        rid = new_request_id()
        logger.error("Integrity conflict on %s: %s [%s]", request.url.path, exc.orig, rid)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_envelope("The request conflicts with existing data.", rid),
        )

    @app.exception_handler(OperationalError)
    @app.exception_handler(DBAPIError)
    async def database_handler(request: Request, exc: Exception) -> JSONResponse:
        rid = new_request_id()
        logger.exception("Database failure on %s [%s]", request.url.path, rid)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_envelope("A database error occurred. Please retry shortly.", rid),
        )

    @app.exception_handler(LookupError)
    async def not_found_handler(request: Request, exc: LookupError) -> JSONResponse:
        rid = new_request_id()
        return JSONResponse(status_code=404, content=_envelope(str(exc), rid))

    @app.exception_handler(PermissionError)
    async def forbidden_handler(request: Request, exc: PermissionError) -> JSONResponse:
        rid = new_request_id()
        return JSONResponse(status_code=403, content=_envelope(str(exc), rid))

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        rid = new_request_id()
        logger.info("400 business-rule violation on %s: %s [%s]", request.url.path, exc, rid)
        return JSONResponse(status_code=400, content=_envelope(str(exc), rid))

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        rid = new_request_id()
        logger.exception("Unhandled error on %s [%s]", request.url.path, rid)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("An internal server error occurred.", rid),
        )
