"""User schemas with password policy enforcement."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.models.enums import UserRole
from app.schemas.device import DeviceBrief

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,64}$")


def validate_password_policy(password: str) -> str:
    """Enforce: >=8 chars, uppercase, lowercase, digit. Raises ValueError."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain at least one number")
    return password


class UserBase(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr = Field(max_length=255)
    role: UserRole = UserRole.USER

    @field_validator("username")
    @classmethod
    def username_valid(cls, value: str) -> str:
        if not USERNAME_PATTERN.match(value):
            raise ValueError(
                "Username may only contain letters, digits, '.', '_' and '-' (3-64 chars)"
            )
        return value


class UserCreate(UserBase):
    password: str = Field(max_length=128)

    @field_validator("password")
    @classmethod
    def password_valid(cls, value: str) -> str:
        return validate_password_policy(value)


class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str | None = Field(default=None, min_length=3, max_length=64)
    email: EmailStr | None = Field(default=None, max_length=255)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=128)
    device_ids: list[int] | None = Field(
        default=None,
        description="Replace the list of devices assigned to this user",
    )

    @field_validator("username")
    @classmethod
    def username_valid(cls, value: str | None) -> str | None:
        if value is not None and not USERNAME_PATTERN.match(value):
            raise ValueError(
                "Username may only contain letters, digits, '.', '_' and '-' (3-64 chars)"
            )
        return value

    @field_validator("password")
    @classmethod
    def password_valid(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value
        return validate_password_policy(value)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
    devices: list[DeviceBrief] = []


class PasswordChange(BaseModel):
    """Self-service password change for the authenticated user."""

    current_password: SecretStr = Field(min_length=1, max_length=128)
