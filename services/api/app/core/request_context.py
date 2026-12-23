"""Request-scoped values that logging needs without passing them everywhere."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
