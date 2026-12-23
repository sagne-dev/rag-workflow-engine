"""Limits how many requests wait for the AI provider at the same time."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from app.modules.llm.exceptions import AssistantBusyError

# Each waiting request occupies one of the 40 threads that serve all requests. Without
# this limit, a slow AI provider would also stop uploads and health checks.
_AT_THE_SAME_TIME = 20


class ModelSlots:
    """One object is shared by everything that asks the provider."""

    def __init__(self, count: int = _AT_THE_SAME_TIME) -> None:
        self._free = BoundedSemaphore(count)

    @contextmanager
    def hold(self) -> Iterator[None]:
        if not self._free.acquire(blocking=False):
            raise AssistantBusyError
        try:
            yield
        finally:
            self._free.release()
