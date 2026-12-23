"""Shared list paging."""

from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field


class PageParams(BaseModel):
    limit: int = Field(50, ge=1, le=100)
    offset: int = Field(0, ge=0, le=10_000)


PageDep = Annotated[PageParams, Query()]


class Page[T](BaseModel):
    items: list[T]
    limit: int
    offset: int
    total: int
