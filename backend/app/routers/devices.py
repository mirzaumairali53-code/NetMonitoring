"""Device management endpoints + agent API-key rotation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError

from app.dependencies import AdminUser, DBSession, CurrentUser, client_ip
from app.models import Device, DeviceStatus, User
from app.schemas.common import Page, PaginationParams, paginate
from app.schemas.device import (
    ApiKeyResponse,
    DeviceCreate,
    DeviceOut,
    DeviceUpdate,
    DeviceWithKey,
)
from app.services import device_service

router = APIRouter(prefix="/devices", tags=["Devices"])

_API_KEY_NOTE = (
    "Store the API key now - only a SHA-256 fingerprint is persisted server-side."
)


@router.get("", response_model=Page[DeviceOut], summary="List devices (role-scoped)")
async def list_devices(
    db: DBSession,
    current_user: CurrentUser,
    params: PaginationParams = Depends(),
    status_filter: DeviceStatus | None = Query(default=None, alias="status"),
    include_inactive: bool = False,
) -> Page[DeviceOut]:
    devices, total = device_service.list_devices(
        db,
        current_user,
        status_filter=status_filter,
        include_inactive=include_inactive and current_user.is_admin,
        page=params.page,
        page_size=params.page_size,
    )
    return paginate([DeviceOut.model_validate(d) for d in devices], total, params)


@router.post(
    "",
    response_model=DeviceWithKey,
    status_code=status.HTTP_201_CREATED,
    summary="Register a device (admin)",
    responses={201: {"description": "Created - the API key is returned exactly once"}},
)
async def create_device(
    payload: DeviceCreate,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> DeviceWithKey:
    device, plaintext_key = device_service.create_device(db, payload, admin, client_ip(request))
    body = DeviceWithKey.model_validate(device).model_dump()
    return DeviceWithKey(**{**body, "api_key": plaintext_key})


@router.get("/{device_id}", response_model=DeviceOut, summary="Get a device")
async def get_device(
    device_id: int,
    db: DBSession,
    current_user: CurrentUser,
) -> DeviceOut:
    try:
        device = device_service.get_device_scoped(db, device_id, current_user)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    return DeviceOut.model_validate(device)


@router.put("/{device_id}", response_model=DeviceOut, summary="Update a device (admin)")
async def update_device(
    device_id: int,
    payload: DeviceUpdate,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> DeviceOut:
    try:
        device = device_service.get_device_scoped(db, device_id, admin)
        device = device_service.update_device(db, device, payload, admin, client_ip(request))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return DeviceOut.model_validate(device)


@router.delete(
    "/{device_id}",
    response_model=DeviceOut,
    summary="Deactivate a device (soft delete, admin)",
    description="The API key stops working immediately; metric history is preserved.",
)
async def delete_device(
    device_id: int,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> DeviceOut:
    try:
        device = device_service.get_device_scoped(db, device_id, admin)
        device = device_service.deactivate_device(db, device, admin, client_ip(request))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return DeviceOut.model_validate(device)


@router.post(
    "/{device_id}/rotate-key",
    response_model=ApiKeyResponse,
    summary="Regenerate a device API key (admin)",
    responses={200: {"description": _API_KEY_NOTE}},
)
async def rotate_api_key(
    device_id: int,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> ApiKeyResponse:
    try:
        device = device_service.get_device_scoped(db, device_id, admin)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    plaintext_key = device_service.regenerate_api_key(db, device, admin, client_ip(request))
    return ApiKeyResponse(device_id=device.id, api_key=plaintext_key, message=_API_KEY_NOTE)

