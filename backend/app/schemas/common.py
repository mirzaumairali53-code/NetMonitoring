"""Shared Pydantic primitives: pagination and time ranges."""

from __future__ import annotations

from typing import Generic, Literal, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field

TimeRange = Literal["15m", "1h", "6h", "24h", "7d"]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Standard paginated response envelope."""

    items: list[T]
    total: int
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class PaginationParams:
    """Reusable query-parameter pagination dependency."""

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="Page number"),
        page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)"),
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def paginate(items: list[T], total: int, params: PaginationParams) -> Page[T]:
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)
