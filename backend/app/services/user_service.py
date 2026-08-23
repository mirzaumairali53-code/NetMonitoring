"""User management service with RBAC-aware guards."""

from __future__ import annotations

import logging

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import AuditAction, Device, User, UserRole, user_devices
from app.schemas.user import UserCreate, UserUpdate
from app.security import hash_password, verify_password
from app.services.audit_service import record_audit
from app.utils import utcnow

logger = logging.getLogger("app.users")


class LastAdminError(Exception):
    """Raised when an operation would remove/demote the last active admin."""


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    """Verify credentials; accepts username or email. Returns None on any
    failure (no detail leakage)."""
    identifier = username.strip()
    user = (
        db.execute(
            select(User).where(
                or_(User.username == identifier, User.email == identifier.lower())
            )
        )
        .scalars()
        .first()
    )
    if user is None:
        # Burn comparable time to blunt username-enumeration timing attacks.
        verify_password(password, hash_password("timing-equalizer"))
        return None
    if not user.is_active or not verify_password(password, user.hashed_password):
        return None
    return user


def _assert_not_last_admin(db: Session, target: User, *, demoting: bool, deactivating: bool) -> None:
    if target.role != UserRole.ADMIN.value or not (demoting or deactivating):
        return
    active_admins = (
        db.execute(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN.value, User.is_active.is_(True)
            )
        ).scalar_one()
    )
    if active_admins <= 1 and target.is_active:
        raise LastAdminError("Cannot remove or demote the last active administrator")


def create_user(db: Session, payload: UserCreate, actor: User | None, ip: str | None) -> User:
    user = User(
        username=payload.username,
        email=str(payload.email).lower(),
        hashed_password=hash_password(payload.password),
        role=payload.role.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit(
        db,
        AuditAction.USER_CREATED,
        user_id=user.id,
        description=f"User '{user.username}' created with role {user.role}",
        ip_address=ip,
    )
    logger.info("Created user '%s' (%s)", user.username, user.role)
    return user


def update_user(
    db: Session, user: User, payload: UserUpdate, actor: User, ip: str | None
) -> User:
    changed: list[str] = []

    if payload.username is not None and payload.username != user.username:
        user.username = payload.username
        changed.append("username")
    if payload.email is not None and str(payload.email).lower() != user.email:
        user.email = str(payload.email).lower()
        changed.append("email")
    if payload.password:
        user.hashed_password = hash_password(payload.password)
        changed.append("password")
    if payload.role is not None and payload.role.value != user.role:
        _assert_not_last_admin(db, user, demoting=True, deactivating=False)
        user.role = payload.role.value
        changed.append(f"role={user.role}")
    if payload.is_active is not None and payload.is_active != user.is_active:
        if not payload.is_active:
            _assert_not_last_admin(db, user, demoting=False, deactivating=True)
            if actor.id == user.id:
                raise ValueError("You cannot deactivate your own account")
        user.is_active = payload.is_active
        changed.append(f"is_active={payload.is_active}")

    if payload.device_ids is not None:
        unique_ids = list(dict.fromkeys(payload.device_ids))
        found = db.execute(select(Device).where(Device.id.in_(unique_ids))).scalars().all()
        if len(found) != len(unique_ids):
            missing = set(unique_ids) - {d.id for d in found}
            raise LookupError(f"Unknown device ids: {sorted(missing)}")
        user.devices = found
        changed.append("device_assignments")

    user.updated_at = utcnow()
    db.commit()
    db.refresh(user)

    if changed:
        safe_changes = [c for c in changed if c != "password"]
        description = f"User '{user.username}' updated fields: {', '.join(safe_changes)}"
        if "password" in changed:
            description += ", password"
        record_audit(
            db,
            AuditAction.USER_UPDATED,
            user_id=user.id,
            description=description,
            ip_address=ip,
        )
    return user


def deactivate_user(db: Session, user: User, actor: User, ip: str | None) -> User:
    """Soft-delete a user. Their audit history remains intact."""
    if actor.id == user.id:
        raise ValueError("You cannot delete your own account")
    _assert_not_last_admin(db, user, demoting=False, deactivating=True)

    user.is_active = False
    user.updated_at = utcnow()
    db.commit()
    record_audit(
        db,
        AuditAction.USER_DELETED,
        user_id=user.id,
        description=f"User '{user.username}' deactivated",
        ip_address=ip,
    )
    logger.info("Deactivated user '%s'", user.username)
    return user


def set_device_assignments(db: Session, user: User, device_ids: list[int]) -> User:
    devices = db.execute(select(Device).where(Device.id.in_(device_ids))).scalars().all()
    user.devices = list(devices)
    db.commit()
    return user


def list_users(
    db: Session, *, page: int = 1, page_size: int = 20, include_inactive: bool = True
) -> tuple[list[User], int]:
    stmt = select(User).order_by(User.created_at.asc())
    count_stmt = select(func.count(User.id))
    if not include_inactive:
        f = User.is_active.is_(True)
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(rows), int(total)


def get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise LookupError("User not found")
    return user
