"""Times shared by every durable list of jobs."""

import random
from datetime import timedelta

# Longer than the worker's hard time limit, so a job is only taken over once the
# run that claimed it is certainly dead.
LEASE = timedelta(minutes=10)


def retry_delay(attempts: int) -> timedelta:
    """About 30 s, 1, 2, 4 minutes and so on up to an hour, spread randomly."""
    seconds = min(30 * 2 ** (attempts - 1), 3600)
    return timedelta(seconds=seconds * random.uniform(0.75, 1.25))  # noqa: S311  # not security
