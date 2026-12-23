"""The life of a request. This is the only place its steps are defined."""

from collections.abc import Mapping
from enum import StrEnum


class RunStatus(StrEnum):
    WAITING = "waiting"  # For someone's approval.
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    # Something was sent, but whether it arrived could not be found out.
    UNCLEAR = "unclear"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


_NEXT: Mapping[RunStatus, frozenset[RunStatus]] = {
    RunStatus.WAITING: frozenset(
        {RunStatus.QUEUED, RunStatus.REJECTED, RunStatus.CANCELLED, RunStatus.EXPIRED}
    ),
    RunStatus.QUEUED: frozenset({RunStatus.RUNNING}),
    RunStatus.RUNNING: frozenset(
        {RunStatus.QUEUED, RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.UNCLEAR}
    ),
    RunStatus.UNCLEAR: frozenset({RunStatus.QUEUED}),
    RunStatus.SUCCEEDED: frozenset(),
    RunStatus.FAILED: frozenset(),
    RunStatus.REJECTED: frozenset(),
    RunStatus.CANCELLED: frozenset(),
    RunStatus.EXPIRED: frozenset(),
}


def can_become(current: RunStatus, new: RunStatus) -> bool:
    return new in _NEXT[current]


def is_settled(status: RunStatus) -> bool:
    """Nothing more happens by itself."""
    return status not in (RunStatus.WAITING, RunStatus.QUEUED, RunStatus.RUNNING)
