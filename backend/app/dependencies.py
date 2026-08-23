"""FastAPI dependencies: DB session, JWT auth, RBAC guards, API-key auth."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Device, User
from app.security import TokenError, decode_access_token
from app.utils import hash_api_key, mask_secret

logger = logging.getLogger("app.auth")

# auto_error=False lets us emit a consistent JSON 401 envelope ourselves.
_bearer_scheme = HTTPBearer(auto_error=False)

DBSession = Annotated[Session, Depends(get_db)]


def client_ip(request: Request) -> str | None:
    """Best-effort client IP honouring the reverse proxy headers."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.client.host if request.client else None


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer_scheme)],
    db: DBSession,
) -> User:
    """Resolve the authenticated dashboard/API user from a Bearer token."""
    if credentials is None or not credentials.credentials:
        raise _unauthorized("Not authenticated")

    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise _unauthorized(str(exc)) from exc

    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError) as exc:
        raise _unauthorized("Invalid token subject") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        logger.info("Authentication rejected for missing/inactive user id=%s", user_id)
        raise _unauthorized("User not found or inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(current_user: CurrentUser) -> User:
    """Admin-only guard."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return current_user


AdminUser = Annotated[User, Depends(require_admin)]


async def get_device_by_api_key(request: Request, db: DBSession) -> Device:
    """Authenticate a monitoring agent via the X-API-Key header."""
    api_key = request.headers.get("x-api-key")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    device = (
        db.query(Device)
        .filter(
            Device.api_key == hash_api_key(api_key.strip()),
            Device.is_active.is_(True),  # type: ignore[union-attr]
        )
        .first()
    )
    if device is None:
        logger.warning(
            "Rejected agent request with unknown/revoked API key %s from %s",
            mask_secret(api_key),
            client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return device


AgentDevice = Annotated[Device, Depends(get_device_by_api_key)]
