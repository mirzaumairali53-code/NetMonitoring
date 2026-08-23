"""User management endpoints (admin-only, except self-profile reads)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError

from app.dependencies import AdminUser, DBSession, CurrentUser, client_ip
from app.models import User
from app.schemas.common import Page, PaginationParams, paginate
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services import user_service

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "",
    response_model=Page[UserOut],
    summary="List users",
    responses={403: {"description": "Administrator privileges required"}},
)
async def list_users(
    db: DBSession,
    admin: AdminUser,
    params: PaginationParams = Depends(),
    include_inactive: bool = True,
) -> Page[UserOut]:
    users, total = user_service.list_users(
        db, page=params.page, page_size=params.page_size, include_inactive=include_inactive
    )
    return paginate([UserOut.model_validate(u) for u in users], total, params)


@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user",
    responses={409: {"description": "Username or email already exists"}},
)
async def create_user(
    payload: UserCreate,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> UserOut:
    try:
        user = user_service.create_user(db, payload, admin, client_ip(request))
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Username or email already exists"
        ) from exc
    return UserOut.model_validate(user)


@router.get("/{user_id}", response_model=UserOut, summary="Get a user")
async def get_user(
    user_id: int,
    db: DBSession,
    current_user: CurrentUser,
) -> UserOut:
    if not current_user.is_admin and current_user.id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You may only view your own profile")
    try:
        user = user_service.get_user_or_404(db, user_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return UserOut.model_validate(user)


@router.put("/{user_id}", response_model=UserOut, summary="Update a user")
async def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> UserOut:
    try:
        user = user_service.get_user_or_404(db, user_id)
        user = user_service.update_user(db, user, payload, admin, client_ip(request))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except user_service.LastAdminError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return UserOut.model_validate(user)


@router.delete(
    "/{user_id}",
    response_model=UserOut,
    summary="Deactivate a user (soft delete)",
)
async def delete_user(
    user_id: int,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> UserOut:
    try:
        user = user_service.get_user_or_404(db, user_id)
        user = user_service.deactivate_user(db, user, admin, client_ip(request))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except user_service.LastAdminError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return UserOut.model_validate(user)

