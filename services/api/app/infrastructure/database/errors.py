"""Helpers for translating database errors into application errors."""

import psycopg
from sqlalchemy.exc import IntegrityError


def violated_constraint(error: IntegrityError) -> str | None:
    """Name of the constraint that failed, if the driver reports one."""
    original = error.orig
    return original.diag.constraint_name if isinstance(original, psycopg.Error) else None
