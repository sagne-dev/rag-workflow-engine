"""The pgvector column type."""

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import Dialect
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.types import UserDefinedType


class Vector(UserDefinedType[Sequence[float]]):
    cache_ok = True

    def __init__(self, dimensions: int | None = None) -> None:
        # pgvector's catalog reports the size as text when a table is reflected.
        self.dimensions = int(dimensions) if dimensions is not None else None

    def get_col_spec(self, **_: Any) -> str:  # noqa: ANN401
        return "vector" if self.dimensions is None else f"vector({self.dimensions})"

    def bind_processor(self, dialect: Dialect) -> Callable[[Sequence[float] | None], str | None]:
        def process(value: Sequence[float] | None) -> str | None:
            return None if value is None else "[" + ",".join(map(repr, map(float, value))) + "]"

        return process

    def result_processor(
        self, dialect: Dialect, coltype: object
    ) -> Callable[[str | None], list[float] | None]:
        def process(value: str | None) -> list[float] | None:
            return None if value is None else [float(part) for part in value[1:-1].split(",")]

        return process


ischema_names["vector"] = Vector  # Lets Alembic compare vector columns.
