"""Authentication endpoints: login, logout, current profile."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status

from app.config import settings
from app.dependencies import DBSession, client_ip, CurrentUser
from app.models import AuditAction
from app.rate_limit import limiter
from app.schemas.auth import LoginRequest, LogoutResponse, TokenResponse
from app.schemas.user import UserOut
from app.security import create_access_token
from app.services.audit_service import record_audit
from app.services.user_service import authenticate_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Obtain a JWT access token",
    responses={401: {"description": "Invalid credentials"}, 429: {"description": "Too many attempts"}},
)
@limiter.limit(lambda: settings.LOGIN_RATE_LIMIT)
async def login(request: Request, payload: LoginRequest, db: DBSession) -> TokenResponse:
    """Authenticate and receive a signed access token (rate-limited per IP)."""
    user = authenticate_user(db, payload.username, payload.password.get_secret_value())
    ip = client_ip(request)
    if user is None:
        # Audit stores the attempted username only - never the password.
        record_audit(
            db,
            AuditAction.LOGIN_FAILED,
            description=f"Failed login attempt for username '{payload.username}'",
            ip_address=ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token, expires_at = create_access_token(user.id, user.role)
    expires_in = max(1, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    record_audit(
        db,
        AuditAction.LOGIN_SUCCESS,
        user_id=user.id,
        description=f"User '{user.username}' logged in",
        ip_address=ip,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.post("/logout", response_model=LogoutResponse, summary="Invalidate client session")
async def logout(request: Request, current_user: CurrentUser, db: DBSession) -> LogoutResponse:
    """Stateless logout: the client discards its token; event is audited."""
    record_audit(
        db,
        AuditAction.LOGOUT,
        user_id=current_user.id,
        description=f"User '{current_user.username}' logged out",
        ip_address=client_ip(request),
    )
    return LogoutResponse()


@router.get("/me", response_model=UserOut, summary="Current authenticated user")
async def me(current_user: CurrentUser) -> UserOut:
    return UserOut.model_validate(current_user)
